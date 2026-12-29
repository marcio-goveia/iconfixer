"""Puts together everything known about a picked window."""

from dataclasses import dataclass, field
from pathlib import Path

from iconfixer import entries as desktop
from iconfixer import host, icons
from iconfixer.entries import Draft, Entry
from iconfixer.i18n import _
from iconfixer.process import Launch
from iconfixer.window import WindowInfo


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
            if host.is_file(base.command[0]):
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
    host.forget()
    found = host.call("inspect", window.pid, window.wm_class)
    launch = Launch(**found["launch"])
    all_entries = desktop.load_entries()
    entry = desktop.match_entry(window, launch, all_entries)
    matched = desktop.shell_match(window, all_entries)

    template = Entry.load(Path("template.desktop"), found["template"])

    name = (
        (entry and entry.display_name)
        or (template and template.display_name)
        or (window.title if launch.kind in ("webapp", "steam") else "")
        or found["product_name"]
        or _pretty(launch.name)
        or window.title
        or window.wm_class
    )
    startup_class = desktop.startup_class(window, all_entries, entry)

    if entry and matched == entry.id:
        # Never touch a class that already works.
        startup_class = entry.get("StartupWMClass") or startup_class
        if icons.entry_icon_works(entry.get("Icon")):
            diagnosis = _("The launcher already matches the window and its icon exists. You can still change the icon.")
        else:
            diagnosis = _("The launcher matches the window, but its icon was not found.")
    elif entry:
        diagnosis = _("The app has a launcher, but it does not match this window.")
    else:
        diagnosis = _("No launcher (.desktop file) matches this window.")

    warnings = []
    if not startup_class:
        warnings.append(
            _("The window does not report its class, so GNOME may be unable to match it to the launcher.")
        )
    elif startup_class.lower() in desktop.GENERIC_CLASSES:
        warnings.append(
            _("The class “{name}” is generic: other apps that use it will show this icon too.")
            .format(name=startup_class)
        )
    if launch.dropped:
        warnings.append(
            _("Arguments left out of the command: {arguments}")
            .format(arguments=" ".join(launch.dropped))
        )
    if not launch.argv or not launch.argv[0]:
        warnings.append(_("Could not read the window's process. Fill in the command."))

    return Analysis(window, launch, all_entries, entry, template, name, startup_class,
                    icons.collect(window, launch, entry), diagnosis, warnings)  # fmt: skip
