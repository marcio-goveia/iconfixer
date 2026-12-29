#!/bin/sh
# Installed as "iconfixer" by the .deb and the Flatpak.
prefix=$(dirname "$(dirname "$(readlink -f "$0")")")
PYTHONPATH="$prefix/share/iconfixer" PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 -m iconfixer "$@"
