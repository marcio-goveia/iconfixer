"""Adds the AppImage to the applications menu, which no installer does for it."""

import os
import shutil
from pathlib import Path

from iconfixer import APP_ID, entries, host

DATA = Path(__file__).parent / "data"
SMALL_SIZES = ("16x16", "22x22", "24x24")


def _image() -> str:
    return os.environ.get("APPIMAGE", "") if os.environ.get("APPDIR") else ""


def can_integrate() -> bool:
    """Whether this is an AppImage that no menu entry starts."""
    if not _image():
        return False
    known = [e for e in entries.load_entries() if e.id == f"{APP_ID}.desktop"]
    return not any(e.command[:1] == [_image()] for e in known)


def integrate():
    icons = host.data_home() / "icons" / "hicolor"
    copies = [(f"{APP_ID}.svg", "scalable")]
    copies += [(f"{APP_ID}-small.svg", size) for size in SMALL_SIZES]
    for source, size in copies:
        target = icons / size / "apps" / f"{APP_ID}.svg"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA / source, target)
    # Changing the directory's date makes GNOME reload the icons.
    os.utime(icons)
    text = (DATA / f"{APP_ID}.desktop").read_text(encoding="utf-8")
    # A key file doubles the backslashes that the command itself needs.
    command = entries.quote_exec([_image()]).replace("\\", "\\\\")
    path = entries.user_dir() / f"{APP_ID}.desktop"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("Exec=iconfixer", f"Exec={command}"), encoding="utf-8")
    entries.update_database()
