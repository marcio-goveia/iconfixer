"""Puts together everything known about a picked window."""

from dataclasses import dataclass, field
from pathlib import Path

from iconfixer import entries as desktop
from iconfixer import host, icons
from iconfixer.entries import Draft, Entry
from iconfixer.i18n import _
from iconfixer.process import Launch
from iconfixer.window import WindowInfo


@dataclass
class Analysis:
    window: WindowInfo
    launch: Launch
    entries: list[Entry]
    # Existing entry worth fixing, if any.
    entry: Entry | None
    # Entry shipped inside the program (AppImage).
    template: Entry | None
    name: str
    startup_class: str
    icons: list[icons.Candidate]
    diagnosis: str
    # Whether the shell already matches the window to the entry.
    matched: bool = False
    warnings: list[str] = field(default_factory=list)

    def draft(self, base: Entry | None, name: str, command: str, icon: str) -> Draft:
        """The entry to write: a fixed copy of base, or a new one."""
        values = {"Name": name, "Exec": command, "Icon": icon, "Path": self.workdir_for(base),
                  "StartupWMClass": self.class_for(base)}  # fmt: skip
        if base:
            return Draft(base.id, values, base)
        if self.template:
            for key in ("Comment", "Categories", "MimeType", "Keywords", "GenericName"):
                if self.template.get(key):
                    values[key] = self.template.get(key)
        return Draft(desktop.new_entry_id(self.startup_class, name, self.entries), values)

    def needs_command(self, base: Entry | None) -> bool:
        """Whether the entry has no command that works."""
        return not base or not base.command or not host.is_file(base.command[0])

    def command_for(self, base: Entry | None) -> str:
        if not self.needs_command(base):
            return base.get("Exec")
        suffix = ""
        if self.template and "%" in self.template.get("Exec"):
            code = self.template.get("Exec").rpartition("%")[2][:1]
            suffix = f" %{code}" if code in "uUfF" and code else ""
        return desktop.quote_exec(self.launch.argv) + suffix

    def workdir_for(self, base: Entry | None) -> str:
        return self.launch.workdir if self.needs_command(base) else base.get("Path")

    def class_for(self, base: Entry | None) -> str:
        # Never touch a class that already works, even a missing one.
        return base.get("StartupWMClass") if base and self.matched else self.startup_class

    def links_window(self, base: Entry | None) -> bool:
        """Whether saving also makes an existing entry match the window."""
        return base is not None and self.class_for(base) != base.get("StartupWMClass")


def _pretty(name: str) -> str:
    text = name.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:] if text.islower() else text


def analyze(window: WindowInfo) -> Analysis:
    host.forget()
    found = host.call("inspect", window.pid, window.wm_class)
    launch = Launch(**found["launch"])
    all_entries = desktop.load_entries()
    entry = desktop.match_entry(window, launch, all_entries)
    matched = desktop.shell_match(window, all_entries)

    template = Entry.load(Path("template.desktop"), found["template"])

    name = (
        (entry and entry.display_name)
        or (template and template.display_name)
        or (window.title if launch.kind in ("webapp", "steam") else "")
        or found["product_name"]
        or _pretty(launch.name)
        or window.title
        or window.wm_class
    )
    startup_class = desktop.startup_class(window, all_entries, entry)

    if entry and matched == entry.id:
        if icons.entry_icon_works(entry.get("Icon")):
            diagnosis = _("The launcher already matches the window and its icon exists. You can still change the icon.")
        else:
            diagnosis = _("The launcher matches the window, but its icon was not found.")
    elif entry:
        diagnosis = _("The app has a launcher, but it does not match this window.")
    else:
        diagnosis = _("No launcher (.desktop file) matches this window.")

    warnings = []
    if not startup_class:
        warnings.append(
            _("The window does not report its class, so GNOME may be unable to match it to the launcher.")
        )
    elif startup_class.lower() in desktop.GENERIC_CLASSES:
        warnings.append(
            _("The class “{name}” is generic: other apps that use it will show this icon too.")
            .format(name=startup_class)
        )
    if launch.dropped:
        warnings.append(
            _("Arguments left out of the command: {arguments}")
            .format(arguments=" ".join(launch.dropped))
        )
    if not launch.argv or not launch.argv[0]:
        warnings.append(_("Could not read the window's process. Fill in the command."))

    return Analysis(window, launch, all_entries, entry, template, name, startup_class,
                    icons.collect(window, launch, entry), diagnosis,
                    bool(entry and matched == entry.id), warnings)  # fmt: skip
