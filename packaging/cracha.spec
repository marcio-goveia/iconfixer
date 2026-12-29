# PyInstaller recipe for the AppImage: Python, PyGObject, GTK 4 and libadwaita.
from pathlib import Path

source = Path(SPECPATH).parent / "src"

analysis = Analysis(
    [str(Path(SPECPATH) / "launcher.py")],
    pathex=[str(source)],
    datas=[
        (str(source / "cracha" / "data"), "cracha/data"),
        (str(source / "cracha" / "extension_files"), "cracha/extension_files"),
    ],
    hiddenimports=["gi.repository.Adw", "gi.repository.Gtk", "gi.repository.GdkPixbuf"],
    hooksconfig={
        "gi": {
            "icons": ["Adwaita"],
            "themes": [],
            "languages": ["pt_BR", "en"],
            "module-versions": {"Gtk": "4.0", "Gdk": "4.0"},
        }
    },
    excludes=["tkinter", "PIL", "numpy"],
)
exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="cracha", console=True)
COLLECT(exe, analysis.binaries, analysis.datas, name="cracha")
