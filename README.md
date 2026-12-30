# IconFixer

*[Leia em português](#português)*

Click a window that shows up without an icon in GNOME, and IconFixer creates or
fixes its `.desktop` file in `~/.local/share/applications`.

![The same window in GNOME's dock: a generic icon before, its own icon after](docs/before-after.png)

| 1. Click the window | 2. Check and confirm |
|---|---|
| ![A window highlighted by the picker](docs/pick.png) | ![The launcher that IconFixer suggests, with name, command and icon](docs/check.png) |

It also fixes types of file: choose **Fix a File Type**, then an extension and its icon.
IconFixer lists the extensions in your folders that have no icon, and registers the ones
that the system does not know.

| 1. Choose the extension | 2. Choose the icon |
|---|---|
| ![Extensions without an icon found in the user's folders](docs/extension.png) | ![Icons for the .garden extension, with a generated one selected](docs/file-type.png) |

## Install

Needs GNOME. Tested on GNOME 46 only; the extension also declares 45 and 47 to 49.
[Other desktops](https://github.com/marcio-goveia/iconfixer/issues/1) are not supported yet.

| Package | Install |
|---|---|
| `.deb` | `sudo apt install ./iconfixer_*_all.deb` |
| AppImage | `chmod +x IconFixer-*.AppImage`, then run it. Needs glibc 2.39 (Ubuntu 24.04) or newer |
| Flatpak | `flatpak install ./iconfixer-*.flatpak` |

On the first run, click **Turn On Extension** and log out and in once: on Wayland, GNOME
only loads new extensions at login.

**The Flatpak is not isolated from your system.** To find the command and the icon of
another program, it must read processes and files outside the sandbox, so it asks for the
`org.freedesktop.Flatpak` permission, which allows running any command.

From the source code, `./install.sh` installs for the current user and
`./install.sh --uninstall` removes it. The launcher points to this folder, so run it
again if you move the folder.

`iconfixer --pick` goes straight to picking, which is handy for a keyboard shortcut.

## How it works

The code is in `src/iconfixer`.

- `i18n.py` has the translations. The interface follows the system's language: English, or
  Portuguese when the system uses it.
- `extension_files/` is a GNOME Shell extension. Only the shell knows which window is
  under the pointer, its class, its process, and which entry it matched.
  `extension.py` installs it.
- `hostside.py` holds everything that reads processes and files. In the Flatpak it runs
  outside the sandbox, through `host.py`.
- `process.py` turns the process into a command: native programs, scripts,
  AppImage, Flatpak, Snap, Wine, Steam and browser web apps.
- `entries.py` looks for an existing entry to fix. System entries are never
  changed; a copy with the same id overrides them.
- `filetypes.py` finds out which icon an extension really gets, and installs another one.
- `icons.py` gathers icons from the current entry, the icon theme, the AppImage,
  the Electron archive, the Windows executable, the program's folder and the X11
  window. The chosen one is copied to `~/.local/share/icons/iconfixer`.

Entries that get replaced are kept in `~/.local/share/iconfixer/backups`.

### File types

GTK tries every icon name of a type, including the generic one, in a theme before it goes to
the next theme. So when a program installs its icon in `hicolor`, a generic icon in the
current theme hides it. IconFixer copies the icon to the user's part of the theme that wins,
in `~/.local/share/icons/<theme>`. Themes that do not inherit from that one are not covered.

New types, and new icons for types that already have one, are defined in
`~/.local/share/mime/packages/zz-iconfixer-*.xml`. A new type keeps opening with the same
programs when a sample file tells what it contains.

What was created for each type is listed in `~/.local/share/iconfixer/filetypes`. To remove it
at any time, open the extension again and click **Restore Original Icon**.

## Limits

- A window that reports no class may not be matchable by any `.desktop` file.
- A type can have several extensions, and they all get the same icon.
- Programs that share a generic class, such as `python3`, share the icon too.

## Development

```sh
python3 tests/test_core.py
packaging/build.sh          # or: packaging/build.sh deb appimage flatpak
```

The packages go to `dist/`. The AppImage needs `uv`, the `.deb` needs `dpkg-deb` and the
Flatpak needs the `org.gnome.Platform//50` runtime. `iconfixer --self-test` checks a package.

## License

[MIT](LICENSE). The AppImage also carries libraries under their own licenses.

## Português

Clique em uma janela que aparece sem ícone no GNOME e o IconFixer cria ou corrige o
`.desktop` dela em `~/.local/share/applications`.

Ele também corrige tipos de arquivo: clique em **Corrigir tipo de arquivo**, escolha a
extensão e depois o ícone. As extensões sem ícone das suas pastas já aparecem em uma lista.
Para voltar atrás, abra a extensão de novo e clique em **Restaurar ícone original**.

Instale o `.deb`, o AppImage ou o Flatpak, abra o app, clique em **Ativar extensão** e
entre de novo na sessão uma vez, para o GNOME carregá-la. O Flatpak precisa de acesso
amplo ao sistema para ver os outros programas, então não fica isolado dele. Os atalhos substituídos ficam em
`~/.local/share/iconfixer/backups`.
