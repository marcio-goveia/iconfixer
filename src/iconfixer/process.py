"""Works out how to start again the program that owns a window."""

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

INTERPRETER = re.compile(
    r"^(python[\d.]*|pypy[\d.]*|node|nodejs|bun|deno|java|ruby[\d.]*|perl[\d.]*|electron\d*|"
    r"gjs(-console)?|mono(-sgen)?|dotnet|love[\d.]*|bash|sh|dash|zsh|lua[\d.]*|php[\d.]*|"
    r"wish[\d.]*|tclsh[\d.]*|qml(scene)?\d*|godot.*)$"
)
SHELLS = {"bash", "sh", "dash", "zsh"}
WINE = re.compile(r"^wine(64)?(-preloader)?$")
SYSTEM_DIRS = {
    Path(p)
    for p in (
        "/", "/bin", "/sbin", "/lib", "/lib64", "/usr", "/usr/bin", "/usr/sbin", "/usr/lib",
        "/usr/lib64", "/usr/libexec", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu",
        "/usr/share", "/usr/games", "/usr/local", "/usr/local/bin", "/usr/local/lib",
        "/usr/local/share", "/opt", "/tmp", "/home", "/snap", "/snap/bin", "/var", "/etc",
    )
}  # fmt: skip


@dataclass
class Process:
    pid: int
    exe: str = ""
    argv: list[str] = field(default_factory=list)
    cwd: str = ""
    env: dict[str, str] = field(default_factory=dict)
    ppid: int = 0

    @classmethod
    def read(cls, pid: int) -> "Process":
        base = Path("/proc") / str(pid)
        process = cls(pid)
        for name in ("exe", "cwd"):
            try:
                setattr(process, name, os.readlink(base / name).removesuffix(" (deleted)"))
            except OSError:
                pass
        try:
            raw = (base / "cmdline").read_bytes().rstrip(b"\0")
            process.argv = [os.fsdecode(a) for a in raw.split(b"\0")] if raw else []
        except OSError:
            pass
        try:
            for item in (base / "environ").read_bytes().split(b"\0"):
                key, sep, value = os.fsdecode(item).partition("=")
                if sep:
                    process.env[key] = value
        except OSError:
            pass
        try:
            # The command name may contain spaces and parentheses.
            process.ppid = int((base / "stat").read_text().rpartition(")")[2].split()[1])
        except (OSError, ValueError, IndexError):
            pass
        return process


@dataclass
class Launch:
    """A command line, plus where to look for the program's own files."""

    kind: str
    argv: list[str]
    # File that identifies the program: binary, script, jar, AppImage, .exe.
    target: str = ""
    workdir: str = ""
    # Directory with the program's files, when it is private to the program.
    app_dir: str = ""
    name: str = ""
    # Command line arguments left out because they looked like opened documents.
    dropped: list[str] = field(default_factory=list)


def private_dir(path: str) -> str:
    """Directory of a file, unless it is shared with unrelated programs."""
    if not path:
        return ""
    directory = Path(path).parent
    if directory.name in ("bin", "lib", "MacOS") and directory not in SYSTEM_DIRS:
        directory = directory.parent
    shared = SYSTEM_DIRS | {Path.home(), Path.home() / ".local", Path.home() / "Downloads"}
    return "" if directory in shared or not directory.is_dir() else str(directory)


def flatpak_id(pid: int) -> str:
    try:
        text = Path(f"/proc/{pid}/root/.flatpak-info").read_text()
    except OSError:
        return ""
    match = re.search(r"^name=(.+)$", text, re.MULTILINE)
    return match[1].strip() if match else ""


def _resolve(program: str, process: Process) -> str:
    """Absolute path of argv[0], without following symlinks."""
    if not program:
        return ""
    if "/" in program:
        path = os.path.normpath(os.path.join(process.cwd or "/", program))
        return path if os.path.isfile(path) else ""
    return shutil.which(program, path=process.env.get("PATH") or os.defpath) or ""


def _absolute_args(args: list[str], cwd: str) -> list[str]:
    """Make relative paths absolute: the launcher starts somewhere else."""
    result = []
    for arg in args:
        path = os.path.join(cwd, arg)
        if arg and not arg.startswith(("-", "/")) and cwd and os.path.exists(path):
            arg = os.path.normpath(path)
        result.append(arg)
    return result


def _windows_to_unix(path: str, prefix: str) -> str:
    match = re.match(r"^([A-Za-z]):[\\/](.*)$", path)
    if not match:
        return path if path.startswith("/") else ""
    drive = Path(prefix) / "dosdevices" / f"{match[1].lower()}:"
    current = Path(os.path.realpath(drive))
    for part in re.split(r"[\\/]+", match[2]):
        if (current / part).exists():
            current /= part
            continue
        # Windows paths ignore case.
        try:
            names = {n.lower(): n for n in os.listdir(current)}
        except OSError:
            return ""
        if part.lower() not in names:
            return ""
        current /= names[part.lower()]
    return str(current)


def _wine(process: Process) -> Launch | None:
    windows_exe = next((a for a in process.argv if a.lower().endswith(".exe")), "")
    if not windows_exe:
        return None
    prefix = process.env.get("WINEPREFIX") or str(Path.home() / ".wine")
    target = _windows_to_unix(windows_exe, prefix)
    # Newer Wine keeps its loader in a private directory; use the public command.
    loader = process.env.get("WINELOADER", "")
    wine = shutil.which("wine") or "wine"
    if loader and not loader.startswith("/usr/") and os.access(loader, os.X_OK):
        wine = loader
    argv = ["env", f"WINEPREFIX={prefix}", wine, target or windows_exe]
    argv += process.argv[process.argv.index(windows_exe) + 1 :]
    return Launch(
        "wine", argv, target, os.path.dirname(target), private_dir(target),
        re.split(r"[\\/]", windows_exe)[-1][:-4],
    )  # fmt: skip


def _script_index(args: list[str], interpreter: str) -> int | None:
    """Index of the program run by an interpreter, or None."""
    if interpreter == "java" and "-jar" in args[:-1]:
        return args.index("-jar") + 1
    for index, arg in enumerate(args):
        if not arg.startswith("-") and os.path.exists(arg):
            return index
    return None


def _wrapper(process: Process) -> str:
    """Script that started the binary, when both live in the same directory."""
    own_dir = private_dir(process.exe)
    if not own_dir:
        return ""
    parent = Process.read(process.ppid)
    if os.path.basename(parent.exe) not in SHELLS or len(parent.argv) < 2:
        return ""
    script = _resolve(parent.argv[1], parent) if "/" in parent.argv[1] else ""
    if script and os.access(script, os.X_OK):
        real_dir = os.path.dirname(os.path.realpath(script))
        if os.path.commonpath([real_dir, own_dir]) == own_dir:
            return script
    return ""


def _is_document(arg: str) -> bool:
    if arg.startswith("-"):
        return False
    return urlparse(arg).scheme in ("http", "https", "file") or os.path.isfile(arg)


def detect_launch(process: Process, wm_class: str = "") -> Launch:
    env, exe = process.env, process.exe

    flatpak = flatpak_id(process.pid)
    if flatpak:
        return Launch("flatpak", ["flatpak", "run", flatpak], name=flatpak.rpartition(".")[2])

    steam_id = re.fullmatch(r"steam_app_(\d+)", wm_class)
    steam_id = steam_id[1] if steam_id else env.get("SteamAppId", "")
    if steam_id and steam_id != "0" and "steamapps" in exe + " ".join(process.argv):
        return Launch("steam", ["steam", f"steam://rungameid/{steam_id}"], name="")

    # These variables are inherited by children, so check the binary's location too.
    if env.get("SNAP_NAME") and exe.startswith("/snap/"):
        name = env["SNAP_NAME"]
        return Launch(
            "snap", [f"/snap/bin/{env.get('SNAP_INSTANCE_NAME', name)}"], exe,
            app_dir=env.get("SNAP", ""), name=name,
        )  # fmt: skip
    app_dir = env.get("APPDIR", "")
    if env.get("APPIMAGE") and app_dir and exe.startswith(app_dir.rstrip("/") + "/"):
        image = env["APPIMAGE"]
        name = re.split(r"[-_]v?\d|\.AppImage", os.path.basename(image), flags=re.I)[0]
        return Launch("appimage", [image], image, app_dir=app_dir, name=name)

    if WINE.match(os.path.basename(exe)) or (
        process.argv and process.argv[0].lower().endswith(".exe")
    ):
        launch = _wine(process)
        if launch:
            return launch

    argv = process.argv
    # Some programs overwrite their arguments with a title.
    if len(argv) == 1 and " " in argv[0] and not os.path.exists(argv[0]):
        argv = [exe or argv[0]]
    first = _resolve(argv[0], process) if argv else ""
    # argv[0] keeps stable symlinks and virtualenvs that /proc/PID/exe resolves.
    same = bool(first) and (not exe or os.path.realpath(first) == os.path.realpath(exe))
    program = first if same else exe or first or (argv[0] if argv else "")
    args = _absolute_args(argv[1:], process.cwd)
    workdir = ""

    interpreter = os.path.basename(exe or program)
    if INTERPRETER.match(interpreter):
        index = _script_index(args, interpreter)
        script = args[index] if index is not None else ""
        target = script or program
        name = Path(target).stem if script else ""
        if name in ("main", "app", "index", "__main__", "run", "."):
            name = Path(target).resolve().parent.name
        # "python -m package" only works from the directory it was started in.
        if process.cwd not in ("", "/", str(Path.home())):
            workdir = process.cwd
        directory = script if os.path.isdir(script) else private_dir(target)
        return Launch("script", [program, *args], target, workdir, directory, name)

    name = os.path.basename(program)
    if any(a.startswith(("--app=", "--app-id=")) for a in args):
        return Launch("webapp", [program, *args], program, name=name)

    dropped = [a for a in args if _is_document(a)]
    args = [a for a in args if a not in dropped]
    directory = private_dir(exe or program)
    if directory and process.cwd and process.cwd not in ("/", str(Path.home())):
        if os.path.commonpath([directory, process.cwd]) == directory:
            workdir = process.cwd
    wrapper = _wrapper(process)
    if wrapper:
        program = wrapper
    return Launch("native", [program, *args], exe or program, workdir, directory, name, dropped)
