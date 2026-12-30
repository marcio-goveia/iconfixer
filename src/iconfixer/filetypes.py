"""Finds file types without an icon of their own and gives them one."""

import json
import os
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from gi.repository import Gio, GLib, Gtk

from iconfixer import entries, host, icons
from iconfixer.hostside import UNKNOWN_TYPE

LOOKUP_SIZE = 48
# Icons that say nothing about the file.
BLANK_ICONS = {"", "application-x-generic", "text-x-generic", "unknown", "image-missing"}
COLORS = ("#c01c28", "#c64600", "#986a44", "#26a269", "#1a7f8c", "#1c71d8", "#813d9c", "#5e5c64")
MAX_APP_ICONS = 3
GENERIC_ICONS = (
    ("Text", "text-x-generic"), ("Document", "x-office-document"),
    ("Spreadsheet", "x-office-spreadsheet"), ("Image", "image-x-generic"),
    ("Audio", "audio-x-generic"), ("Video", "video-x-generic"),
    ("Archive", "package-x-generic"), ("Script", "text-x-script"),
)  # fmt: skip


def parse_extension(text: str) -> str:
    """Extension from what the user typed ("*.foo", ".foo", "foo"), or empty."""
    text = text.strip().removeprefix("*").removeprefix(".")
    valid = re.fullmatch(r"[\w+~-]+(\.[\w+~-]+)*", text, re.ASCII)
    return text if valid and len(text) <= 32 else ""


@dataclass
class Located:
    """The image that a list of icon names leads to."""

    name: str = ""
    theme: str = ""
    path: str = ""


def current_theme() -> Gtk.IconTheme:
    """The user's theme, read again so that new icons are seen."""
    shown = icons.theme()
    theme = Gtk.IconTheme(theme_name=shown.get_theme_name())
    theme.set_search_path(shown.get_search_path())
    return theme


def locate(names: list[str], theme: Gtk.IconTheme) -> Located:
    """Look icons up like the file manager does.

    GTK tries all the names in a theme before going to the themes it inherits from,
    so a generic icon in the first theme hides the right one in "hicolor".
    """
    if not names:
        return Located()
    icon = Gio.ThemedIcon.new_from_names(names)
    file = theme.lookup_by_gicon(icon, LOOKUP_SIZE, 1, Gtk.TextDirection.NONE, 0).get_file()
    path = file.get_path() if file else None
    if not path:
        return Located()
    for root in theme.get_search_path():
        if Path(path).is_relative_to(root):
            parts = Path(path).relative_to(root).parts
            return Located(Path(path).stem, parts[0] if len(parts) > 1 else "", path)
    return Located(Path(path).stem, "", path)


@dataclass
class FileType:
    extension: str
    # Empty when no type is registered for the extension.
    mime: str
    # Names that GNOME tries, the generic one last.
    icon_names: list[str]
    located: Located
    # What the contents of a file say, for extensions without a type.
    parent: str = ""
    # Files that IconFixer created for this type, relative to the data directory.
    created: list[str] = field(default_factory=list)

    @property
    def has_own_icon(self) -> bool:
        return bool(self.mime) and self.located.name in self.icon_names[:-1]

    @property
    def needs_icon(self) -> bool:
        if self.mime == "text/plain":
            return False
        return not self.mime or (not self.has_own_icon and self.located.name in BLANK_ICONS)

    @property
    def new_mime(self) -> str:
        return self.mime or f"application/x-extension-{self.extension.lower()}"

    @property
    def is_ours(self) -> bool:
        """Whether the icon in use was installed by IconFixer."""
        return self.has_own_icon and self.located.name in {Path(p).stem for p in self.created}

    @property
    def replaces_icon(self) -> bool:
        """Whether an icon that IconFixer did not install is in the way."""
        return self.has_own_icon and not self.is_ours

    @property
    def icon_name(self) -> str:
        """Name to install, which no other type shares.

        GTK prefers the system's file over the user's when both have the same name,
        so replacing an icon takes a new name, set in the MIME database.
        """
        if self.is_ours:
            return self.located.name
        name = self.new_mime.replace("/", "-")
        return f"iconfixer-{name}" if self.replaces_icon else name


def find_types(extensions: list[str]) -> list[FileType]:
    theme = current_theme()
    found = host.call("file_types", extensions)
    return [
        FileType(extension, mime, names, locate(names, theme), created=_created_files(mime))
        for extension, (mime, names) in zip(extensions, found, strict=True)
    ]


def inspect(extension: str, sample: str = "") -> FileType:
    file_type = find_types([extension])[0]
    if not file_type.mime:
        name = file_type.new_mime.replace("/", "-")
        file_type.icon_names = [name, "application-x-generic"]
        file_type.located = locate(file_type.icon_names, current_theme())
        parent = host.call("content_type", sample) if sample else ""
        if parent not in (UNKNOWN_TYPE, "application/x-zerosize"):
            file_type.parent = parent
    return file_type


def _record(mime: str) -> Path:
    """File that lists what was created for a type."""
    return host.data_home() / "iconfixer" / "filetypes" / f"{mime.replace('/', '-')}.json"


def _created_files(mime: str) -> list[str]:
    try:
        return json.loads(_record(mime).read_text(encoding="utf-8")) if mime else []
    except (OSError, ValueError):
        return []


# Icons to choose from


def _labelled_page(extension: str) -> bytes:
    """A page with the extension written on it."""
    text = extension.upper()
    text = text if len(text) <= 6 else text[:5] + "…"
    color = COLORS[zlib.crc32(extension.lower().encode()) % len(COLORS)]
    size = min(40, round(150 / len(text)))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<path d="M28 6h50l28 28v80a8 8 0 0 1-8 8H28a8 8 0 0 1-8-8V14a8 8 0 0 1 8-8z" fill="#fafafa" stroke="#9a9996" stroke-width="2"/>
<path d="M78 6v20a8 8 0 0 0 8 8h20z" fill="#deddda" stroke="#9a9996" stroke-width="2" stroke-linejoin="round"/>
<rect x="8" y="58" width="112" height="46" rx="8" fill="{color}"/>
<text x="64" y="{81 + size * 0.36:.1f}" text-anchor="middle" font-family="sans-serif" font-weight="bold" font-size="{size}" fill="#ffffff">{escape(text)}</text>
</svg>
""".encode()


def _image(label: str, name: str) -> icons.Candidate | None:
    """A theme icon as image contents, because it gets installed under another name."""
    theme = icons.theme()
    if not theme.has_icon(name):
        return icons.from_file(label, host.call("find_icon", name))
    icon = theme.lookup_icon(name, None, icons.MAX_SIZE, 1, Gtk.TextDirection.NONE, 0)
    file = icon.get_file()
    try:
        return icons.from_bytes(label, file.load_contents(None)[1]) if file else None
    except GLib.Error:
        return None


def collect(file_type: FileType) -> list[icons.Candidate]:
    """Icons for a file type, the most fitting first."""
    result: list[icons.Candidate | None] = []
    if file_type.mime:
        own = "Current" if file_type.has_own_icon else "Theme"
        result += [_image(own, name) for name in file_type.icon_names[:-1]]
    result.append(icons.from_bytes("Generated", _labelled_page(file_type.extension)))
    if file_type.mime:
        names = [e.get("Icon") for e in entries.load_entries()
                 if not e.hidden and file_type.mime in e.get("MimeType").split(";")]  # fmt: skip
        for icon in list(dict.fromkeys(n for n in names if n))[:MAX_APP_ICONS]:
            absolute = icon.startswith("/")
            result.append(icons.from_file("App", icon) if absolute else _image("App", icon))
    result += [_image(label, name) for label, name in GENERIC_ICONS]
    unique: dict[bytes, icons.Candidate] = {}
    for candidate in result:
        if candidate:
            unique.setdefault(candidate.data, candidate)
    return list(unique.values())


# Saving


@dataclass
class Changes:
    """Files written, with what is needed to put everything back."""

    previous: list[tuple[Path, bytes | None]] = field(default_factory=list)
    new_dirs: list[Path] = field(default_factory=list)

    def _remember(self, path: Path):
        self.previous.append((path, path.read_bytes() if path.exists() else None))

    def write(self, path: Path, data: bytes):
        missing = [p for p in path.parents if not p.exists()]
        path.parent.mkdir(parents=True, exist_ok=True)
        self.new_dirs += reversed(missing)
        self._remember(path)
        path.write_bytes(data)

    def remove(self, path: Path):
        if path.exists():
            self._remember(path)
            path.unlink()

    def undo(self):
        for path, data in reversed(self.previous):
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)
        for directory in reversed(self.new_dirs):
            try:
                directory.rmdir()
            except OSError:
                pass  # Something else is using it by now.


@dataclass
class Saved:
    changes: Changes
    theme_dirs: list[Path]
    defines: bool

    def undo(self):
        self.changes.undo()
        self.refresh()

    def undo_after_error(self):
        try:
            self.undo()
        except OSError:
            pass  # The first error is the one that matters.

    def refresh(self):
        for theme_dir in self.theme_dirs:
            if theme_dir.exists():
                # Changing the directory's date makes programs reload the icons.
                os.utime(theme_dir)
        if self.defines:
            _update_types()


def _update_types():
    # The program fails without it, and undoing may have removed it.
    (_mime_dir() / "packages").mkdir(parents=True, exist_ok=True)
    code, _output, error = host.call("run", ["update-mime-database", str(_mime_dir())])
    if code:
        raise OSError(error.strip() or "update-mime-database failed")


def _mime_dir() -> Path:
    return host.data_home() / "mime"


def render_type(file_type: FileType) -> str:
    """What the shared MIME database must learn: a new type, or another icon."""
    if file_type.mime:
        lines = [f"    <icon name={quoteattr(file_type.icon_name)}/>"]
    else:
        label = escape(file_type.extension.upper())
        lines = [f"    <comment>{label} file</comment>",
                 f'    <comment xml:lang="pt_BR">Arquivo {label}</comment>']  # fmt: skip
        if file_type.parent:
            # Keeps the programs that already open these files.
            lines.append(f"    <sub-class-of type={quoteattr(file_type.parent)}/>")
        lines.append(f"    <glob pattern={quoteattr('*.' + file_type.extension.lower())}/>")
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">',
        f"  <mime-type type={quoteattr(file_type.new_mime)}>", *lines,
        "  </mime-type>", "</mime-info>", "",
    ])  # fmt: skip


def save(file_type: FileType, candidate: icons.Candidate) -> Saved:
    """Install the icon, and the type itself when there is none."""
    theme = file_type.located.theme or "hicolor"
    directories = host.call("theme_directories", theme)
    if not directories:
        theme, directories = "hicolor", [["48x48/mimetypes", 48], ["256x256/mimetypes", 256]]
    # The theme that wins the search; the user's part of it needs no index.theme.
    theme_dir = host.data_home() / "icons" / theme
    saved = Saved(Changes(), [theme_dir], defines=not file_type.mime or file_type.replaces_icon)
    try:
        for directory, size in directories:
            path = theme_dir / directory / file_type.icon_name
            suffix, other = (".svg", ".png") if candidate.is_svg else (".png", ".svg")
            data = candidate.data
            if not candidate.is_svg:
                pixbuf = candidate.pixbuf(min(size, candidate.size, icons.MAX_SIZE))
                data = bytes(pixbuf.save_to_bufferv("png", [], [])[1])
            saved.changes.write(path.with_name(path.name + suffix), data)
            saved.changes.remove(path.with_name(path.name + other))
        if saved.defines:
            # The last file to define the icon of a type wins.
            kind = "icon" if file_type.mime else "type"
            name = f"zz-iconfixer-{kind}-{file_type.new_mime.replace('/', '-')}.xml"
            saved.changes.write(_mime_dir() / "packages" / name, render_type(file_type).encode())
        # Files that were already there belong to someone else.
        new = [str(path.relative_to(host.data_home()))
               for path, previous in saved.changes.previous if previous is None]  # fmt: skip
        created = sorted({*file_type.created, *new})
        saved.changes.write(_record(file_type.new_mime), json.dumps(created, indent=1).encode())
        saved.refresh()
    except (OSError, GLib.Error):
        saved.undo_after_error()
        raise
    return saved


def restore(file_type: FileType):
    """Remove everything that IconFixer created for the type, however long ago."""
    data_home = host.data_home()
    paths = [data_home / name for name in file_type.created]
    themes = {data_home.joinpath(*Path(n).parts[:2]) for n in file_type.created
              if n.startswith("icons/")}  # fmt: skip
    defines = any(name.startswith("mime/") for name in file_type.created)
    saved = Saved(Changes(), sorted(themes), defines)
    try:
        for path in [*paths, _record(file_type.mime)]:
            saved.changes.remove(path)
        saved.refresh()
    except OSError:
        saved.undo_after_error()
        raise
    for theme_dir in themes:
        for path in paths:
            if path.is_relative_to(theme_dir):
                _remove_empty(path.parent, theme_dir)


def _remove_empty(directory: Path, last: Path):
    try:
        while directory.is_relative_to(last):
            directory.rmdir()
            directory = directory.parent
    except OSError:
        pass  # Not empty, or already gone.


def is_shown(file_type: FileType, saved: Saved) -> bool:
    """Whether a lookup from scratch now finds the icon that was installed."""
    found = find_types([file_type.extension])[0]
    if found.mime != file_type.new_mime or found.located.name != file_type.icon_name:
        return False
    written = {path.read_bytes() for path, _ in saved.changes.previous if path.exists()}
    return Path(found.located.path).read_bytes() in written
