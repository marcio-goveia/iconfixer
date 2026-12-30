#!/usr/bin/env bash
# Build the packages into dist/.
#
#   packaging/build.sh [all|deb|appimage|flatpak]...
#
# The AppImage takes GTK and libadwaita from this machine, so build it on the
# oldest system it must support (Ubuntu 24.04).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
BUILD="$HERE/build"
DIST="$ROOT/dist"

APP_ID="io.github.marcio_goveia.IconFixer"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/iconfixer/__init__.py")"
ARCH="$(uname -m)"
RUNTIME_VERSION="${RUNTIME_VERSION:-50}"
PYINSTALLER_VERSION="${PYINSTALLER_VERSION:-}"

log() { printf '\n==> %s\n' "$*"; }

# Packages must not depend on the builder's umask.
fix_permissions() { chmod -R u+rwX,go+rX,go-w "$@"; }

install_desktop_files() {  # install_desktop_files <prefix>/share
    local data="$ROOT/src/iconfixer/data" size
    install -Dm644 "$data/$APP_ID.desktop" "$1/applications/$APP_ID.desktop"
    install -Dm644 "$data/$APP_ID.svg" "$1/icons/hicolor/scalable/apps/$APP_ID.svg"
    for size in 16x16 22x22 24x24; do
        install -Dm644 "$data/$APP_ID-small.svg" "$1/icons/hicolor/$size/apps/$APP_ID.svg"
    done
    install -Dm644 "$HERE/$APP_ID.metainfo.xml" "$1/metainfo/$APP_ID.metainfo.xml"
}

install_app() {  # install_app <prefix>
    mkdir -p "$1/share/iconfixer"
    cp -r "$ROOT/src/iconfixer" "$1/share/iconfixer/iconfixer"
    find "$1/share/iconfixer" -name __pycache__ -prune -exec rm -rf {} +
    install -Dm755 "$HERE/launcher.sh" "$1/bin/iconfixer"
    install_desktop_files "$1/share"
}

build_deb() {
    log ".deb"
    local root="$BUILD/deb"
    rm -rf "$root" && mkdir -p "$root/DEBIAN"
    install_app "$root/usr"
    install -Dm644 "$HERE/deb/copyright" "$root/usr/share/doc/iconfixer/copyright"
    local size
    size="$(du -sk --exclude=DEBIAN "$root" | cut -f1)"
    sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$size/" "$HERE/deb/control" > "$root/DEBIAN/control"
    fix_permissions "$root"
    dpkg-deb --root-owner-group -Zxz --build "$root" "$DIST/iconfixer_${VERSION}_all.deb"
}

appimagetool() {
    local tool="$BUILD/tools/appimagetool-$ARCH.AppImage"
    if [ ! -x "$tool" ]; then
        mkdir -p "$BUILD/tools"
        curl -fL --retry 3 -o "$tool" \
            "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
        chmod +x "$tool"
    fi
    APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$tool" "$@"
}

collect_licenses() {  # collect_licenses <AppDir>: Debian's copyright file of each library
    local target="$1/usr/share/licenses/libraries" file package
    mkdir -p "$target"
    find "$1/usr/lib/iconfixer" -name '*.so*' -printf '%f\n' | sort -u | while read -r file; do
        { dpkg -S "*/$file" 2>/dev/null || true; } | cut -d: -f1 | grep -v '^diversion' | head -1
    done | sort -u | while read -r package; do
        [ -f "/usr/share/doc/$package/copyright" ] \
            && cp -L "/usr/share/doc/$package/copyright" "$target/$package.txt" || true
    done
}

build_appimage() {
    log "AppImage"
    local venv="$BUILD/venv" appdir="$BUILD/AppDir"
    if [ ! -x "$venv/bin/pyinstaller" ]; then
        # The system's Python is the one that has PyGObject.
        uv venv --quiet --python /usr/bin/python3 --system-site-packages "$venv"
        uv pip install --quiet --python "$venv/bin/python" \
            "pyinstaller${PYINSTALLER_VERSION:+==$PYINSTALLER_VERSION}"
    fi
    "$venv/bin/pyinstaller" --noconfirm --clean --log-level ERROR \
        --distpath "$BUILD/dist" --workpath "$BUILD/pyinstaller" "$HERE/iconfixer.spec"
    rm -rf "$appdir" && mkdir -p "$appdir/usr/lib"
    cp -a "$BUILD/dist/iconfixer" "$appdir/usr/lib/iconfixer"
    install_desktop_files "$appdir/usr/share"
    cp "$ROOT/src/iconfixer/data/$APP_ID."{desktop,svg} "$appdir/"
    # .DirIcon must be a PNG: file managers use it as the thumbnail.
    /usr/bin/python3 - "$appdir/$APP_ID.svg" "$appdir/.DirIcon" <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
GdkPixbuf.Pixbuf.new_from_file_at_size(sys.argv[1], 256, 256).savev(sys.argv[2], "png", [], [])
PY
    install -Dm644 "$ROOT/LICENSE" "$appdir/usr/share/licenses/iconfixer/LICENSE"
    install -Dm644 "$HERE/THIRD-PARTY.md" "$appdir/usr/share/licenses/iconfixer/THIRD-PARTY.md"
    collect_licenses "$appdir"
    install -m755 "$HERE/AppRun" "$appdir/AppRun"
    fix_permissions "$appdir"
    appimagetool --no-appstream "$appdir" "$DIST/IconFixer-$VERSION-$ARCH.AppImage" 2>&1 | tail -3
}

build_flatpak() {
    log "Flatpak (org.gnome.Platform $RUNTIME_VERSION)"
    local app="$BUILD/flatpak/app" repo="$BUILD/flatpak/repo"
    rm -rf "$BUILD/flatpak" && mkdir -p "$BUILD/flatpak"
    # Nothing is compiled, so the runtime itself is enough as the SDK.
    flatpak build-init "$app" "$APP_ID" org.gnome.Platform org.gnome.Platform "$RUNTIME_VERSION"
    install_app "$app/files"
    fix_permissions "$app/files"
    # org.freedesktop.Flatpak lets the app read the system's processes and files
    # (see src/iconfixer/hostside.py). It also means that the sandbox is not a barrier.
    flatpak build-finish "$app" --command=iconfixer \
        --share=ipc --socket=wayland --socket=fallback-x11 --device=dri \
        --talk-name=org.freedesktop.Flatpak \
        --talk-name=org.gnome.Shell --talk-name=org.gnome.SessionManager \
        --filesystem=xdg-data/applications:create --filesystem=xdg-data/icons:create \
        --filesystem=xdg-data/iconfixer:create --filesystem=xdg-data/mime:create \
        --filesystem=xdg-data/gnome-shell/extensions:create
    flatpak build-export "$repo" "$app" stable >/dev/null
    flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
        "$repo" "$DIST/iconfixer-$VERSION-$ARCH.flatpak" "$APP_ID" stable
}

targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=(all)
[ "${targets[0]}" = all ] && targets=(deb flatpak appimage)
mkdir -p "$DIST"
for target in "${targets[@]}"; do
    case "$target" in
        deb|appimage|flatpak) "build_$target" ;;
        *) echo "unknown target: $target" >&2; exit 2 ;;
    esac
done
