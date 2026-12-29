# Crachá

*[Leia em português](#português)*

Click a window that shows up without an icon in GNOME, and Crachá creates or
fixes its `.desktop` file in `~/.local/share/applications`.

## Install

Needs GNOME, GTK 4, libadwaita and PyGObject. Tested on GNOME 46 only; the extension
also declares 45 and 47 to 49. Other desktops are not supported yet.

```sh
./install.sh              # remove with ./install.sh --uninstall
```

Log out and in once: on Wayland, GNOME only loads new extensions at login. The launcher points to this folder, so run `install.sh`
again if you move it.

`./run.sh --pick` goes straight to picking, which is handy for a keyboard shortcut.

## How it works

The code is in `src/cracha`.

- `extension_files/` is a GNOME Shell extension. Only the shell knows which window is
  under the pointer, its class, its process, and which entry it matched.
  `extension.py` installs it.
- `process.py` turns the process into a command: native programs, scripts,
  AppImage, Flatpak, Snap, Wine, Steam and browser web apps.
- `entries.py` looks for an existing entry to fix. System entries are never
  changed; a copy with the same id overrides them.
- `icons.py` gathers icons from the current entry, the icon theme, the AppImage,
  the Electron archive, the Windows executable, the program's folder and the X11
  window. The chosen one is copied to `~/.local/share/icons/cracha`.

Entries that get replaced are kept in `~/.local/share/cracha/backups`.

## Limits

- A window that reports no class may not be matchable by any `.desktop` file.
- Programs that share a generic class, such as `python3`, share the icon too.

## Tests

```sh
python3 tests/test_core.py
```

## Português

Clique em uma janela que aparece sem ícone no GNOME e o Crachá cria ou corrige o
`.desktop` dela em `~/.local/share/applications`.

Rode `./install.sh`, encerre a sessão e entre de novo uma vez, para o GNOME
carregar a extensão. Os atalhos substituídos ficam em
`~/.local/share/cracha/backups`.
