#!/bin/sh
# Installs IconFixer for the current user. Use --uninstall to remove it.
set -eu

app_id=io.github.marcio_goveia.IconFixer
here=$(dirname "$(readlink -f "$0")")
data=${XDG_DATA_HOME:-$HOME/.local/share}
launcher=$data/applications/$app_id.desktop
icons=$data/icons/hicolor
icon=$icons/scalable/apps/$app_id.svg
# Simplified drawing for sizes where the details would blur.
small_sizes="16x16 22x22 24x24"

extension() {
    PYTHONPATH="$here/src" PYTHONDONTWRITEBYTECODE=1 \
        /usr/bin/python3 -c "from iconfixer import extension; extension.$1()"
}

if [ "${1:-}" = --uninstall ]; then
    extension uninstall
    rm -f "$launcher" "$icon"
    for size in $small_sizes; do rm -f "$icons/$size/apps/$app_id.svg"; done
    echo "IconFixer removed. The entries and icons it created were kept."
    exit 0
fi

mkdir -p "$data/applications" "$(dirname "$icon")"
cp "$here/src/iconfixer/data/$app_id.svg" "$icon"
for size in $small_sizes; do
    mkdir -p "$icons/$size/apps"
    cp "$here/src/iconfixer/data/$app_id-small.svg" "$icons/$size/apps/$app_id.svg"
done
# Changing the directory's date makes GNOME reload the icons.
touch "$icons"
# The path may contain characters that are special to sed or to the entry.
command=$(printf '%s' "$here/run.sh" | sed 's/[&|\\]/\\&/g')
sed "s|^Exec=iconfixer|Exec=\"$command\"|" "$here/src/iconfixer/data/$app_id.desktop" > "$launcher"
update-desktop-database "$data/applications" 2>/dev/null || true
extension install
echo "IconFixer installed. Log out and in once to load the window picker."
