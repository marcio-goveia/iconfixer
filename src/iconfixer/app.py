"""User interface."""

import sys
import traceback
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from iconfixer import APP_ID, __version__, extension, host, icons, integration  # noqa: E402
from iconfixer import entries as desktop  # noqa: E402
from iconfixer.analysis import Analysis, analyze  # noqa: E402
from iconfixer.picker import Picker  # noqa: E402
from iconfixer.window import WindowInfo  # noqa: E402

HINT = "Clique na janela sem ícone · Esc cancela"
ICON_SIZE = 64
REFRESH_ATTEMPTS = 8


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="IconFixer", default_width=620, default_height=760)
        self.picker = Picker()
        self.analysis: Analysis | None = None
        self.candidates: list[icons.Candidate] = []
        self.saved: desktop.Saved | None = None

        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)
        self.nav = Adw.NavigationView()
        self.toasts.set_child(self.nav)
        self.nav.add(self._start_page())
        if extension.needs_update():
            # Loaded by the shell at the next login.
            self._on_activate(None)

    # Pages

    def _start_page(self):
        self.start_status = Adw.StatusPage(icon_name=APP_ID)
        self._fill_start_page()
        return self._page(self.start_status, "IconFixer", "start")

    def _fill_start_page(self):
        """Offer picking, or whatever is missing for it to work."""
        button = Gtk.Button(css_classes=["suggested-action", "pill"], halign=Gtk.Align.CENTER)
        if self.picker.available():
            title = "Qual janela está sem ícone?"
            text = "Clique no botão e depois na janela do app."
            button.set_label("Escolher janela")
            button.connect("clicked", lambda _b: self.start_picking())
        elif not extension.is_gnome():
            title = "Funciona apenas no GNOME"
            text = "O IconFixer ainda não sabe identificar janelas em outros ambientes."
            button = None
        elif extension.extensions_disabled():
            title = "As extensões estão desligadas"
            text = "Ligue as extensões no app Extensões do GNOME e abra o IconFixer de novo."
            button = None
        elif extension.is_installed():
            title = "Falta entrar de novo na sessão"
            text = "O GNOME só carrega a extensão do IconFixer no próximo login."
            button.set_label("Encerrar sessão…")
            button.connect("clicked", lambda _b: extension.request_logout())
        else:
            title = "Ative a seleção de janelas"
            text = (
                "O GNOME só revela em qual janela você clicou por meio de uma extensão. "
                "O IconFixer já traz a dele; depois de ativar, entre de novo na sessão uma vez."
            )
            button.set_label("Ativar extensão")
            button.connect("clicked", self._on_activate)
        self.start_status.set_title(title)
        self.start_status.set_description(text)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        if button:
            box.append(button)
        if integration.can_integrate():
            add = Gtk.Button(label="Adicionar o IconFixer ao menu", css_classes=["pill"])
            add.connect("clicked", self._on_integrate)
            box.append(add)
        self.start_status.set_child(box)

    def _on_integrate(self, _button):
        try:
            integration.integrate()
        except OSError as error:
            self._toast(f"Não foi possível adicionar ao menu: {error}")
            return
        self._fill_start_page()
        self._toast("O IconFixer está no menu de aplicativos")

    def _on_activate(self, _button):
        try:
            extension.install()
        except (OSError, GLib.Error) as error:
            self._toast(f"Não foi possível instalar a extensão: {error}")
        self._fill_start_page()

    @staticmethod
    def _page(child, title, tag, *header_end):
        header = Adw.HeaderBar()
        for widget in header_end:
            header.pack_end(widget)
        view = Adw.ToolbarView(content=child)
        view.add_top_bar(header)
        return Adw.NavigationPage(child=view, title=title, tag=tag)

    def _result_page(self, analysis: Analysis):
        save = Gtk.Button(label="Salvar", css_classes=["suggested-action"])
        save.connect("clicked", self._on_save)
        self.save_button = save

        page = Adw.PreferencesPage()

        summary = Adw.PreferencesGroup()
        self.preview = Gtk.Image(pixel_size=96, margin_bottom=12)
        summary.add(self.preview)
        summary.add(Gtk.Label(label=analysis.window.title or analysis.name, wrap=True,
                              justify=Gtk.Justification.CENTER, css_classes=["title-2"]))  # fmt: skip
        summary.add(Gtk.Label(label=analysis.diagnosis, wrap=True, margin_top=6,
                              justify=Gtk.Justification.CENTER, css_classes=["dim-label"]))  # fmt: skip
        for warning in analysis.warnings:
            summary.add(Gtk.Label(label=warning, wrap=True, margin_top=6,
                                  justify=Gtk.Justification.CENTER, css_classes=["warning"]))  # fmt: skip
        page.add(summary)

        browse = Gtk.Button(label="Outro arquivo…", valign=Gtk.Align.CENTER, css_classes=["flat"])
        browse.connect("clicked", self._on_browse)
        icon_group = Adw.PreferencesGroup(title="Ícone", header_suffix=browse)
        self.flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.SINGLE, max_children_per_line=6,
            min_children_per_line=3, homogeneous=True, css_classes=["card"],
        )  # fmt: skip
        self.flow.connect("selected-children-changed", self._on_icon_selected)
        icon_group.add(self.flow)
        self.no_icon = Gtk.Label(
            label="Nenhum ícone encontrado. Escolha um arquivo de imagem.",
            margin_top=12, css_classes=["dim-label"],
        )  # fmt: skip
        icon_group.add(self.no_icon)
        page.add(icon_group)

        group = Adw.PreferencesGroup(title="Atalho")
        self.target = None
        if analysis.entry:
            self.target = Adw.ComboRow(title="Destino", model=Gtk.StringList.new([
                f"Corrigir “{analysis.entry.display_name}”", "Criar um atalho novo",
            ]))  # fmt: skip
            self.target.connect("notify::selected", lambda *_: self._fill_target())
            group.add(self.target)
        self.name_row = Adw.EntryRow(title="Nome", text=analysis.name)
        self.command_row = Adw.EntryRow(title="Comando")
        self.workdir_row = Adw.EntryRow(title="Pasta de trabalho (opcional)")
        self.class_row = Adw.EntryRow(title="Classe da janela", text=analysis.startup_class)
        self.path_row = Adw.ActionRow(title="Arquivo", css_classes=["property"], subtitle_lines=2)
        for row in (self.name_row, self.command_row, self.workdir_row, self.class_row):
            group.add(row)
            row.connect("changed", lambda *_: self._validate())
        group.add(self.path_row)
        page.add(group)

        self.candidates = []
        for candidate in analysis.icons:
            self._add_candidate(candidate)
        self._fill_target()
        self._select_icon(0)
        return self._page(page, "Conferir atalho", "result", save)

    def _done_page(self, draft: desktop.Draft):
        page = Adw.StatusPage(icon_name="emblem-ok-symbolic", title="Atalho salvo")
        self.done_status = page
        page.set_description("Conferindo se o GNOME reconheceu a janela…")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        path = str(draft.path)
        box.append(Gtk.Label(label=path, selectable=True, focusable=False,
                             wrap=True, max_width_chars=48, css_classes=["dim-label"]))  # fmt: skip
        again = Gtk.Button(label="Corrigir outra janela", css_classes=["suggested-action", "pill"])
        again.connect("clicked", lambda _b: self.start_picking())
        undo = Gtk.Button(label="Desfazer", css_classes=["pill"])
        undo.connect("clicked", self._on_undo)
        box.append(again)
        box.append(undo)
        page.set_child(box)
        return self._page(page, "Pronto", "done")

    # Picking

    def start_picking(self):
        if not self.picker.available():
            self.nav.pop_to_tag("start")
            self._fill_start_page()
            self.present()
            return
        self.set_visible(False)
        # Give the shell time to take our window off the screen.
        GLib.timeout_add(250, self._pick)

    def _pick(self):
        self.picker.pick(HINT, self._on_picked)
        return GLib.SOURCE_REMOVE

    def _on_picked(self, window: WindowInfo | None, error: str):
        self.present()
        if error:
            self._toast(f"Não foi possível escolher a janela: {error}")
        if not window:
            return
        self.analyze_window(window)

    def analyze_window(self, window: WindowInfo):
        spinner = Gtk.Spinner(spinning=True, width_request=48, height_request=48,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)  # fmt: skip
        self.nav.pop_to_tag("start")
        self.nav.push(self._page(spinner, "Analisando…", "busy"))

        # Gtk.IconTheme must stay on this thread; the delay lets the page show up.
        GLib.timeout_add(100, self._analyze, window)

    def _analyze(self, window):
        try:
            self._on_analyzed(analyze(window), None)
        except Exception as error:  # Shown to the user.
            traceback.print_exc()
            self._on_analyzed(None, error)
        return GLib.SOURCE_REMOVE

    def _on_analyzed(self, analysis, error):
        self.nav.pop_to_tag("start")
        if error:
            self._toast(f"Falha ao analisar a janela: {error}")
        else:
            self.analysis = analysis
            self.nav.push(self._result_page(analysis))

    # Editing

    @property
    def base(self):
        reuse = self.target is not None and self.target.get_selected() == 0
        return self.analysis.entry if reuse else None

    def _fill_target(self):
        self.command_row.set_text(self.analysis.command_for(self.base))
        self.workdir_row.set_text(self.analysis.workdir_for(self.base))
        self._validate()

    def _draft(self, icon=""):
        return self.analysis.draft(
            self.base, self.name_row.get_text().strip(), self.command_row.get_text().strip(),
            icon, self.workdir_row.get_text().strip(), self.class_row.get_text().strip(),
        )  # fmt: skip

    def _validate(self):
        ready = self.name_row.get_text().strip() and self.command_row.get_text().strip()
        self.save_button.set_sensitive(bool(ready and self._selected_icon()))
        self.path_row.set_subtitle(GLib.markup_escape_text(str(self._draft().path)))

    def _add_candidate(self, candidate):
        paintable = candidate.paintable(ICON_SIZE)
        if not paintable:
            return False
        self.candidates.append(candidate)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=8, margin_bottom=8)
        box.append(Gtk.Image(paintable=paintable, pixel_size=ICON_SIZE))
        detail = "" if candidate.theme_name or candidate.is_svg else f" · {candidate.size}px"
        box.append(Gtk.Label(label=candidate.label + detail, css_classes=["caption"]))
        self.flow.append(box)
        return True

    def _select_icon(self, index):
        self.no_icon.set_visible(not self.candidates)
        self.flow.set_visible(bool(self.candidates))
        child = self.flow.get_child_at_index(index)
        if child:
            self.flow.select_child(child)
        self._on_icon_selected()

    def _selected_icon(self):
        selected = self.flow.get_selected_children()
        return self.candidates[selected[0].get_index()] if selected else None

    def _on_icon_selected(self, *_args):
        candidate = self._selected_icon()
        if candidate:
            self.preview.set_from_paintable(candidate.paintable(96))
        else:
            self.preview.set_from_icon_name("application-x-executable")
        self._validate()

    def _on_browse(self, _button):
        images = Gtk.FileFilter(name="Imagens e executáveis")
        for suffix in ("png", "svg", "ico", "xpm", "jpg", "jpeg", "webp", "exe"):
            images.add_suffix(suffix)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title="Escolher ícone", filters=filters)
        if self.analysis.launch.app_dir:
            dialog.set_initial_folder(Gio.File.new_for_path(self.analysis.launch.app_dir))
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error:
            return
        if path.lower().endswith(".exe"):
            data = icons.icon_from_exe(path)
            candidate = icons.from_bytes("Escolhido", data) if data else None
        else:
            candidate = icons.from_file("Escolhido", path)
        if candidate and self._add_candidate(candidate):
            self._select_icon(len(self.candidates) - 1)
        else:
            self._toast("Esse arquivo não tem um ícone quadrado que possa ser usado")

    # Saving

    def _on_save(self, _button):
        draft = self._draft()
        try:
            icon = icons.install(self._selected_icon(), draft.entry_id)
            draft = self._draft(icon)
            original = desktop.validate(draft.base.keys.to_data()[0]) if draft.base else []
            errors = [e for e in desktop.validate(draft.render()) if e not in original]
            if errors:
                self._toast(f"Atalho inválido: {errors[0]}")
                return
            self.saved = desktop.save(draft)
        except (OSError, GLib.Error) as error:
            self._toast(f"Não foi possível salvar: {error}")
            return
        self.nav.pop_to_tag("start")
        self.nav.push(self._done_page(draft))
        GLib.timeout_add(700, self._check, self.done_status, draft.entry_id, [0])

    def _check(self, status, entry_id, attempts):
        """Ask the shell to match the window again and report what happened."""
        window = self.picker.refresh(self.analysis.window)
        attempts[0] += 1
        if window and window.app_id == entry_id:
            status.set_description("O GNOME já associou a janela a este atalho.")
        elif window and attempts[0] < REFRESH_ATTEMPTS:
            return GLib.SOURCE_CONTINUE
        elif window:
            status.set_title("Atalho salvo, mas não associado")
            status.set_description(
                "O GNOME ainda não reconhece a janela. Feche o app e abra pelo novo atalho; "
                "se continuar, confira a classe da janela."
            )
        else:
            status.set_description("Feche e abra o app para o ícone aparecer.")
        return GLib.SOURCE_REMOVE

    def _on_undo(self, _button):
        try:
            self.saved.undo()
        except OSError as error:
            self._toast(f"Não foi possível desfazer: {error}")
            return
        self.nav.pop_to_tag("start")
        self._toast("Alteração desfeita")

    def _toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=6))


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.add_main_option("pick", ord("p"), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Escolher uma janela imediatamente", None)  # fmt: skip
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        icons.theme().add_search_path(str(Path(__file__).parent / "data"))

    def do_command_line(self, command_line):
        pick = command_line.get_options_dict().contains("pick")
        if not self.window:
            self.window = MainWindow(self)
        if pick:
            self.window.start_picking()
        else:
            self.window.present()
        return 0


def self_test() -> int:
    """Check that a package has everything it needs. Works without a display."""
    data = Path(__file__).parent / "data"
    icon = icons.from_bytes("", (data / f"{APP_ID}.svg").read_bytes())
    checks = {
        "svg": icon is not None and icon.pixbuf(64) is not None,
        "extension": (extension.BUNDLED / "extension.js").is_file(),
        "desktop entry": (data / f"{APP_ID}.desktop").is_file(),
        "system": host.is_file("sh"),
        "system programs": host.call("run", ["sh", "-c", "ls / >/dev/null"])[0] == 0,
        "entries": bool(desktop.load_entries()),
    }
    print(f"IconFixer {__version__}, GTK 4.{Gtk.get_minor_version()}, libadwaita 1.{Adw.MINOR_VERSION}")
    for name, passed in checks.items():
        print(f"{name}: {'ok' if passed else 'FAILED'}")
    return 0 if all(checks.values()) else 1


def main():
    if "--self-test" in sys.argv:
        return self_test()
    GLib.set_prgname(APP_ID)
    return Application().run(sys.argv)
