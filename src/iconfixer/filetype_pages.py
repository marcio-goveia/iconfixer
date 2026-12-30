"""Pages that give an icon to a type of file."""

import threading
import traceback
from pathlib import Path

from gi.repository import Adw, GLib, Gtk

from iconfixer import filetypes, host
from iconfixer.chooser import IconChooser
from iconfixer.i18n import _

MAX_ROWS = 40


class FileTypePages:
    """Choose an extension, then its icon, then see the result."""

    def __init__(self, window):
        self.window = window
        self.nav = window.nav
        self.toast = window.toast

    def open(self):
        self.nav.pop_to_tag("start")
        self.nav.push(self._extension_page())
        threading.Thread(target=self._scan, args=(self.found_group,), daemon=True).start()

    # Choosing the extension

    def _extension_page(self):
        page = Adw.PreferencesPage()
        browse = Gtk.Button(label=_("Choose a File…"), valign=Gtk.Align.CENTER, css_classes=["flat"])
        browse.connect("clicked", self._on_browse)
        group = Adw.PreferencesGroup(
            title=_("Which extension?"),
            description=_("Type it, or choose a file that has it."), header_suffix=browse,
        )  # fmt: skip
        self.extension_row = Adw.EntryRow(title=_("Extension, such as .rpp"), show_apply_button=True)
        self.extension_row.connect("apply", self._on_typed)
        # Without this, Enter does nothing when the text was not changed.
        self.extension_row.connect("entry-activated", self._on_typed)
        group.add(self.extension_row)
        page.add(group)

        self.found_group = Adw.PreferencesGroup(title=_("Without an icon in your folders"))
        self.spinner = Gtk.Spinner(spinning=True, margin_top=12)
        self.found_group.add(self.spinner)
        page.add(self.found_group)
        self.samples: dict[str, str] = {}
        return self.window.make_page(page, _("Fix a File Type"), "extension")

    def _scan(self, group):
        """Runs in a thread; only the icon theme needs the main one."""
        try:
            found = host.call("scan_extensions")
        except Exception:  # The list is only a shortcut.
            traceback.print_exc()
            found = []
        GLib.idle_add(self._show_found, group, found)

    def _show_found(self, group, found):
        if group is not self.found_group:
            return GLib.SOURCE_REMOVE
        self.samples = {extension.lower(): sample for extension, sample, _count in found}
        counts = {extension: count for extension, _sample, count in found}
        try:
            missing = [t for t in filetypes.find_types(list(counts)) if t.needs_icon]
        except (OSError, GLib.Error):
            traceback.print_exc()
            missing = []
        group.remove(self.spinner)
        for file_type in missing[:MAX_ROWS]:
            extension = file_type.extension
            row = Adw.ActionRow(
                title=f".{extension}", activatable=True,
                subtitle=_("Files found: {count}").format(count=counts[extension]),
            )  # fmt: skip
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _row, e=extension: self.inspect(e))
            group.add(row)
        if not missing:
            group.add(Gtk.Label(label=_("None found."), xalign=0, css_classes=["dim-label"]))
        return GLib.SOURCE_REMOVE

    def _on_typed(self, row):
        extension = filetypes.parse_extension(row.get_text())
        if extension:
            self.inspect(extension)
        else:
            self.toast(_("That is not a file extension"))

    def _on_browse(self, _button):
        dialog = Gtk.FileDialog(title=_("Choose a File"))
        dialog.open(self.window, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error:
            return
        extension = filetypes.parse_extension(Path(path).suffix) if path else ""
        if extension:
            self.inspect(extension, path)
        else:
            self.toast(_("That file has no extension"))

    # Choosing the icon

    def inspect(self, extension, sample=""):
        page = self.nav.get_visible_page()
        if page and page.get_tag() == "type":
            return  # Enter sends both signals of the row.
        try:
            file_type = filetypes.inspect(extension, sample or self.samples.get(extension.lower(), ""))
            candidates = filetypes.collect(file_type)
        except (OSError, GLib.Error) as error:
            self.toast(_("Could not check the extension: {error}").format(error=error))
            return
        self.nav.push(self._type_page(file_type, candidates))

    @staticmethod
    def _diagnosis(file_type):
        if not file_type.mime:
            return _("The system does not know this extension. IconFixer will register it.")
        if file_type.created:
            return _("IconFixer changed the icon of this type.")
        if file_type.has_own_icon:
            return _("This type already has an icon. You can still change it.")
        return _("The system knows this type, but shows a generic icon for it.")

    def _type_page(self, file_type, candidates):
        page = Adw.PreferencesPage()
        self.chooser = IconChooser(candidates, "text-x-generic", self._validate, self.toast)
        summary = Adw.PreferencesGroup()
        summary.add(self.chooser.preview)
        summary.add(Gtk.Label(label=f".{file_type.extension}", css_classes=["title-2"]))
        summary.add(Gtk.Label(label=self._diagnosis(file_type), wrap=True, margin_top=6,
                              justify=Gtk.Justification.CENTER, css_classes=["dim-label"]))  # fmt: skip
        if file_type.created:
            restore = Gtk.Button(label=_("Restore Original Icon"), halign=Gtk.Align.CENTER,
                                 margin_top=12, css_classes=["pill"])  # fmt: skip
            restore.connect("clicked", self._on_restore, file_type)
            summary.add(restore)
        page.add(summary)
        page.add(self.chooser)

        note = _("Applies to all files of the type {type}.").format(type=file_type.new_mime)
        bottom, _note, self.save_button, content = self.window.make_bottom_bar(note)
        content.set_label(_("Fix Icon"))
        self.save_button.connect("clicked", self._on_save, file_type)
        self._validate()
        return self.window.make_page(page, _("Choose the Icon"), "type", bottom)

    def _validate(self):
        self.save_button.set_sensitive(self.chooser.selected is not None)

    def _on_save(self, _button, file_type):
        try:
            saved = filetypes.save(file_type, self.chooser.selected)
        except (OSError, GLib.Error) as error:
            self.toast(_("Could not save: {error}").format(error=error))
            return
        try:
            shown = filetypes.is_shown(file_type, saved)
        except (OSError, GLib.Error):
            traceback.print_exc()
            shown = False
        self.nav.pop_to_tag("start")
        self.nav.push(self._done_page(file_type, saved, shown))

    def _on_restore(self, _button, file_type):
        try:
            filetypes.restore(file_type)
        except OSError as error:
            self.toast(_("Could not restore: {error}").format(error=error))
            return
        self.nav.pop_to_tag("start")
        self.toast(_("Original icon restored"))

    # Result

    def _done_page(self, file_type, saved, shown):
        if shown:
            title = _("Icon Saved")
            text = _("If the old icon is still there, close all windows of the file manager and "
                     "open it again.")  # fmt: skip
        else:
            title = _("Icon Saved, but Not in Use")
            text = _("Something else in the system decides the icon of this type. You can undo "
                     "the change.")  # fmt: skip
        page = Adw.StatusPage(icon_name="emblem-ok-symbolic" if shown else "dialog-warning-symbolic",
                              title=title, description=text)  # fmt: skip
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        box.append(Gtk.Label(label=f".{file_type.extension} · {file_type.new_mime}", selectable=True,
                             focusable=False, wrap=True, css_classes=["dim-label"]))  # fmt: skip
        again = Gtk.Button(label=_("Fix Another Type"), css_classes=["suggested-action", "pill"])
        again.connect("clicked", lambda _button: self.open())
        undo = Gtk.Button(label=_("Undo"), css_classes=["pill"])
        undo.connect("clicked", self._on_undo, saved)
        box.append(again)
        box.append(undo)
        page.set_child(box)
        return self.window.make_page(page, _("Done"), "done")

    def _on_undo(self, _button, saved):
        try:
            saved.undo()
        except OSError as error:
            self.toast(_("Could not undo: {error}").format(error=error))
            return
        self.nav.pop_to_tag("start")
        self.toast(_("Change undone"))
