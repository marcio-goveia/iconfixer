#!/bin/sh
# Installed as "cracha" by the .deb and the Flatpak.
prefix=$(dirname "$(dirname "$(readlink -f "$0")")")
PYTHONPATH="$prefix/share/cracha" PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 -m cracha "$@"
