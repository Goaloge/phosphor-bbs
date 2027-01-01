"""Kasten „Netz-Adressen“ im Nachrichtenmenü: je eingeschaltetem Netz eine Zeile „Netz  Name@Adresse“.

Aussehen: das Bild `netbox` des Themes (im ANSI-Editor änderbar). Die Zeile mit `|XN` (Netz) und `|XA` (Name@Adresse) wird für
die Netze wiederholt; mehrere `|XN` in der Zeile ergeben Spalten. Ein Feld ist so breit wie der Platzhalter samt den
Leerzeichen dahinter. Ohne Bild oder bei zu schmalem Terminal zeichnet die BBS den Kasten selbst.
Abschalten: Einstellung `netbox_show` (Sysop) oder im Profil (Anrufer).

Die Netze kommen aus der Konfiguration. Ein Menü mit ANSI-Bild zeigt den Kasten unten im Bild, die Liste darunter.
`"netbox": false` in menus.json schaltet ihn ab.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from . import ansiart
from .db import real_name_of
from .terminal import esc


_FIELD = re.compile(r"\|X([NA]) *")


def wanted(menu: Dict[str, Any]) -> bool:
    return bool(menu.get("netbox", menu.get("title") == "menu.messages.title"))


def shown(s) -> bool:
    """Will der Sysop den Kasten, und will ihn der Anrufer?"""
    return s.server.config.netbox_show and bool(s.user) and s.user.get("netbox", "") != "off"


def from_picture(art: str, found: List[Tuple[str, str]], width: int) -> Optional[List[str]]:
    """Das Bild des Themes mit den Netzen füllen. None = passt nicht (keine Zeile mit |XN, zu breit)."""
    rows = ansiart.parse(art.replace("|CL", ""), 80)["rows"]
    template = next((i for i, r in enumerate(rows) if "|XN" in r["c"]), None)
    if template is None:
        return None
    while rows and not rows[-1]["c"].strip():
        rows.pop()
    if max(len(r["c"].rstrip()) for r in rows) > width:
        return None
    base = rows[template]
    names = [m for m in _FIELD.finditer(base["c"]) if m.group(1) == "N"]
    columns = len(names)
    fields = list(_FIELD.finditer(base["c"]))
    rooms = [m.end() - m.start() - 1 for m in fields if m.group(1) == "A"]
    if not rooms or len(rooms) != columns:
        return None
    short = [e for e in found if len(e[1]) <= min(rooms)]
    long = [e for e in found if len(e[1]) > min(rooms)]     # Namen werden nie gekürzt: eigene Zeile über die ganze Breite
    count = (len(short) + columns - 1) // columns
    wide = fields[-1].end() - fields[1].start() - 1
    filled = []
    for r in range(count + len(long)):
        chars, fg, bg = list(base["c"]), list(base["f"]), list(base["b"])
        own = long[r - count] if r >= count else None
        column = -1
        for m in fields:
            column += 1 if m.group(1) == "N" else 0
            i = column * count + r
            start, end = m.start(), m.end()
            entry = short[i] if own is None and i < len(short) else None
            if own is not None and column == 0:
                entry = own
                if m.group(1) == "A":
                    end = fields[-1].end()
            value = entry[0 if m.group(1) == "N" else 1] if entry else ""
            if own is not None and column > 0:
                continue                                      # die breite Zeile ist schon gefüllt
            value = value[:(wide if end - start > wide else end - start - 1)]
            for at, ch in enumerate(value.ljust(end - start), start):
                chars[at], fg[at], bg[at] = ch, base["f"][m.start()], base["b"][m.start()]
        filled.append({"c": "".join(chars), "f": "".join(fg), "b": "".join(bg)})
    rest = [r for r in rows[template + 1:] if "|XN" not in r["c"]]
    # jede Zeile für sich umwandeln, damit jede ihre Farben selbst setzt (am Zeilenende wird zurückgesetzt)
    out = [ansiart.to_pipe([row], 80).split("\n")[0] for row in rows[:template] + filled + rest]
    while out and not out[-1]:
        out.pop()
    return [line + "|16|07" for line in out]


def entries(s) -> List[Tuple[str, str]]:
    mgr = getattr(s.server, "ftn", None)
    if mgr is None or not s.user:
        return []
    out = []
    for m in mgr.all():
        cfg = m.cfg
        if not cfg.enabled or cfg.address is None:
            continue
        who = (real_name_of(s.user) if cfg.real_names else "") or s.user["handle"]
        out.append((cfg.title or cfg.name or cfg.domain or "FTN", "%s@%s" % (who, cfg.address)))
    return out


def lines(s, width: int) -> List[str]:
    """Fertige Zeilen mit Pipe-Farben, genau `width` Zeichen breit; leer, wenn es kein Netz gibt."""
    found = entries(s) if shown(s) else []
    if found:
        art = s.theme.screen("netbox", s.lang, s.term.columns)
        drawn = from_picture(art, found, width) if isinstance(art, str) else None
        if drawn:
            return drawn
    width = min(width, 76)
    if not found or width < 38:
        return []
    columns = 2 if len(found) > 3 and width >= 72 else 1
    inner = width - 4
    cell = (inner - (columns - 1) * 2) // columns
    name_w = min(13, max(len(n) for n, _ in found))
    title = s.t("netbox.title")[:inner - 2]
    out = ["|09┌─ |15%s|09 %s┐|07" % (esc(title), "─" * (width - len(title) - 5))]
    room = cell - name_w - 1
    short = [e for e in found if len(e[1]) <= room]
    long = [e for e in found if len(e[1]) > room]          # Namen werden nie gekürzt: eigene Zeile über die ganze Breite
    rows = (len(short) + columns - 1) // columns
    for r in range(rows):
        text = []
        for c in range(columns):
            i = c * rows + r
            name, addr = short[i] if i < len(short) else ("", "")
            text.append("|10%s |15%s" % (esc(name[:name_w].ljust(name_w)), esc(addr.ljust(room))))
        used = columns * cell + (columns - 1) * 2
        out.append("|09│ %s%s |09│|07" % ("  ".join(text), " " * (inner - used)))
    for name, addr in long:
        wide = inner - name_w - 1
        addr = addr if len(addr) <= wide else addr[-wide:]
        out.append("|09│ |10%s |15%s |09│|07" % (esc(name[:name_w].ljust(name_w)), esc(addr.ljust(wide))))
    out.append("|09└%s┘|07" % ("─" * (width - 2)))
    return out
