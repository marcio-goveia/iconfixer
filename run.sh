#!/bin/sh
# Uses the system Python, which is the one that has PyGObject.
here=$(dirname "$(readlink -f "$0")")
PYTHONPATH="$here/src" exec /usr/bin/python3 -m iconfixer "$@"
