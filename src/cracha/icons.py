"""Collects possible icons for a program and installs the chosen one."""

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from cracha.containers import Asar, icon_from_exe, largest_from_ico
from cracha.entries import GENERIC_CLASSES, Entry
from cracha.process import Launch
from cracha.window import WindowInfo

EXTENSIONS = (".svg", ".png", ".ico", ".xpm")
SKIPPED_DIRS = {"node_modules", ".git", "locale", "locales", "__pycache__", "site-packages",
                "dosdevices", "cursors", "emoji", "flags", "include"}  # fmt: skip
UNRELATED = re.compile(r"tray|cursor|button|btn|arrow|toolbar|sprite|disabled|badge|menu|mask")
MAX_VISITED = 5000
MAX_PER_SOURCE = 6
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
        if self.theme_name:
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


def from_file(label: str, path: str | Path) -> Candidate | None:
    try:
        if os.path.getsize(path) > 20 * 1024 * 1024:
            return None
        return from_bytes(label, Path(path).read_bytes())
    except OSError:
        return None


def entry_icon_works(icon: str) -> bool:
    if not icon:
        return False
    if icon.startswith("/"):
        return from_file("", icon) is not None or os.path.isfile(icon) and _loads(icon)
    return theme().has_icon(icon) or theme().has_icon(re.sub(r"\.(png|svg|xpm)$", "", icon))


def _loads(path: str) -> bool:
    try:
        return GdkPixbuf.Pixbuf.new_from_file(path) is not None
    except GLib.Error:
        return False


def _name_score(path: str, names: set[str]) -> int:
    lowered = path.lower()
    stem = Path(lowered).stem
    if UNRELATED.search(stem):
        return 0
    score = 0
    if stem in names:
        score += 50
    elif any(len(n) > 2 and n in stem for n in names):
        score += 25
    if stem in ("icon", "app-icon", "appicon", "app_icon", "logo", "favicon"):
        score += 40
    elif "icon" in stem:
        score += 25
    elif "logo" in stem:
        score += 15
    if score:
        sizes = [int(n) for n in re.findall(r"(\d{2,4})x\1", lowered)]
        score += min(max(sizes, default=0), 512) // 16
        score += 10 if lowered.endswith(".svg") else 0
        score -= lowered.count("/")
    return score


def _nearby_files(directory: str, names: set[str], depth: int = 5) -> list[str]:
    root = directory.rstrip("/")
    found, visited = [], 0
    for base, dirs, files in os.walk(root):
        relative = base[len(root) :]
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED_DIRS)
        if relative.count("/") >= depth:
            dirs.clear()
        for name in files:
            visited += 1
            if name.lower().endswith(EXTENSIONS):
                score = _name_score(f"{relative}/{name}", names)
                if score > 0:
                    found.append((score, os.path.join(base, name)))
        if visited > MAX_VISITED:
            break
    return [path for _, path in sorted(found, key=lambda f: (-f[0], f[1]))]


def _find_xid(window: WindowInfo) -> str:
    """Match an X11 window by class and process when its XID is unknown."""
    listing = _xprop("-root", "_NET_CLIENT_LIST")
    for xid in re.findall(r"0x[0-9a-f]+", listing):
        info = _xprop("-id", xid, "WM_CLASS", "_NET_WM_PID")
        if f'"{window.wm_class}"' in info and f"= {window.pid}\n" in info + "\n":
            return xid
    return ""


def _xprop(*args: str) -> str:
    try:
        result = subprocess.run(
            ["xprop", *args], capture_output=True, text=True, timeout=5, check=False
        )
        return result.stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def parse_net_wm_icon(values: list[int]) -> tuple[int, int, bytes] | None:
    """Largest image of _NET_WM_ICON as (width, height, RGBA)."""
    best, index = None, 0
    while index + 2 <= len(values):
        width, height = values[index], values[index + 1]
        end = index + 2 + width * height
        if not width or not height or end > len(values):
            break
        if not best or width * height > best[0] * best[1]:
            best = (width, height, index + 2)
        index = end
    if not best:
        return None
    width, height, start = best
    pixels = bytearray()
    for argb in values[start : start + width * height]:
        pixels += bytes((argb >> 16 & 255, argb >> 8 & 255, argb & 255, argb >> 24 & 255))
    return width, height, bytes(pixels)


def _window_icon(window: WindowInfo) -> Candidate | None:
    xid = window.xid or _find_xid(window)
    if not xid:
        return None
    output = _xprop("-id", xid, "-notype", "32c", "_NET_WM_ICON")
    icon = parse_net_wm_icon([int(n) for n in re.findall(r"\d+", output.partition("=")[2])])
    if not icon:
        return None
    width, height, pixels = icon
    pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(pixels), GdkPixbuf.Colorspace.RGB, True, 8, width, height, width * 4
    )
    return from_bytes("Janela", bytes(pixbuf.save_to_bufferv("png", [], [])[1]))


def _webapp_icons(launch: Launch) -> list[str]:
    """Icons that Chromium browsers keep for installed web apps."""
    flag = next((a for a in launch.argv if a.startswith("--app-id=")), "")
    if not flag:
        return []
    pattern = f"Web Applications/Manifest Resources/{flag.partition('=')[2]}/Icons/*.png"
    custom = next((a.partition("=")[2] for a in launch.argv if a.startswith("--user-data-dir=")), "")
    roots = [Path(custom)] if custom else [Path(GLib.get_user_config_dir())]
    found = [p for r in roots for prefix in ("*/", "*/*/", "*/*/*/") for p in r.glob(prefix + pattern)]
    found.sort(key=lambda p: int(p.stem) if p.stem.isdigit() else 0, reverse=True)
    return [str(p) for p in found]


def collect(
    window: WindowInfo, launch: Launch, entry: Entry | None, asar: Asar | None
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
        add(from_file("Atual", icon))
    elif icon and theme().has_icon(icon):
        add(Candidate("Atual", theme_name=icon, size=MAX_SIZE))

    if launch.kind == "appimage" and launch.app_dir:
        add(from_file("AppImage", Path(launch.app_dir) / ".DirIcon"))
    for path in _webapp_icons(launch)[:2]:
        add(from_file("Web app", path))
    if launch.kind == "wine" and launch.target:
        data = icon_from_exe(launch.target)
        add(from_bytes("Executável", data) if data else None)

    theme_names = [window.wm_class, window.wm_class_instance, window.gtk_application_id,
                   launch.argv[-1] if launch.kind == "flatpak" else "",
                   window.wm_class.replace("steam_app_", "steam_icon_"), launch.name]  # fmt: skip
    if launch.kind == "snap":
        theme_names.append(f"snap.{launch.name}")
    for name in dict.fromkeys(n for t in theme_names if t for n in (t, t.lower())):
        if name.lower() not in GENERIC_CLASSES and theme().has_icon(name):
            add(Candidate("Tema", theme_name=name, size=MAX_SIZE))

    found: list[Candidate] = []
    if asar:
        ranked = sorted(
            ((_name_score(f"/{n}", names), n) for n in asar.files
             if n.lower().endswith(EXTENSIONS)), key=lambda f: (-f[0], f[1]),
        )  # fmt: skip
        for points, name in ranked[:MAX_PER_SOURCE]:
            if points > 0:
                try:
                    found.append(from_bytes("Electron", asar.read(name)))
                except (OSError, ValueError):
                    pass
    if launch.app_dir:
        for path in _nearby_files(launch.app_dir, names)[: 2 * MAX_PER_SOURCE]:
            found.append(from_file("Pasta do app", path))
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
    path = Path(GLib.get_user_data_dir()) / "icons" / "cracha"
    path.mkdir(parents=True, exist_ok=True)
    path /= f"{entry_id.removesuffix('.desktop')}-{digest}.{suffix}"
    path.write_bytes(data)
    return str(path)
