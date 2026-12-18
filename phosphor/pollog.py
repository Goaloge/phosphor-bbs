"""Poll-Protokoll im Stil von Mystic (`fidopoll.log`): eine Zeile je Schritt eines FidoNet-Anrufs, mit Datum und Uhrzeit.

    Dec 18 18:10:03 Scanning 75:49/0
    Dec 18 18:10:03 Connecting to blackice.bbsindex.de port 24554
    Dec 18 18:10:04 Connected IPV4 to 62.143.239.68
    Dec 18 18:10:05 System BlackIce
    Dec 18 18:10:06 Session ended (0 sent, 1 rcvd, 0 skip)

Die Datei liegt in `data/logs/fidopoll.log` und wechselt wie die anderen Protokolle bei `log_max_kb` in die nächste (`log_keep` Stück).
Angaben der Gegenstelle werden von Steuerzeichen befreit und gekürzt, bevor sie in die Datei kommen.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import List, Optional

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
LINE_MAX = 200
TAIL_BYTES = 256 * 1024


def path(base: Path) -> Path:
    return Path(base) / "data" / "logs" / "fidopoll.log"


def clean(text: object, limit: int = LINE_MAX) -> str:
    """Eine Zeile aus beliebigem Text machen: Steuerzeichen werden zu `?`, zu Langes wird gekürzt."""
    s = str(text).replace("\t", " ")
    s = "".join(ch if ch.isprintable() else "?" for ch in s).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def stamp(now: Optional[float] = None) -> str:
    t = time.localtime(time.time() if now is None else now)
    return "%s %02d %02d:%02d:%02d" % (MONTHS[t.tm_mon - 1], t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)


def _limits(cfg) -> tuple:
    size = max(100, min(100_000, int(getattr(cfg, "log_max_kb", 1000)))) * 1000
    keep = max(1, min(50, int(getattr(cfg, "log_keep", 5))))
    return size, keep


def _rotate(p: Path, keep: int) -> None:
    for i in range(keep - 1, 0, -1):
        old = p.with_name("%s.%d" % (p.name, i))
        if old.exists():
            os.replace(str(old), str(p.with_name("%s.%d" % (p.name, i + 1))))
    os.replace(str(p), str(p.with_name(p.name + ".1")))
    extra = p.with_name("%s.%d" % (p.name, keep + 1))
    if extra.exists():
        extra.unlink()


def add(base: Path, text: object, cfg=None, now: Optional[float] = None) -> None:
    """Eine Zeile anhängen. Stört nie einen Anruf: Fehler beim Schreiben werden verschluckt."""
    try:
        p = path(base)
        p.parent.mkdir(parents=True, exist_ok=True)
        size, keep = _limits(cfg)
        if p.exists() and p.stat().st_size >= size:
            _rotate(p, keep)
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (stamp(now), clean(text)))
    except (OSError, ValueError, TypeError):
        pass


def tail(base: Path, address: str = "", limit: int = 80) -> List[str]:
    """Die letzten Zeilen. Mit `address`: der letzte Anruf bei dieser Gegenstelle (ab „---“ und „Scanning …“), sonst nichts."""
    p = path(base)
    try:
        with open(p, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            f.seek(max(0, end - TAIL_BYTES))
            raw = f.read()
    except OSError:
        return []
    lines = raw.decode("utf-8", "replace").splitlines()
    if end > TAIL_BYTES and lines:
        lines = lines[1:]                                         # angeschnittene erste Zeile weglassen
    if address:
        mark = " Scanning " + address
        hit = [i for i, l in enumerate(lines) if l.endswith(mark)]
        if not hit:
            return []
        start = hit[-1]
        if start > 0 and lines[start - 1].endswith(" ---"):
            start -= 1
        lines = lines[start:]
    return lines[-limit:]
