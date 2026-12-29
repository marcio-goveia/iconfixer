"""Puts together everything known about a picked window."""

from dataclasses import dataclass, field
from pathlib import Path

from cracha import entries as desktop
from cracha import icons
from cracha.containers import open_asar
from cracha.entries import Draft, Entry
from cracha.process import Launch, Process, detect_launch
from cracha.window import WindowInfo


@dataclass
class Analysis:
    window: WindowInfo
    launch: Launch
    entries: list[Entry]
    # Existing entry worth fixing, if any.
    entry: Entry | None
    # Entry shipped inside the program (AppImage).
    template: Entry | None
    name: str
    startup_class: str
    icons: list[icons.Candidate]
    diagnosis: str
    warnings: list[str] = field(default_factory=list)

    def draft(self, base: Entry | None, name: str, command: str, icon: str,
              workdir: str, startup_class: str) -> Draft:  # fmt: skip
        values = {"Name": name, "Exec": command, "Icon": icon, "Path": workdir,
                  "StartupWMClass": startup_class}  # fmt: skip
        if base:
            return Draft(base.id, values, base)
        if self.template:
            for key in ("Comment", "Categories", "MimeType", "Keywords", "GenericName"):
                if self.template.get(key):
                    values[key] = self.template.get(key)
        return Draft(desktop.new_entry_id(startup_class, name, self.entries), values)

    def command_for(self, base: Entry | None) -> str:
        """Keep the entry's own command unless its program is gone."""
        if base and base.command:
            program = desktop.real_program(base.command[0])
            if Path(program).is_file():
                return base.get("Exec")
        suffix = ""
        if self.template and "%" in self.template.get("Exec"):
            code = self.template.get("Exec").rpartition("%")[2][:1]
            suffix = f" %{code}" if code in "uUfF" and code else ""
        return desktop.quote_exec(self.launch.argv) + suffix

    def workdir_for(self, base: Entry | None) -> str:
        return base.get("Path") if base else self.launch.workdir


def _pretty(name: str) -> str:
    text = name.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:] if text.islower() else text


def analyze(window: WindowInfo) -> Analysis:
    launch = detect_launch(Process.read(window.pid), window.wm_class)
    all_entries = desktop.load_entries()
    entry = desktop.match_entry(window, launch, all_entries)
    matched = desktop.shell_match(window, all_entries)

    template = None
    if launch.kind == "appimage":
        path = next(iter(sorted(Path(launch.app_dir).glob("*.desktop"))), None)
        template = Entry.load(path) if path else None
    asar = open_asar(launch.app_dir)

    name = (
        (entry and entry.display_name)
        or (template and template.display_name)
        or (window.title if launch.kind in ("webapp", "steam") else "")
        or (asar and asar.product_name)
        or _pretty(launch.name)
        or window.title
        or window.wm_class
    )
    startup_class = desktop.startup_class(window, all_entries, entry)

    if entry and matched == entry.id:
        # Never touch a class that already works.
        startup_class = entry.get("StartupWMClass") or startup_class
        if icons.entry_icon_works(entry.get("Icon")):
            diagnosis = "O atalho já está associado à janela e o ícone existe. Se quiser, troque o ícone."
        else:
            diagnosis = "O atalho está associado à janela, mas o ícone dele não foi encontrado."
    elif entry:
        diagnosis = "Existe um atalho para o app, mas ele não está associado a esta janela."
    else:
        diagnosis = "Nenhum atalho .desktop corresponde a esta janela."

    warnings = []
    if not startup_class:
        warnings.append(
            "A janela não informa sua classe, então o GNOME pode não conseguir associá-la ao atalho."
        )
    elif startup_class.lower() in desktop.GENERIC_CLASSES:
        warnings.append(
            f"A classe “{startup_class}” é genérica: outros apps que usam a mesma classe "
            "também vão aparecer com este ícone."
        )
    if launch.dropped:
        warnings.append("Argumentos deixados de fora do comando: " + " ".join(launch.dropped))
    if not launch.argv or not launch.argv[0]:
        warnings.append("Não foi possível ler o processo da janela. Preencha o comando.")

    return Analysis(window, launch, all_entries, entry, template, name, startup_class,
                    icons.collect(window, launch, entry, asar), diagnosis, warnings)  # fmt: skip
