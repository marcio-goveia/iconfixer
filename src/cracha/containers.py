"""Extracts icons from Windows executables, .ico files and Electron archives."""

import json
import struct
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
RT_ICON, RT_GROUP_ICON = 3, 14
MAX_ICON_BYTES = 8 * 1024 * 1024


def _single_ico(entry: bytes, image: bytes) -> bytes:
    """Wrap one image as a file: PNG as it is, bitmaps as a one-image .ico."""
    if image.startswith(PNG_MAGIC):
        return image
    return struct.pack("<HHH", 0, 1, 1) + entry[:8] + struct.pack("<II", len(image), 22) + image


def _rank(entry: bytes) -> tuple[int, int]:
    # A width of zero means 256 pixels; then prefer more colours.
    return entry[0] or 256, struct.unpack_from("<H", entry, 6)[0]


def largest_from_ico(data: bytes) -> bytes | None:
    """Largest image of an .ico file."""
    try:
        reserved, kind, count = struct.unpack_from("<HHH", data)
        if reserved != 0 or kind != 1 or not count:
            return None
        entries = [data[6 + 16 * i : 22 + 16 * i] for i in range(count)]
        best = max(entries, key=_rank)
        size, offset = struct.unpack_from("<II", best, 8)
        return _single_ico(best, data[offset : offset + size])
    except (struct.error, IndexError, ValueError):
        return None


def icon_from_exe(path: str) -> bytes | None:
    """Largest image of the first icon group in a Windows executable."""
    try:
        with open(path, "rb") as file:
            return _icon_from_pe(file)
    except (OSError, struct.error, IndexError, ValueError, KeyError):
        return None


def _icon_from_pe(file) -> bytes | None:
    def read(offset, size):
        file.seek(offset)
        return file.read(size)

    if read(0, 2) != b"MZ":
        return None
    pe = struct.unpack("<I", read(0x3C, 4))[0]
    if read(pe, 4) != b"PE\0\0":
        return None
    section_count = struct.unpack("<H", read(pe + 6, 2))[0]
    optional_size = struct.unpack("<H", read(pe + 20, 2))[0]
    optional = read(pe + 24, optional_size)
    directories = 112 if struct.unpack_from("<H", optional)[0] == 0x20B else 96
    resources_rva = struct.unpack_from("<I", optional, directories + 2 * 8)[0]
    if not resources_rva:
        return None

    sections = []
    table = read(pe + 24 + optional_size, 40 * section_count)
    for i in range(section_count):
        virtual_size, rva, raw_size, raw = struct.unpack_from("<IIII", table, 40 * i + 8)
        sections.append((rva, max(virtual_size, raw_size), raw))

    def offset_of(rva):
        for start, size, raw in sections:
            if start <= rva < start + size:
                return raw + rva - start
        raise ValueError("address outside of all sections")

    root = offset_of(resources_rva)

    def children(relative):
        named, by_id = struct.unpack("<HH", read(root + relative + 12, 4))
        data = read(root + relative + 16, 8 * (named + by_id))
        return [struct.unpack_from("<II", data, 8 * i) for i in range(named + by_id)]

    def content(value):
        # Skip the remaining levels (name, language), taking the first of each.
        for _ in range(4):
            if not value & 0x80000000:
                rva, size = struct.unpack("<II", read(root + value, 8))
                return read(offset_of(rva), min(size, MAX_ICON_BYTES))
            value = children(value & 0x7FFFFFFF)[0][1]
        raise ValueError("resource tree is too deep")

    types = dict(children(0))
    groups = children(types[RT_GROUP_ICON] & 0x7FFFFFFF)
    icons = dict(children(types[RT_ICON] & 0x7FFFFFFF))
    group = content(groups[0][1])
    count = struct.unpack_from("<H", group, 4)[0]
    entries = [group[6 + 14 * i : 20 + 14 * i] for i in range(count)]
    best = max(entries, key=_rank)
    return _single_ico(best, content(icons[struct.unpack_from("<H", best, 12)[0]]))


class Asar:
    """Read-only access to an Electron app.asar archive."""

    def __init__(self, path: Path):
        self.path = path
        self.files: dict[str, dict] = {}
        with open(path, "rb") as file:
            _, header_size, _, json_size = struct.unpack("<IIII", file.read(16))
            if json_size > 64 * 1024 * 1024:
                raise ValueError("unreasonable header size")
            header = json.loads(file.read(json_size))
        self._base = 8 + header_size
        self._collect(header, "")

    def _collect(self, node, prefix):
        for name, child in node.get("files", {}).items():
            if "files" in child:
                if name != "node_modules":
                    self._collect(child, f"{prefix}{name}/")
            elif "size" in child:
                self.files[prefix + name] = child

    def read(self, name: str) -> bytes:
        info = self.files[name]
        size = min(info["size"], MAX_ICON_BYTES)
        if info.get("unpacked"):
            with open(Path(f"{self.path}.unpacked") / name, "rb") as file:
                return file.read(size)
        with open(self.path, "rb") as file:
            file.seek(self._base + int(info["offset"]))
            return file.read(size)

    @property
    def product_name(self) -> str:
        try:
            package = json.loads(self.read("package.json"))
            return str(package.get("productName") or package.get("name") or "")
        except (KeyError, OSError, ValueError):
            return ""


def open_asar(app_dir: str) -> Asar | None:
    if not app_dir:
        return None
    root = Path(app_dir)
    for pattern in ("resources/app.asar", "*/resources/app.asar", "app.asar",
                    "usr/lib/*/resources/app.asar"):  # fmt: skip
        for path in root.glob(pattern):
            try:
                return Asar(path)
            except (OSError, ValueError, struct.error):
                continue
    return None
