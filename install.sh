#!/bin/sh
# Installs Crachá for the current user. Use --uninstall to remove it.
set -eu

app_id=io.github.marcio_goveia.Cracha
here=$(dirname "$(readlink -f "$0")")
data=${XDG_DATA_HOME:-$HOME/.local/share}
launcher=$data/applications/$app_id.desktop
icons=$data/icons/hicolor
icon=$icons/scalable/apps/$app_id.svg
# Simplified drawing for sizes where the details would blur.
small_sizes="16x16 22x22 24x24"

extension() {
    PYTHONPATH="$here/src" PYTHONDONTWRITEBYTECODE=1 \
        /usr/bin/python3 -c "from cracha import extension; extension.$1()"
}

if [ "${1:-}" = --uninstall ]; then
    extension uninstall
    rm -f "$launcher" "$icon"
    for size in $small_sizes; do rm -f "$icons/$size/apps/$app_id.svg"; done
    echo "Crachá removed. The entries and icons it created were kept."
    exit 0
fi

mkdir -p "$data/applications" "$(dirname "$icon")"
cp "$here/src/cracha/data/$app_id.svg" "$icon"
for size in $small_sizes; do
    mkdir -p "$icons/$size/apps"
    cp "$here/src/cracha/data/$app_id-small.svg" "$icons/$size/apps/$app_id.svg"
done
# Changing the directory's date makes GNOME reload the icons.
touch "$icons"
cat > "$launcher" <<EOF
[Desktop Entry]
Type=Application
Name=Crachá
Comment=Fix windows that show up without an icon
Comment[pt_BR]=Corrija janelas que aparecem sem ícone
Exec="$here/run.sh"
Icon=$app_id
Terminal=false
Categories=Utility;GTK;
Keywords=icon;desktop;window;launcher;ícone;atalho;janela;
StartupWMClass=$app_id
Actions=Pick;

[Desktop Action Pick]
Name=Pick a Window
Name[pt_BR]=Escolher janela
Exec="$here/run.sh" --pick
EOF
update-desktop-database "$data/applications" 2>/dev/null || true
extension install
echo "Crachá installed. Log out and in once to load the window picker."
