"""Collects possible icons for a program and installs the chosen one."""

import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from iconfixer import host
from iconfixer.containers import largest_from_ico
from iconfixer.entries import GENERIC_CLASSES, Entry
from iconfixer.process import Launch
from iconfixer.window import WindowInfo

MAX_SIZE = 512


@dataclass
class Candidate:
    label: str
    # Either the name of a theme icon or the contents of an image file.
    theme_name: str = ""
    data: bytes = b""
    size: int = 0

    @property
    def is_svg(self) -> bool:
        head = self.data[:1024].lstrip()
        return head.startswith(b"<") and b"<svg" in self.data[:4096]

    def pixbuf(self, size: int = 0) -> GdkPixbuf.Pixbuf | None:
        """Decode the image, scaled to fit when a size is given."""
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(self.data))
        try:
            if size:
                return GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, size, size, True, None)
            return GdkPixbuf.Pixbuf.new_from_stream(stream, None)
        except GLib.Error:
            return None

    def paintable(self, size: int) -> Gdk.Paintable | None:
        if self.theme_name and theme().has_icon(self.theme_name):
            return theme().lookup_icon(
                self.theme_name, None, size, 1, Gtk.TextDirection.NONE, 0
            )
        pixbuf = self.pixbuf(size)
        return Gdk.Texture.new_for_pixbuf(pixbuf) if pixbuf else None


def theme() -> Gtk.IconTheme:
    return Gtk.IconTheme.get_for_display(Gdk.Display.get_default())


def from_bytes(label: str, data: bytes) -> Candidate | None:
    """Candidate for image contents, or None when it is not a usable image."""
    if data[:4] == b"\0\0\1\0":
        data = largest_from_ico(data) or data
    candidate = Candidate(label, data=data)
    pixbuf = candidate.pixbuf()
    if not pixbuf:
        return None
    width, height = pixbuf.get_width(), pixbuf.get_height()
    if max(width, height) < 16 or min(width, height) < 0.8 * max(width, height):
        return None
    candidate.size = MAX_SIZE if candidate.is_svg else max(width, height)
    return candidate


def from_file(label: str, path: str) -> Candidate | None:
    data = host.call("read_file", path)
    return from_bytes(label, data) if data else None


def from_name(label: str, name: str) -> Candidate | None:
    """Candidate for an icon name, looked up like the shell does."""
    name = re.sub(r"\.(png|svg|xpm)$", "", name)
    if name and theme().has_icon(name):
        return Candidate(label, theme_name=name, size=MAX_SIZE)
    path = host.call("find_icon", name)
    candidate = from_file(label, path) if path else None
    if candidate:
        candidate.theme_name = name
    return candidate


def entry_icon_works(icon: str) -> bool:
    if icon.startswith("/"):
        data = host.call("read_file", icon)
        return bool(data) and Candidate("", data=data).pixbuf() is not None
    return from_name("", icon) is not None


def _window_icon(window: WindowInfo) -> Candidate | None:
    icon = host.call("window_icon", window.xid, window.wm_class, window.pid)
    if not icon:
        return None
    width, height, pixels = icon
    pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(pixels), GdkPixbuf.Colorspace.RGB, True, 8, width, height, width * 4
    )
    return from_bytes("Window", bytes(pixbuf.save_to_bufferv("png", [], [])[1]))


def collect(
    window: WindowInfo, launch: Launch, entry: Entry | None
) -> list[Candidate]:
    """Icons that may belong to the program, most trustworthy first."""
    names = {window.wm_class, window.wm_class_instance, launch.name, window.gtk_application_id,
             entry.id.removesuffix(".desktop") if entry else "",
             Path(launch.target).stem if launch.target else ""}  # fmt: skip
    names |= {n.rpartition(".")[2] for n in names}
    names = {n.lower() for n in names if n} - GENERIC_CLASSES

    result: list[Candidate] = []
    seen: set[str] = set()

    def add(candidate: Candidate | None):
        if candidate:
            key = candidate.theme_name or hashlib.sha1(candidate.data).hexdigest()
            if key not in seen:
                seen.add(key)
                result.append(candidate)

    icon = entry.get("Icon") if entry else ""
    if icon.startswith("/"):
        add(from_file("Current", icon))
    else:
        add(from_name("Current", icon))
    for label, data in host.call("embedded_icons", asdict(launch)):
        add(from_bytes(label, data))

    theme_names = [window.wm_class, window.wm_class_instance, window.gtk_application_id,
                   launch.argv[-1] if launch.kind == "flatpak" else "",
                   window.wm_class.replace("steam_app_", "steam_icon_"), launch.name]  # fmt: skip
    if launch.kind == "snap":
        theme_names.append(f"snap.{launch.name}")
    for name in dict.fromkeys(n for t in theme_names if t for n in (t, t.lower())):
        if name.lower() not in GENERIC_CLASSES and theme().has_icon(name):
            add(from_name("Theme", name))

    found = [
        from_bytes(label, data)
        for label, data in host.call("possible_icons", asdict(launch), sorted(names))
    ]
    found.append(_window_icon(window))
    # Blurry icons go last; otherwise keep the order of the sources.
    for candidate in sorted((c for c in found if c), key=lambda c: c.size < 64):
        add(candidate)
    return result


def install(candidate: Candidate, entry_id: str) -> str:
    """Store the icon permanently and return the value of the Icon key."""
    if candidate.theme_name:
        return candidate.theme_name
    data, suffix = candidate.data, "svg"
    if not candidate.is_svg:
        suffix = "png"
        pixbuf = candidate.pixbuf(MAX_SIZE if candidate.size > MAX_SIZE else 0)
        data = bytes(pixbuf.save_to_bufferv("png", [], [])[1])
    # The shell caches images by path, so new contents need a new name.
    digest = hashlib.sha1(data).hexdigest()[:8]
    path = host.data_home() / "icons" / "iconfixer"
    path.mkdir(parents=True, exist_ok=True)
    path /= f"{entry_id.removesuffix('.desktop')}-{digest}.{suffix}"
    path.write_bytes(data)
    return str(path)
