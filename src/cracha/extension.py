"""Installs the GNOME Shell extension that ships with the app."""

import json
import os
import shutil
from pathlib import Path

from gi.repository import Gio, GLib

UUID = "cracha@marcio-goveia.github.io"
BUNDLED = Path(__file__).parent / "extension_files" / UUID


def _user_copy() -> Path:
    return Path(GLib.get_user_data_dir()) / "gnome-shell" / "extensions" / UUID


def _version(directory: Path) -> int:
    try:
        return int(json.loads((directory / "metadata.json").read_text())["version"])
    except (OSError, ValueError, KeyError):
        return 0


def _settings() -> Gio.Settings | None:
    source = Gio.SettingsSchemaSource.get_default()
    if not source or not source.lookup("org.gnome.shell", True):
        return None
    return Gio.Settings.new("org.gnome.shell")


def is_gnome() -> bool:
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")


def is_installed() -> bool:
    """Whether the extension is in place and enabled, even if not loaded yet."""
    settings = _settings()
    return bool(
        settings
        and _version(_user_copy())
        and UUID in settings.get_strv("enabled-extensions")
    )


def extensions_disabled() -> bool:
    """Whether the user turned all extensions off."""
    settings = _settings()
    return bool(settings and settings.get_boolean("disable-user-extensions"))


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
    settings = _settings()
    if not settings:
        return
    for key, wanted in (("enabled-extensions", enable), ("disabled-extensions", False)):
        others = [u for u in settings.get_strv(key) if u != UUID]
        settings.set_strv(key, [*others, UUID] if wanted else others)
    Gio.Settings.sync()


def request_logout():
    """Open GNOME's own log out dialog, which asks for confirmation."""
    Gio.bus_get_sync(Gio.BusType.SESSION).call(
        "org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager",
        "Logout", GLib.Variant("(u)", (0,)), None, Gio.DBusCallFlags.NONE, -1, None, None,
    )  # fmt: skip
