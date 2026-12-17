"""Nodediffs (FTS-5000): die wöchentliche Nodelist als Änderungsdatei auf die vorige Liste anwenden.

Eine Nodediff beginnt mit einer Kopfzeile (`;A Differential Nodelist for ... -- Day number NNN : CRC`), danach
folgen Befehle auf jeweils einer Zeile:  `Cn` = n Zeilen der alten Liste übernehmen, `Dn` = n Zeilen der alten
Liste überspringen, `An` = die nächsten n Zeilen der Diff einfügen. Das Ergebnis ist die neue Nodelist samt eigener
Kopfzeile. Sicherheit: Ein Ergebnis wird nur übernommen, wenn die CRC der *neuen* Liste in ihrer Kopfzeile stimmt;
damit fallen falsche Basisliste, Übertragungsfehler und Manipulation auf.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import List, Optional, Tuple

from .nodelist import MAX_FILE, MAX_LINES, Nodelist, NodelistError, crc16, find_latest, read_raw

CMD_RE = re.compile(r"^([ACD])(\d{1,7})$", re.I)
KEEP = 4                                                   # so viele Listen bleiben im Ordner


def _lines(data: bytes) -> Tuple[List[bytes], bool]:
    eof = data.rstrip(b"\r\n ").endswith(b"\x1a")
    data = data.replace(b"\x1a", b"")
    lines = [ln.rstrip(b"\r") for ln in data.split(b"\n")]
    if lines and lines[-1] == b"":
        lines.pop()
    return lines, eof


def apply(old: bytes, diff: bytes) -> bytes:
    """Wendet `diff` auf `old` an und liefert die neue Liste. Wirft NodelistError bei jedem Formatfehler."""
    old_lines, eof = _lines(old)
    cmds, _ = _lines(diff)
    if not cmds or not cmds[0].startswith(b";"):
        raise NodelistError("not a nodediff (header line missing)")
    out: List[bytes] = []
    pos, i = 0, 1
    while i < len(cmds):
        raw = cmds[i].decode("latin-1").strip()
        i += 1
        if not raw:
            continue
        m = CMD_RE.match(raw)
        if not m:
            raise NodelistError("bad command %r in line %d" % (raw[:20], i))
        op, n = m.group(1).upper(), int(m.group(2))
        if op == "A":
            if i + n > len(cmds):
                raise NodelistError("diff ends inside an A%d block" % n)
            out.extend(cmds[i:i + n])
            i += n
        elif pos + n > len(old_lines):
            raise NodelistError("diff does not fit the current nodelist (%s%d beyond its end)" % (op, n))
        elif op == "C":
            out.extend(old_lines[pos:pos + n])
            pos += n
        else:
            pos += n
        if len(out) > MAX_LINES:
            raise NodelistError("result too large")
    if pos != len(old_lines):
        raise NodelistError("diff does not cover the whole nodelist (wrong base list?)")
    if not out:
        raise NodelistError("diff produces an empty list")
    result = b"\r\n".join(out) + b"\r\n" + (b"\x1a" if eof else b"")
    if len(result) > MAX_FILE:
        raise NodelistError("result too large")
    return result


def diff_crc_ok(diff: bytes) -> Optional[bool]:
    """Stimmt die CRC in der Kopfzeile der Diff mit deren Inhalt? (Nur Auskunft: übernommen wird nach der CRC der neuen Liste.)"""
    first, _, body = diff.partition(b"\n")
    m = re.search(rb":\s*(\d{1,5})\s*$", first.rstrip(b"\r"))
    if not m:
        return None
    want = int(m.group(1))
    return any(crc16(b) == want for b in (body, body.rstrip(b"\x1a"), body.replace(b"\r\n", b"\n"),
                                           body.replace(b"\r\n", b"\n").rstrip(b"\x1a")))


def apply_file(directory: Path, pattern: str, diff_path: Path) -> Tuple[Path, Nodelist, bool]:
    """Nodediff auf die neueste Liste in `directory` anwenden und als neue Datei dort ablegen.

    Gibt (Pfad, geladene Liste, schon_vorhanden) zurück. Wirft NodelistError, wenn etwas nicht stimmt;
    im Ordner ändert sich dann nichts.
    """
    directory = Path(directory)
    current = find_latest(directory, pattern)
    if current is None:
        raise NodelistError("no nodelist to apply the diff to")
    old = read_raw(current)
    result = apply(old, read_raw(diff_path))
    new = Nodelist.parse(result)
    if new.crc_ok is not True:
        raise NodelistError("result does not match its CRC (wrong base list or damaged diff)")
    stem = current.name.split(".")[0]
    target = directory / ("%s.%03d" % (stem, new.day % 1000))
    if target.exists() and target.read_bytes() == result:
        return target, new, True
    if target.exists():
        target = directory / ("%s.%03d.%d" % (stem, new.day % 1000, int(time.time())))
    tmp = directory / (target.name + ".part")
    tmp.write_bytes(result)
    os.replace(tmp, target)
    nl = Nodelist.load(target)
    old_files = sorted((p for p in directory.iterdir() if p.is_file() and not p.name.endswith(".part")),
                       key=lambda p: p.stat().st_mtime)
    for p in old_files[:-KEEP]:
        p.unlink(missing_ok=True)
    return target, nl, False
