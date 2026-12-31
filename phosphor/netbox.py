"""Kasten „Netz-Adressen“ im Nachrichtenmenü: je eingeschaltetem Netz eine Zeile „Netz  Name@Adresse“.

Die Netze kommen aus der Konfiguration. Ein Menü mit ANSI-Bild zeigt den Kasten unten im Bild, die Liste darunter.
`"netbox": false` in menus.json schaltet ihn ab.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .db import real_name_of
from .terminal import esc


def wanted(menu: Dict[str, Any]) -> bool:
    return bool(menu.get("netbox", menu.get("title") == "menu.messages.title"))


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


def shorten(text: str, room: int) -> str:
    """„Name@Adresse“ kürzen: erst den Vornamen zum Buchstaben, dann den Namen abschneiden. Die Adresse bleibt ganz."""
    who, _, address = text.rpartition("@")
    if len(text) <= room or not who:
        return text[:room]
    parts = who.split()
    if len(parts) > 1:
        who = "%s. %s" % (parts[0][0], parts[-1])
    return "%s@%s" % (who[:max(1, room - len(address) - 1)], address)


def lines(s, width: int) -> List[str]:
    """Fertige Zeilen mit Pipe-Farben, genau `width` Zeichen breit; leer, wenn es kein Netz gibt."""
    found = entries(s)
    width = min(width, 76)
    if not found or width < 38:
        return []
    columns = 2 if len(found) > 3 and width >= 72 else 1
    inner = width - 4
    cell = (inner - (columns - 1) * 2) // columns
    name_w = min(13, max(len(n) for n, _ in found))
    title = s.t("netbox.title")[:inner - 2]
    out = ["|09┌─ |15%s|09 %s┐|07" % (esc(title), "─" * (width - len(title) - 5))]
    rows = (len(found) + columns - 1) // columns
    for r in range(rows):
        text = []
        for c in range(columns):
            i = c * rows + r
            name, addr = found[i] if i < len(found) else ("", "")
            name = name[:name_w].ljust(name_w)
            addr = shorten(addr, cell - name_w - 1)
            text.append("|10%s |15%s" % (esc(name), esc(addr.ljust(cell - name_w - 1))))
        line = "  ".join(text)
        used = columns * cell + (columns - 1) * 2
        out.append("|09│ %s%s |09│|07" % (line, " " * (inner - used)))
    out.append("|09└%s┘|07" % ("─" * (width - 2)))
    return out
