# Third-party software in the AppImage

The AppImage includes Python, PyGObject, GTK 4, libadwaita, librsvg, the Adwaita icon
theme and the libraries they need, unmodified, from the Ubuntu packages of the build
machine. Their copyright notices are in `usr/share/licenses/libraries`. Many are under
the LGPL: they are separate shared libraries, so you can replace them by extracting the
AppImage with `--appimage-extract`. Their source code is available from Ubuntu.
