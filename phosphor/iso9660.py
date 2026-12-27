"""Kleiner Leser für ISO-9660-Abbilder (mit Joliet und Rock-Ridge-Namen), nur lesend, ohne Zusatzpakete.

Roh-Abbilder mit 2352 Bytes je Sektor (.bin) und reine HFS- oder UDF-Medien werden nicht gelesen.
"""
from __future__ import annotations

import calendar
import io
from pathlib import Path
from typing import List, NamedTuple, Tuple

SECTOR = 2048
MAX_ENTRIES = 100_000
MAX_DIR = 8 * 1024 * 1024
MAX_DEPTH = 24


class IsoError(ValueError):
    pass


class Entry(NamedTuple):
    path: str                                   # „dir/sub/name.ext“
    size: int
    extents: Tuple[Tuple[int, int], ...]        # (Sektor, Bytes); mehrere nur bei sehr großen Dateien
    date: int


def _le32(data: bytes, at: int) -> int:
    return int.from_bytes(data[at:at + 4], "little")


def _date(raw: bytes) -> int:
    try:
        return calendar.timegm((1900 + raw[0], raw[1], raw[2], raw[3], raw[4], raw[5], 0, 0, 0)) if raw[1] else 0
    except (ValueError, OverflowError):
        return 0


def _rock_name(system_use: bytes) -> str:
    """Rock Ridge: der lange Name steht in „NM“-Einträgen hinter dem ISO-Namen."""
    name, at = b"", 0
    while at + 4 <= len(system_use):
        size = system_use[at + 2]
        if size < 4:
            break
        if system_use[at:at + 2] == b"NM" and size > 5:
            name += system_use[at + 5:at + size]
        at += size
    return name.decode("utf-8", "replace") if name else ""


def _volume(fh) -> Tuple[bytes, bool]:
    primary = joliet = None
    for n in range(16, 64):
        fh.seek(n * SECTOR)
        block = fh.read(SECTOR)
        if len(block) < SECTOR or block[1:6] != b"CD001" or block[0] == 255:
            break
        if block[0] == 1 and primary is None:
            primary = block
        elif block[0] == 2 and block[88:91] in (b"%/@", b"%/C", b"%/E"):
            joliet = block
    if primary is None:
        raise IsoError("Das ist kein ISO-9660-Abbild.")
    return (joliet, True) if joliet is not None else (primary, False)


def entries(path: Path) -> List[Entry]:
    """Alle Dateien des Abbilds."""
    out: List[Entry] = []
    with open(str(path), "rb") as fh:
        block, is_joliet = _volume(fh)
        root = block[156:190]
        todo = [("", _le32(root, 2), _le32(root, 10), 0)]
        seen = set()
        while todo:
            prefix, extent, size, depth = todo.pop()
            if extent in seen or size > MAX_DIR or depth > MAX_DEPTH:
                continue
            seen.add(extent)
            fh.seek(extent * SECTOR)
            data = fh.read(size)
            at, parts = 0, []
            while at < len(data):
                length = data[at]
                if not length:                                   # Rest des Sektors ist leer
                    at = (at // SECTOR + 1) * SECTOR
                    continue
                rec = data[at:at + length]
                at += length
                if len(rec) < 34:
                    break
                nlen = rec[32]
                raw = rec[33:33 + nlen]
                if raw in (b"\x00", b"\x01"):
                    continue
                if is_joliet:
                    name = raw.decode("utf-16-be", "replace")
                else:
                    name = _rock_name(rec[33 + nlen + (1 - nlen % 2):]) or raw.decode("latin-1")
                name = name.split(";")[0]
                if not rec[25] & 2:
                    name = name.rstrip(".")
                name = "".join(c for c in name.replace("/", "_").replace("\\", "_") if ord(c) >= 32).strip()
                if not name or name in (".", ".."):
                    continue
                start, bytes_ = _le32(rec, 2) + rec[1], _le32(rec, 10)
                if rec[25] & 2:
                    todo.append((prefix + name + "/", start, bytes_, depth + 1))
                    continue
                parts.append((start, bytes_))
                if rec[25] & 0x80:                               # weitere Teile folgen
                    continue
                out.append(Entry(prefix + name, sum(p[1] for p in parts), tuple(parts), _date(rec[18:25])))
                parts = []
                if len(out) > MAX_ENTRIES:
                    raise IsoError("Zu viele Dateien auf der CD.")
    return sorted(out, key=lambda e: e.path.lower())


class Window(io.RawIOBase):
    """Eine Datei des Abbilds wie eine normale Datei lesen (auch mit Sprüngen, für ZIP)."""

    def __init__(self, image: Path, entry: Entry):
        super().__init__()
        self._fh = open(str(image), "rb")
        self._parts, self._size, self._pos = entry.extents, entry.size, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def seek(self, offset: int, whence: int = 0) -> int:
        self._pos = max(0, offset + (0 if whence == 0 else self._pos if whence == 1 else self._size))
        return self._pos

    def tell(self) -> int:
        return self._pos

    def readinto(self, buf) -> int:
        start = 0
        for sector, size in self._parts:
            if self._pos < start + size:
                self._fh.seek(sector * SECTOR + self._pos - start)
                data = self._fh.read(min(len(buf), start + size - self._pos))
                buf[:len(data)] = data
                self._pos += len(data)
                return len(data)
            start += size
        return 0

    def close(self) -> None:
        self._fh.close()
        super().close()
