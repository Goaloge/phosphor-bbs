"""Lightbar für Auswahlzeilen und kurze Listen: ein Balken über den `[X]`-Punkten einer Eingabeaufforderung.

Die Tasten wirken wie bisher. Zusätzlich bewegen Pfeil links/rechts (bei Listen auch oben/unten) den Balken, und Enter
wählt den markierten Punkt. Gezeichnet wird relativ zur Schreibmarke, deshalb darf der Bildschirm dabei rollen.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Optional

from . import barcolor

_PIPE = re.compile(r"\|\d\d")
_MARK = r"(?:\|\d\d)*"
_OPTION = re.compile(r"\[" + _MARK + r"(Enter|ESC|[^\[\]\s|])" + _MARK + r"\]")
_END = re.compile(r"\[|\n|\s\s| \(|" + _MARK + r"\s*>")          # hier endet die Beschriftung eines Punkts


class Option(NamedTuple):
    start: int
    end: int
    key: str


def options(block: str) -> List[Option]:
    found = []
    for m in _OPTION.finditer(block):
        stop = _END.search(block, m.end())
        end = stop.start() if stop else len(block)
        end = m.start() + len(block[m.start():end].rstrip())
        key = m.group(1)
        found.append(Option(m.start(), end, key.upper() if len(key) > 1 else key))
    return found


def highlight(block: str, option: Option, color: str = "|17|15") -> str:
    colors = _PIPE.findall(block[:option.start])
    before = next((c for c in reversed(colors) if int(c[1:]) < 16), "|07")
    text = _PIPE.sub("", block[option.start:option.end])
    return block[:option.start] + color + text + "|16" + before + block[option.end:]


def rows(block: str, width: int) -> int:
    """So viele Bildschirmzeilen belegt der Block (mit Umbruch langer Zeilen)."""
    return sum(max(1, (len(_PIPE.sub("", line)) + width - 1) // width) for line in block.split("\n"))


def enabled(s) -> bool:
    return bool(getattr(s.term, "ansi", False) and (getattr(s, "user", None) or {}).get("menu_mode", "") == "")


async def ask(s, block: str, *, default: Optional[str] = None, vertical: bool = False) -> str:
    """Gibt `block` aus und liest eine Taste. Ohne Angabe liegt der Balken auf [Enter], sonst auf [Q]; fehlen beide,
    erscheint er erst mit der ersten Pfeiltaste. Enter auf dem Balken liefert die Taste des Punkts."""
    found = options(block)
    width = max(20, s.term.width)
    cut = block.rfind("\n", 0, found[0].start) + 1 if found else 0
    head, body = block[:cut], block[cut:]
    if not found or not enabled(s) or rows(body, width) >= s.term.height:
        await s.term.send(block, s.ctx())
        return await s.term.read_key()
    found = options(body)
    keys = [o.key.upper() for o in found]
    wanted = [default] if default is not None else ["ENTER", "Q"]
    sel = next((keys.index(k.upper()) for k in wanted if k.upper() in keys), -1)
    back = ("UP", "LEFT") if vertical else ("LEFT",)
    forth = ("DOWN", "RIGHT") if vertical else ("RIGHT",)
    up = rows(body, width) - 1
    color = barcolor.bar(s)
    await s.term.send(head + (highlight(body, found[sel], color) if sel >= 0 else body), s.ctx())
    while True:
        key = await s.term.read_key()
        if key in back or key in forth:
            if sel < 0:
                sel = 0 if key in forth else len(found) - 1
            else:
                sel = (sel + (1 if key in forth else -1)) % len(found)
            await s.term.send("\r" + ("\x1b[%dA" % up if up else "") + "\x1b[J" + highlight(body, found[sel], color), s.ctx())
            continue
        if key == "ENTER" and sel >= 0:
            return found[sel].key
        return key


async def prompt(s, name: str, *, default: Optional[str] = None, **kw) -> str:
    """Eingabeaufforderung `name` aus den Sprachtexten mit einer Taste beantworten; mit Lightbar, wo es geht."""
    if not enabled(s):
        await s.say(name, nl=False, **kw)
        return await s.term.read_key()
    return await ask(s, s.t(name, **kw), default=default)
