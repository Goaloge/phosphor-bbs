"""ANSI-Bilder in Nachrichten (Echomail-Bretter mit Grafik).

Behalten werden nur Farb- und Cursorfolgen. Angezeigt wird nie die Folge selbst, sondern das daraus berechnete Zeichenraster:
fremde Befehle erreichen so kein Terminal. Bis 1.0.11 ging beim Import das Escape-Zeichen verloren; `restore` setzt es in
solchen Altnachrichten wieder ein.
"""
from __future__ import annotations

import re
from typing import List

from . import ansiart
from .terminal import esc

_SAFE = re.compile(r"(\x1b\[[0-9;]*[ABCDHfJKmsu])")
_DAMAGED = re.compile(r"(?<!\x1b)\[(?=(?:\d{1,3}(?:;\d{1,3})*)?[ABCDHfJKm])")
_EVIDENCE = re.compile(r"\[\d{1,3}(?:;\d{1,3})*[CDHm]")    # mit Zahl: kommt in normalem Text praktisch nicht vor
MIN_EVIDENCE = 5
WIDTH = 80


def keep(line: str) -> str:
    """Eine Zeile aus dem Netz: Steuerzeichen raus, nur die ungefährlichen ANSI-Folgen (und Tabulator) bleiben."""
    parts = _SAFE.split(line)
    parts[::2] = ["".join(c for c in p if c.isprintable() or c == "\t") for p in parts[::2]]
    return "".join(parts)


def restore(body: str) -> str:
    if "\x1b" in body or len(_EVIDENCE.findall(body)) < MIN_EVIDENCE:
        return body
    return _DAMAGED.sub("\x1b[", body)


def is_art(body: str) -> bool:
    return bool(_SAFE.search(restore(body)))


def _rows(body: str) -> List[dict]:
    """Text vor dem Bild bleibt, wie er ist; ab der ersten Folge wird gerechnet (sonst überschriebe `ESC[1;1H` den Vorspann)."""
    lines = restore(body).split("\n")
    first = next((i for i, l in enumerate(lines) if "\x1b" in l), len(lines))
    head = ansiart.parse(esc("\n".join(lines[:first])), WIDTH)["rows"] if first else []
    art = ansiart.parse(esc("\n".join(lines[first:])), WIDTH)["rows"]
    while art and not art[0]["c"].strip():
        art.pop(0)
    return head + art


def render(body: str) -> List[str]:
    """Fertige Bildschirmzeilen mit Pipe-Farben."""
    out = []
    for row in _rows(body):
        fg = bg = None
        text = ""
        cells = list(zip(row["c"], row["f"], row["b"]))
        while cells and cells[-1][0] == " " and cells[-1][2] == "0":
            cells.pop()
        for ch, f, b in cells:
            if b != bg:
                text += "|%02d" % (16 + int(b))
                bg = b
            if f != fg:
                text += "|%02d" % int(f, 16)
                fg = f
            text += esc(ch)
        out.append(text + "|16|07")
    return out


def plain(body: str) -> str:
    """Dasselbe ohne Farben, zum Zitieren, für NNTP und POP3. Normaler Text bleibt unverändert."""
    if not is_art(body):
        return body
    return "\n".join(row["c"].rstrip() for row in _rows(body))
