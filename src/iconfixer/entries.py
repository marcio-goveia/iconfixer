"""Finds, matches and writes desktop entries."""

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from gi.repository import GLib

from iconfixer import host
from iconfixer.hostside import clean_env
from iconfixer.process import Launch
from iconfixer.window import WindowInfo

GROUP = "Desktop Entry"
KEEP_ALL = GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS
# Window classes shared by every program built with the same toolkit.
GENERIC_CLASSES = {
    "electron", "python", "python3", "java", "tk", "toplevel", "wine", "nw", "gjs", "node",
    "main.py", "app", "sdl_app", "explorer.exe", "sun-awt-x11-xframepeer",
}  # fmt: skip


def user_dir() -> Path:
    return host.data_home() / "applications"


def backup_dir() -> Path:
    return host.data_home() / "iconfixer" / "backups"


def quote_exec(argv: list[str]) -> str:
    """Quote a command as described by the Desktop Entry specification."""
    quoted = []
    for arg in argv:
        arg = arg.replace("%", "%%")
        if not arg or re.search(r"[\s\"'\\><~|&;$*?#()`]", arg):
            arg = '"' + re.sub(r'(["`$\\])', r"\\\1", arg) + '"'
        quoted.append(arg)
    return " ".join(quoted)


def split_exec(command: str) -> list[str]:
    """Inverse of quote_exec. Field codes such as %U are left out."""
    try:
        args = GLib.shell_parse_argv(command)[1]
    except GLib.Error:
        return []
    return [a.replace("%%", "%") for a in args if not re.fullmatch(r"%[a-zA-Z]", a)]


@dataclass
class Entry:
    id: str
    path: Path
    keys: GLib.KeyFile

    @classmethod
    def load(cls, path: Path, text: str, entry_id: str = "") -> "Entry | None":
        keys = GLib.KeyFile()
        try:
            keys.load_from_bytes(GLib.Bytes.new(text.encode()), KEEP_ALL)
        except GLib.Error:
            return None
        return cls(entry_id or path.name, path, keys) if keys.has_group(GROUP) else None

    def get(self, key: str) -> str:
        try:
            return self.keys.get_string(GROUP, key)
        except GLib.Error:
            return ""

    @property
    def display_name(self) -> str:
        try:
            return self.keys.get_locale_string(GROUP, "Name", None)
        except GLib.Error:
            return self.id

    @property
    def hidden(self) -> bool:
        return "true" in (self.get("NoDisplay"), self.get("Hidden"))

    @property
    def command(self) -> list[str]:
        """Exec without a leading "env VAR=value"."""
        argv = split_exec(self.get("Exec"))
        if argv and os.path.basename(argv[0]) == "env":
            argv = argv[1:]
            while argv and "=" in argv[0]:
                argv = argv[1:]
        return argv


def load_entries() -> list[Entry]:
    """All entries, the user's overriding system ones with the same id."""
    loaded = (Entry.load(Path(path), text, i) for i, path, text in host.call("entry_files"))
    return [entry for entry in loaded if entry]


def _app_flag(argv: list[str]) -> str:
    return next((a for a in argv if a.startswith(("--app=", "--app-id="))), "")


def _runs_same_program(entry: Entry, launch: Launch) -> bool:
    argv = entry.command
    if not argv:
        return False
    if launch.kind in ("flatpak", "steam"):
        return launch.argv[-1] in argv
    if launch.kind == "webapp" or _app_flag(argv):
        return _app_flag(argv) != "" and _app_flag(argv) == _app_flag(launch.argv)
    if launch.kind in ("script", "wine"):
        # The interpreter says nothing; the script must be the same.
        target = host.real_path(launch.target)
        generic = launch.target in launch.argv[:1]
        return not generic and any(
            "/" in a and host.real_path(a) == target for a in argv
        )
    return host.real_path(argv[0]) in {host.real_path(launch.argv[0]), host.real_path(launch.target)}


def match_entry(window: WindowInfo, launch: Launch, entries: list[Entry]) -> Entry | None:
    """Best entry for the window, even one the shell failed to recognise."""
    if window.app_id:
        found = next((e for e in entries if e.id == window.app_id), None)
        if found:
            return found

    classes = {c.lower() for c in (window.wm_class, window.wm_class_instance,
                                   window.gtk_application_id, window.sandboxed_app_id) if c}  # fmt: skip
    classes -= GENERIC_CLASSES

    host.prepare(
        [launch.target, launch.argv[0] if launch.argv else ""]
        + [a for e in entries for i, a in enumerate(e.command) if i == 0 or "/" in a]
    )

    def score(entry: Entry) -> int:
        stem = entry.id.removesuffix(".desktop").lower()
        points = 0
        if _runs_same_program(entry, launch):
            points = 40 if not entry.hidden else 5
            # Prefer "app" over "app --settings".
            points -= min(len(entry.command), 10)
        if entry.get("StartupWMClass").lower() in classes:
            points += 100
        if stem in classes:
            points += 60
        return points

    best = max(entries, key=score, default=None)
    return best if best and score(best) >= 20 else None


def shell_match(window: WindowInfo, entries: list[Entry]) -> str:
    """Id of the entry GNOME Shell uses, worked out the way the shell does it."""
    if window.app_id_known:
        return window.app_id
    names = [n for n in (window.wm_class_instance, window.wm_class) if n]
    for name in names:
        for entry in entries:
            if entry.get("StartupWMClass") == name:
                return entry.id
    ids = {e.id for e in entries}
    for name in [*names, window.gtk_application_id]:
        for candidate in (name, name.lower().replace(" ", "-")):
            if name and f"{candidate}.desktop" in ids:
                return f"{candidate}.desktop"
    return ""


def startup_class(window: WindowInfo, entries: list[Entry], entry: Entry | None) -> str:
    """Window class to match on; the instance wins when the class is taken."""
    wm_class, instance = window.wm_class, window.wm_class_instance
    if not wm_class or not instance or wm_class == instance:
        return wm_class or instance
    taken = any(
        e.get("StartupWMClass") == wm_class or e.id == f"{wm_class.lower()}.desktop"
        for e in entries
        if entry is None or e.id != entry.id
    )
    if instance.startswith("crx_") or (taken and instance.lower() not in GENERIC_CLASSES):
        return instance
    return wm_class


def new_entry_id(wm_class: str, name: str, entries: list[Entry]) -> str:
    base = wm_class if wm_class.lower() not in GENERIC_CLASSES else ""
    stem = re.sub(r"[^\w.-]+", "-", base or name or "app").strip("-.") or "app"
    taken = {e.id for e in entries}
    candidate, number = f"{stem}.desktop", 2
    while candidate in taken:
        candidate, number = f"{stem}-{number}.desktop", number + 1
    return candidate


@dataclass
class Draft:
    """What is about to be written."""

    entry_id: str
    values: dict[str, str]
    base: Entry | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def path(self) -> Path:
        if self.base and self.base.path.is_relative_to(user_dir()):
            return self.base.path
        return user_dir() / self.entry_id

    def render(self) -> str:
        keys = GLib.KeyFile()
        if self.base:
            # Start from the original, so translations and actions survive.
            data = self.base.keys.to_data()[0].encode()
            keys.load_from_bytes(GLib.Bytes.new(data), KEEP_ALL)
        else:
            keys.set_string(GROUP, "Type", "Application")
            keys.set_string(GROUP, "Terminal", "false")
        renamed = self.base and self.values.get("Name") != self.base.display_name
        for key, value in self.values.items():
            if key == "Name" and self.base:
                if not renamed:
                    continue
                for name in keys.get_keys(GROUP)[0]:
                    if name.startswith("Name["):
                        keys.remove_key(GROUP, name)
            if value:
                keys.set_string(GROUP, key, value)
            elif keys.has_group(GROUP) and key in keys.get_keys(GROUP)[0]:
                keys.remove_key(GROUP, key)
        # A stale TryExec hides the whole entry.
        if self.base and self.base.get("TryExec") and not host.is_file(self.base.get("TryExec")):
            keys.remove_key(GROUP, "TryExec")
        return keys.to_data()[0]


@dataclass
class Saved:
    path: Path
    backup: Path | None

    def undo(self):
        if self.backup:
            shutil.copy2(self.backup, self.path)
        else:
            self.path.unlink(missing_ok=True)
        update_database()


def update_database():
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, str(user_dir())], capture_output=True, check=False, env=clean_env())


def save(draft: Draft) -> Saved:
    path = draft.path
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.exists():
        backup_dir().mkdir(parents=True, exist_ok=True)
        backup = backup_dir() / f"{path.name}.{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(path, backup)
    # Follow symlinks: dotfile managers keep the real file elsewhere.
    target = Path(os.path.realpath(path))
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
    # Write beside the target and rename, so the shell never sees half a file.
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(draft.render(), encoding="utf-8")
    temporary.chmod(mode)
    temporary.replace(target)
    update_database()
    return Saved(path, backup)


def validate(text: str) -> list[str]:
    """Errors reported by desktop-file-validate, if it is installed."""
    tool = shutil.which("desktop-file-validate")
    if not tool:
        return []
    with tempfile.NamedTemporaryFile("w", suffix=".desktop", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        result = subprocess.run([tool, file.name], capture_output=True, text=True,
                                check=False, env=clean_env())  # fmt: skip
    lines = (result.stdout + result.stderr).splitlines()
    return [line.partition(": ")[2] for line in lines if ": error: " in line]
