"""Asks GNOME Shell which window the user clicks, through our extension."""

from collections.abc import Callable

from gi.repository import Gio, GLib

from iconfixer.window import WindowInfo

SHELL = "org.gnome.Shell"
PATH = "/io/github/marcio_goveia/IconFixer/Picker"
INTERFACE = "io.github.marcio_goveia.IconFixer.Picker"

Callback = Callable[[WindowInfo | None, str], None]


class Picker:
    def __init__(self):
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def available(self) -> bool:
        """Whether the shell has loaded the extension."""
        try:
            xml = self._bus.call_sync(
                SHELL, PATH, "org.freedesktop.DBus.Introspectable", "Introspect",
                None, GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 2000, None,
            ).unpack()[0]  # fmt: skip
        except GLib.Error:
            return False
        return INTERFACE in xml

    def pick(self, hint: str, callback: Callback):
        """Call back with (window, error); both empty means cancelled."""

        def finished(bus, result):
            try:
                text = bus.call_finish(result).unpack()[0]
            except GLib.Error as error:
                callback(None, error.message)
                return
            callback(WindowInfo.from_json(text), "")

        self._bus.call(
            SHELL, PATH, INTERFACE, "PickWindow", GLib.Variant("(s)", (hint,)),
            GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, GLib.MAXINT32, None, finished,
        )  # fmt: skip

    def refresh(self, window: WindowInfo) -> WindowInfo | None:
        """Make the shell match the window again. None when that fails."""
        try:
            text = self._bus.call_sync(
                SHELL, PATH, INTERFACE, "Refresh", GLib.Variant("(t)", (window.id,)),
                GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 2000, None,
            ).unpack()[0]  # fmt: skip
        except GLib.Error:
            return None
        return WindowInfo.from_json(text)
