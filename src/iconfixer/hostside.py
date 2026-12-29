"""Everything that looks at the user's processes and files.

Uses only the standard library: inside a Flatpak this module runs outside the
sandbox, with the system's Python (see host.py).
"""

import base64
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from iconfixer.containers import icon_from_exe, open_asar
from iconfixer.process import Launch, Process, detect_launch

EXTENSIONS = (".svg", ".png", ".ico", ".xpm")
SKIPPED_DIRS = {"node_modules", ".git", "locale", "locales", "__pycache__", "site-packages",
                "dosdevices", "cursors", "emoji", "flags", "include"}  # fmt: skip
UNRELATED = re.compile(r"tray|cursor|button|btn|arrow|toolbar|sprite|disabled|badge|menu|mask")
MAX_VISITED = 5000
MAX_PER_SOURCE = 6
MAX_FILE_BYTES = 20 * 1024 * 1024

# Set by the AppImage for its own libraries; they would break the system's programs.
BUNDLE_VARIABLES = (
    "GI_TYPELIB_PATH", "GDK_PIXBUF_MODULE_FILE", "GDK_PIXBUF_MODULEDIR", "GIO_MODULE_DIR",
    "GSETTINGS_SCHEMA_DIR", "GTK_DATA_PREFIX", "GTK_EXE_PREFIX", "GTK_PATH", "GTK_IM_MODULE_FILE",
    "PANGO_LIBDIR", "PANGO_SYSCONFDIR", "PYTHONHOME", "PYTHONPATH",
)  # fmt: skip


def clean_env() -> dict[str, str]:
    """Environment for programs of the system."""
    env = dict(os.environ)
    bundle = getattr(sys, "_MEIPASS", "")
    if not bundle:
        return env
    for name in BUNDLE_VARIABLES:
        env.pop(name, None)
    env.pop("LD_LIBRARY_PATH", None)
    if env.get("LD_LIBRARY_PATH_ORIG"):
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
    dirs = [d for d in env.get("XDG_DATA_DIRS", "").split(":") if d and not d.startswith(bundle)]
    env["XDG_DATA_DIRS"] = ":".join(dirs) or "/usr/local/share:/usr/share"
    return env


def data_home() -> str:
    return os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")


def data_dirs() -> list[str]:
    """Directories with "applications" and "icons", the user's first."""
    system = clean_env().get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [data_home(), *system.split(":"), "/var/lib/snapd/desktop",
            "/var/lib/flatpak/exports/share"]  # fmt: skip
    return list(dict.fromkeys(d.rstrip("/") for d in dirs if d))


# Functions called through host.call()


def run(argv: list[str]) -> list:
    """Run a program of the system: [exit code, output, errors]."""
    try:
        result = subprocess.run(
            argv, capture_output=True, text=True, timeout=10, check=False, env=clean_env()
        )
        return [result.returncode, result.stdout, result.stderr]
    except (OSError, subprocess.TimeoutExpired) as error:
        return [127, "", str(error)]


def read_file(path: str) -> bytes:
    """Contents of a file, empty when it cannot be read or is too large."""
    try:
        return Path(path).read_bytes() if os.path.getsize(path) <= MAX_FILE_BYTES else b""
    except OSError:
        return b""


def entry_files() -> list[list[str]]:
    """[id, path, contents] of all entries; the user's hide system ones."""
    entries: dict[str, list[str]] = {}
    for data_dir in data_dirs():
        base = Path(data_dir) / "applications"
        for path in sorted(base.rglob("*.desktop")):
            entry_id = str(path.relative_to(base)).replace("/", "-")
            if entry_id not in entries:
                text = read_file(str(path)).decode("utf-8", "replace")
                if text:
                    entries[entry_id] = [entry_id, str(path), text]
    return list(entries.values())


def resolve(programs: list[str]) -> dict[str, list]:
    """Map program names or paths to [real path, whether it is a file]."""
    result = {}
    for program in programs:
        path = os.path.realpath(shutil.which(program) or program) if program else ""
        result[program] = [path, os.path.isfile(path)]
    return result


def find_icon(name: str) -> str:
    """Largest file for an icon name, for icons that GTK does not see."""
    if not name or "/" in name:
        return ""
    escaped = glob.escape(name)
    for data_dir in data_dirs():
        base = glob.escape(data_dir)
        found = [
            path for pattern in ("icons/hicolor/*/apps", "icons", "pixmaps")
            for path in glob.glob(f"{base}/{pattern}/{escaped}.*") if path.endswith(EXTENSIONS)
        ]  # fmt: skip
        if found:
            sizes = {p: int((re.findall(r"/(\d+)x\d+/", p) or ["0"])[0]) for p in found}
            return max(found, key=lambda p: (p.endswith(".svg"), sizes[p]))
    return ""


def inspect(pid: int, wm_class: str) -> dict:
    """How to start the program again, and names found in its files."""
    launch = detect_launch(Process.read(pid), wm_class)
    template = ""
    if launch.kind == "appimage":
        path = next(iter(sorted(Path(launch.app_dir).glob("*.desktop"))), None)
        template = read_file(str(path)).decode("utf-8", "replace") if path else ""
    asar = open_asar(launch.app_dir)
    return {
        "launch": asdict(launch),
        "template": template,
        "product_name": asar.product_name if asar else "",
    }


def embedded_icons(launch: dict) -> list[list]:
    """[label, contents] of icons that certainly belong to the program."""
    program = Launch(**launch)
    result = []
    if program.kind == "appimage" and program.app_dir:
        result.append(["AppImage", read_file(f"{program.app_dir}/.DirIcon")])
    for path in _webapp_icons(program)[:2]:
        result.append(["Web app", read_file(path)])
    if program.kind == "wine" and program.target:
        result.append(["Executável", icon_from_exe(program.target) or b""])
    return [item for item in result if item[1]]


def possible_icons(launch: dict, names: list[str]) -> list[list]:
    """[label, contents] of images that look like the program's icon."""
    program, known = Launch(**launch), set(names)
    result = []
    asar = open_asar(program.app_dir)
    if asar:
        ranked = sorted(
            ((name_score(f"/{n}", known), n) for n in asar.files
             if n.lower().endswith(EXTENSIONS)), key=lambda f: (-f[0], f[1]),
        )  # fmt: skip
        for points, name in ranked[:MAX_PER_SOURCE]:
            if points > 0:
                try:
                    result.append(["Electron", asar.read(name)])
                except (OSError, ValueError):
                    pass
    if program.app_dir:
        for path in nearby_files(program.app_dir, known)[: 2 * MAX_PER_SOURCE]:
            result.append(["Pasta do app", read_file(path)])
    return [item for item in result if item[1]]


def window_icon(xid: str, wm_class: str, pid: int) -> list | None:
    """Icon an X11 window declares, as [width, height, RGBA]."""
    xid = xid or _find_xid(wm_class, pid)
    if not xid:
        return None
    output = _xprop("-id", xid, "-notype", "32c", "_NET_WM_ICON")
    icon = parse_net_wm_icon([int(n) for n in re.findall(r"\d+", output.partition("=")[2])])
    return list(icon) if icon else None


# Helpers


def name_score(path: str, names: set[str]) -> int:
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


def nearby_files(directory: str, names: set[str], depth: int = 5) -> list[str]:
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
                score = name_score(f"{relative}/{name}", names)
                if score > 0:
                    found.append((score, os.path.join(base, name)))
        if visited > MAX_VISITED:
            break
    return [path for _, path in sorted(found, key=lambda f: (-f[0], f[1]))]


def _webapp_icons(launch: Launch) -> list[str]:
    """Icons that Chromium browsers keep for installed web apps."""
    flag = next((a for a in launch.argv if a.startswith("--app-id=")), "")
    if not flag:
        return []
    pattern = f"Web Applications/Manifest Resources/{flag.partition('=')[2]}/Icons/*.png"
    custom = next((a.partition("=")[2] for a in launch.argv if a.startswith("--user-data-dir=")), "")
    config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    root = Path(custom or config)
    found = [p for prefix in ("*/", "*/*/", "*/*/*/") for p in root.glob(prefix + pattern)]
    found.sort(key=lambda p: int(p.stem) if p.stem.isdigit() else 0, reverse=True)
    return [str(p) for p in found]


def _find_xid(wm_class: str, pid: int) -> str:
    """Match an X11 window by class and process when its XID is unknown."""
    listing = _xprop("-root", "_NET_CLIENT_LIST")
    for xid in re.findall(r"0x[0-9a-f]+", listing):
        info = _xprop("-id", xid, "WM_CLASS", "_NET_WM_PID")
        if f'"{wm_class}"' in info and f"= {pid}\n" in info + "\n":
            return xid
    return ""


def _xprop(*args: str) -> str:
    return run(["xprop", *args])[1]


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


# Running outside the sandbox: a JSON request on stdin, the answer on stdout


def encode(value) -> str:
    def default(item):
        if isinstance(item, bytes):
            return {"base64": base64.b64encode(item).decode()}
        raise TypeError(type(item))

    return json.dumps(value, default=default)


def decode(text: str):
    def hook(item):
        return base64.b64decode(item["base64"]) if item.keys() == {"base64"} else item

    return json.loads(text, object_hook=hook)


CALLABLE = {
    function.__name__: function
    for function in (run, read_file, entry_files, resolve, find_icon, inspect, embedded_icons,
                     possible_icons, window_icon)  # fmt: skip
}


def main():
    request = decode(sys.stdin.read())
    sys.stdout.write(encode(CALLABLE[request["function"]](*request["args"])))


if __name__ == "__main__":
    main()
