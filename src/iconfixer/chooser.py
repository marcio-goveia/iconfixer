"""The part of a page where an icon is chosen."""

from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

from iconfixer import icons
from iconfixer.containers import icon_from_exe
from iconfixer.i18n import _

ICON_SIZE = 64


class IconChooser(Adw.PreferencesGroup):
    """Shows candidates and accepts other files. The preview goes elsewhere in the page."""

    def __init__(self, candidates, fallback, on_changed, on_error, folder=""):
        browse = Gtk.Button(label=_("Other File…"), valign=Gtk.Align.CENTER, css_classes=["flat"])
        super().__init__(title=_("Icon"), header_suffix=browse)
        browse.connect("clicked", self._on_browse)
        self.preview = Gtk.Image(pixel_size=96, margin_bottom=12)
        self.fallback = fallback
        self.on_changed = on_changed
        self.on_error = on_error
        self.folder = folder
        self.candidates: list[icons.Candidate] = []
        self.flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.SINGLE, max_children_per_line=6,
            min_children_per_line=3, homogeneous=True, css_classes=["card"],
        )  # fmt: skip
        self.add(self.flow)
        self.no_icon = Gtk.Label(
            label=_("No icon found. Choose an image file."),
            margin_top=12, css_classes=["dim-label"],
        )  # fmt: skip
        self.add(self.no_icon)
        for candidate in candidates:
            self._add_candidate(candidate)
        self._select(0)
        self.flow.connect("selected-children-changed", self._on_selected)

    @property
    def selected(self) -> icons.Candidate | None:
        children = self.flow.get_selected_children()
        return self.candidates[children[0].get_index()] if children else None

    def _add_candidate(self, candidate):
        paintable = candidate.paintable(ICON_SIZE)
        if not paintable:
            return False
        self.candidates.append(candidate)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=8, margin_bottom=8)
        box.append(Gtk.Image(paintable=paintable, pixel_size=ICON_SIZE))
        detail = "" if candidate.theme_name or candidate.is_svg else f" · {candidate.size}px"
        box.append(Gtk.Label(label=_(candidate.label) + detail, css_classes=["caption"]))
        self.flow.append(box)
        return True

    def _select(self, index):
        self.no_icon.set_visible(not self.candidates)
        self.flow.set_visible(bool(self.candidates))
        child = self.flow.get_child_at_index(index)
        if child:
            self.flow.select_child(child)
        self._show_preview()

    def _show_preview(self):
        candidate = self.selected
        if candidate:
            self.preview.set_from_paintable(candidate.paintable(96))
        else:
            self.preview.set_from_icon_name(self.fallback)

    def _on_selected(self, _flow):
        self._show_preview()
        self.on_changed()

    def _on_browse(self, _button):
        images = Gtk.FileFilter(name=_("Images and executables"))
        for suffix in ("png", "svg", "ico", "xpm", "jpg", "jpeg", "webp", "exe"):
            images.add_suffix(suffix)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title=_("Choose an Icon"), filters=filters)
        if self.folder:
            dialog.set_initial_folder(Gio.File.new_for_path(self.folder))
        dialog.open(self.get_root(), None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error:
            return
        # Read here, not through host.call(): the user may choose any file, and
        # Flatpak hands over the ones outside the sandbox.
        try:
            exe = path.lower().endswith(".exe")
            data = icon_from_exe(path) if exe else Path(path).read_bytes()
        except OSError:
            data = None
        candidate = icons.from_bytes("Chosen", data) if data else None
        if candidate and self._add_candidate(candidate):
            self._select(len(self.candidates) - 1)
        else:
            self.on_error(_("That file has no square icon that can be used"))
