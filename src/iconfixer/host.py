"""Reaches the user's system, from inside a Flatpak or directly."""

import os
import re
import subprocess
from pathlib import Path

from iconfixer import hostside

FLATPAK_INFO = Path("/.flatpak-info")
IN_FLATPAK = FLATPAK_INFO.exists()

_resolved: dict[str, list] = {}


def _app_path() -> str:
    """Where this Flatpak's files are, as seen from outside the sandbox."""
    match = re.search(r"^app-path=(.+)$", FLATPAK_INFO.read_text(), re.MULTILINE)
    return match[1] if match else ""


def call(function: str, *args):
    """Call a function of hostside.py where the user's files are visible."""
    if not IN_FLATPAK:
        return hostside.CALLABLE[function](*args)
    result = subprocess.run(
        ["flatpak-spawn", "--host", "env", f"PYTHONPATH={_app_path()}/share/iconfixer",
         "PYTHONDONTWRITEBYTECODE=1", "python3", "-m", "iconfixer.hostside"],
        input=hostside.encode({"function": function, "args": args}),
        capture_output=True, text=True, timeout=60, check=False,
    )  # fmt: skip
    if result.returncode:
        raise OSError(result.stderr.strip().rpartition("\n")[2] or "flatpak-spawn failed")
    return hostside.decode(result.stdout)


def data_home() -> Path:
    """The user's data directory, not the private one Flatpak sets."""
    if IN_FLATPAK:
        return Path(os.environ.get("HOST_XDG_DATA_HOME") or Path.home() / ".local/share")
    return Path(hostside.data_home())


def prepare(programs):
    """Resolve many programs at once: each call leaves the sandbox."""
    missing = [p for p in dict.fromkeys(programs) if p not in _resolved]
    if missing:
        _resolved.update(call("resolve", missing))


def forget():
    _resolved.clear()


def real_path(program: str) -> str:
    prepare([program])
    return _resolved[program][0]


def is_file(program: str) -> bool:
    prepare([program])
    return _resolved[program][1]
