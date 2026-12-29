"""Installs the GNOME Shell extension that ships with the app."""

import json
import os
import shutil
from pathlib import Path

from gi.repository import Gio, GLib

from iconfixer import host

UUID = "iconfixer@marcio-goveia.github.io"
BUNDLED = Path(__file__).parent / "extension_files" / UUID


def _user_copy() -> Path:
    return host.data_home() / "gnome-shell" / "extensions" / UUID


def _version(directory: Path) -> int:
    try:
        return int(json.loads((directory / "metadata.json").read_text())["version"])
    except (OSError, ValueError, KeyError):
        return 0


def _get(key: str):
    """Value of a GNOME Shell setting, None when there is no GNOME Shell."""
    # The tool sees the system's settings even from inside a package.
    code, output, _ = host.call("run", ["gsettings", "get", "org.gnome.shell", key])
    return GLib.Variant.parse(None, output.strip(), None, None).unpack() if code == 0 else None


def is_gnome() -> bool:
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")


def is_installed() -> bool:
    """Whether the extension is in place and enabled, even if not loaded yet."""
    return bool(_version(_user_copy())) and UUID in (_get("enabled-extensions") or [])


def extensions_disabled() -> bool:
    """Whether the user turned all extensions off."""
    return bool(_get("disable-user-extensions"))


def needs_update() -> bool:
    return 0 < _version(_user_copy()) < _version(BUNDLED)


def install():
    """Copy and enable the extension. GNOME loads it at the next login."""
    target = _user_copy()
    target.mkdir(parents=True, exist_ok=True)
    for file in BUNDLED.iterdir():
        shutil.copyfile(file, target / file.name)
    _set_enabled(True)


def uninstall():
    _set_enabled(False)
    shutil.rmtree(_user_copy(), ignore_errors=True)


def _set_enabled(enable: bool):
    # gnome-extensions cannot enable an extension the shell has not loaded yet.
    for key, wanted in (("enabled-extensions", enable), ("disabled-extensions", False)):
        current = _get(key)
        if current is None:
            raise OSError("GNOME Shell settings not found")
        value = [u for u in current if u != UUID] + ([UUID] if wanted else [])
        if value != current:
            text = GLib.Variant("as", value).print_(True)
            code, _, error = host.call("run", ["gsettings", "set", "org.gnome.shell", key, text])
            if code:
                raise OSError(error.strip())


def request_logout():
    """Open GNOME's own log out dialog, which asks for confirmation."""
    Gio.bus_get_sync(Gio.BusType.SESSION).call(
        "org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager",
        "Logout", GLib.Variant("(u)", (0,)), None, Gio.DBusCallFlags.NONE, -1, None, None,
    )  # fmt: skip
