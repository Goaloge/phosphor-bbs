"""Farbige Dateibeschreibungen.

Gespeichert werden nur die Farb-Pipe-Codes |00–|23. Beim Einlesen werden ANSI, PCBoard (@X1F) und Synchronet (^A) dorthin
übersetzt; alle anderen Steuerbefehle entfallen. Bei der Anzeige wird alles außer den Farbcodes als gewöhnlicher Text behandelt.
"""
from __future__ import annotations

import re

from . import ansiart
from .terminal import esc

CODE = r"\|(?:[01]\d|2[0-3])"
_CODE = re.compile("(%s)" % CODE)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_PCB = re.compile(r"@X([0-9A-Fa-f])([0-9A-Fa-f])")
_SYNC = re.compile(r"\x01(.)")
# DOS-Farbnummer (PCBoard) = Pipe-Nummer; Synchronet benennt die Farben mit Buchstaben
_SYNC_CODES = {"k": "|00", "b": "|01", "g": "|02", "c": "|03", "r": "|04", "m": "|05", "y": "|06", "w": "|07",
               "K": "|00", "B": "|01", "G": "|02", "C": "|03", "R": "|04", "M": "|05", "Y": "|06", "W": "|07",
               "0": "|16", "1": "|20", "2": "|18", "3": "|22", "4": "|17", "5": "|21", "6": "|19", "7": "|23"}


def _from_sync(text: str) -> str:
    bright = False
    colour = 7

    def take(m: "re.Match[str]") -> str:
        nonlocal bright, colour
        key = m.group(1)
        if key in "hH":
            bright = True
        elif key in "nN":
            bright, colour = False, 7
            return "|16|07"
        elif key.lower() in "kbgcrmyw":
            colour = int(_SYNC_CODES[key][1:])
        else:
            return _SYNC_CODES.get(key, "")
        return "|%02d" % (colour + 8 if bright else colour)

    return _SYNC.sub(take, text)


def _from_ansi(text: str) -> str:
    """ANSI samt Cursorbewegungen als Zeichenraster rechnen und mit Farbcodes wieder ausschreiben."""
    out = []
    for row in ansiart.parse(text.replace("{{", "{ {"), ansiart.MIN_WIDTH * 4)["rows"]:
        fg, bg, line = "7", "0", ""
        for ch, f, b in zip(row["c"], row["f"], row["b"]):
            if b != bg:
                line += "|%02d" % (16 + int(b))
                bg = b
            if f != fg and ch != " ":
                line += "|%02d" % int(f, 16)
                fg = f
            line += ch
        out.append(line.rstrip() + ("|16|07" if (fg, bg) != ("7", "0") else ""))
    return "\n".join(out)


def from_any(text: str) -> str:
    """Fremde Farbschreibweisen in Pipe-Codes übersetzen."""
    text = _PCB.sub(lambda m: "|%02d|%02d" % (16 + (int(m.group(1), 16) & 7), int(m.group(2), 16)), text)
    if "\x01" in text:
        text = _from_sync(text)
    if "\x1b" in text:
        text = _from_ansi(text)
    return text


def strip(text: str) -> str:
    return _CODE.sub("", text)


def cut(line: str, width: int) -> str:
    """Auf `width` sichtbare Zeichen kürzen; Farbcodes zählen nicht."""
    out, used = [], 0
    for i, part in enumerate(_CODE.split(line)):
        if i % 2:
            out.append(part)
        else:
            out.append(part[:width - used])
            used += len(out[-1])
    return "".join(out)


def carry(lines: list) -> list:
    """Eine Farbe gilt bis zur nächsten, auch über Zeilen hinweg: jeder Zeile die zuletzt gültige voranstellen."""
    out, fg, bg = [], "", ""
    for line in lines:
        out.append((bg + fg + line) if strip(line).strip() else line)
        for code in _CODE.findall(line):
            if int(code[1:]) >= 16:
                bg = "" if code == "|16" else code
            else:
                fg = "" if code == "|07" else code
    return out


def show(line: str, width: int, base: str = "|07", colour: bool = True) -> str:
    """Eine Zeile zur Ausgabe: nur die Farbcodes wirken, der Rest ist Text. `base` ist die Grundfarbe."""
    parts = _CODE.split(cut(line, width))
    body = "".join((p if colour else "") if i % 2 else esc(p) for i, p in enumerate(parts))
    return base + body + ("|16|07" if colour and len(parts) > 1 else "|07")
