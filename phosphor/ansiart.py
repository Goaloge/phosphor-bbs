"""ANSI-Bilder als Zeichenraster: Pipe-Codes und ANSI-Folgen lesen, als Pipe-Text oder klassische .ans-Datei (CP437 mit SAUCE) schreiben.

Ein Bild ist {"width": n, "clear": bool, "rows": [{"c": Zeichen, "f": Vordergrund je Zeichen als Hexziffer (0–15), "b": Hintergrund
als Ziffer (0–7)}], "cut": bool}. Die Farbnummern sind die der Pipe-Codes (|00–|15, |16–|23). Platzhalter wie |UN bleiben als Text stehen.
"""
from __future__ import annotations

import re
import struct
import time
from typing import Any, Dict, List

from . import ticker

MIN_WIDTH, MAX_WIDTH, MAX_ROWS = 20, 160, 200
_ANSI_TO_PIPE = [0, 4, 2, 6, 1, 5, 3, 7]            # ANSI-Farbe -> Pipe-Farbe (die Zuordnung ist ihre eigene Umkehrung)
_TOKEN = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])|\|(\d\d|CL|CR|RS|PI)|\r\n|\n|\r|\t|.", re.S)
_NEEDS_PI = re.compile(r"\|(?=\d\d|CL|CR|RS|PI)")
Cell = List[Any]                                     # [Zeichen, fg, bg]


def parse(text: str, width: int = 80) -> Dict[str, Any]:
    width = max(MIN_WIDTH, min(MAX_WIDTH, int(width)))
    text, tickers = ticker.extract(text)
    rows: List[List[Cell]] = []
    x = y = 0
    fg, bg, bold = 7, 0, False
    saved = (0, 0)
    clear = cut = False

    def put(ch: str) -> None:
        nonlocal x, y, cut
        if x >= width:                               # Zeilenumbruch erst, wenn noch etwas folgt
            x, y = 0, y + 1
        if y >= MAX_ROWS:
            cut = True
            return
        while len(rows) <= y:
            rows.append([])
        line = rows[y]
        while len(line) <= x:
            line.append([" ", 7, 0])
        line[x] = [ch, fg, bg]
        x += 1

    for m in _TOKEN.finditer(text):
        token, args, cmd, pipe = m.group(0), m.group(1), m.group(2), m.group(3)
        if cmd:
            nums = [int(n) if n.isdigit() else 0 for n in (args or "").split(";")]
            n = max(1, nums[0])
            if cmd == "m":
                for code in nums:
                    if code == 0:
                        fg, bg, bold = 7, 0, False
                    elif code == 1:
                        bold, fg = True, fg | 8
                    elif code == 22:
                        bold, fg = False, fg & 7
                    elif 30 <= code <= 37:
                        fg = _ANSI_TO_PIPE[code - 30] | (8 if bold else 0)
                    elif 90 <= code <= 97:
                        fg = _ANSI_TO_PIPE[code - 90] | 8
                    elif 40 <= code <= 47:
                        bg = _ANSI_TO_PIPE[code - 40]
            elif cmd in "Hf":
                y = min(MAX_ROWS - 1, max(0, nums[0] - 1))
                x = min(width - 1, max(0, (nums[1] if len(nums) > 1 else 1) - 1))
            elif cmd == "A":
                y = max(0, y - n)
            elif cmd == "B":
                y = min(MAX_ROWS - 1, y + n)
            elif cmd == "C":
                x = min(width - 1, x + n)
            elif cmd == "D":
                x = max(0, x - n)
            elif cmd == "s":
                saved = (x, y)
            elif cmd == "u":
                x, y = saved
            elif cmd == "J" and nums[0] == 2:
                rows.clear()
                x = y = 0
                clear = True
        elif pipe:
            if pipe.isdigit():
                n = int(pipe)
                if n <= 15:
                    fg, bold = n, n > 7
                elif n <= 23:
                    bg = n - 16
                else:
                    for ch in token:
                        put(ch)
            elif pipe == "CL":
                rows.clear()
                x = y = 0
                clear = True
            elif pipe == "CR":
                x, y = 0, y + 1
            elif pipe == "RS":
                fg, bg, bold = 7, 0, False
            else:
                put("|")
        elif token in ("\r\n", "\n"):
            x, y = 0, y + 1
        elif token == "\r":
            x = 0
        elif token == "\t":
            x = min(width - 1, (x // 8 + 1) * 8)
        elif token.isprintable():
            put(token)
    while len(rows) < min(y, MAX_ROWS):
        rows.append([])
    out = [{"c": "".join(c[0] for c in r), "f": "".join("%x" % c[1] for c in r), "b": "".join(str(c[2]) for c in r)} for r in rows]
    return {"width": width, "clear": clear, "rows": out, "cut": cut, "tickers": tickers}


def _cells(rows: Any, width: int) -> List[List[Cell]]:
    """Raster aus der Oberfläche prüfen; leere Zellen am Zeilen- und Bildende fallen weg."""
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Höchstens %d Zeilen." % MAX_ROWS)
    out: List[List[Cell]] = []
    for row in rows:
        try:
            c, f, b = row["c"], row["f"], row["b"]
            if not (isinstance(c, str) and len(c) == len(f) == len(b) <= width and all(ch.isprintable() for ch in c)):
                raise ValueError
            line = [[ch, int(f[i], 16), int(b[i])] for i, ch in enumerate(c)]
            if any(not 0 <= cell[2] <= 7 for cell in line):
                raise ValueError
        except (KeyError, TypeError, ValueError, IndexError):
            raise ValueError("Ungültige Bilddaten.")
        while line and line[-1][0] == " " and line[-1][2] == 0:
            line.pop()
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def to_pipe(rows: Any, width: int = 80, clear: bool = False, tickers: Any = None) -> str:
    lines = []
    fg = bg = None
    for line in _cells(rows, width):
        text = "".join(c[0] for c in line)
        escaped = {m.start() for m in _NEEDS_PI.finditer(text)}
        out = []
        for i, (ch, f, b) in enumerate(line):
            if b != bg and not (bg is None and b == 0 and ch != " "):
                out.append("|%02d" % (16 + b))
                bg = b
            elif bg is None:
                out.append("|16")
                bg = 0
            if f != fg and ch != " ":                 # bei Leerzeichen ist die Vordergrundfarbe egal
                out.append("|%02d" % f)
                fg = f
            out.append("|PI" if i in escaped else ch)
        if bg:                                        # Hintergrund nie über das Zeilenende ziehen
            out.append("|16")
            bg = 0
        lines.append("".join(out))
    return ("|CL" if clear else "") + "\n".join(lines) + "|16|07" + ticker.build(tickers) + "\n"


def to_ans(rows: Any, width: int = 80, clear: bool = False, title: str = "") -> bytes:
    """Klassische .ans-Datei: CP437, ANSI-Farben, SAUCE-Block. Zeichen ohne CP437-Entsprechung werden zu „?“."""
    grid = _cells(rows, width)
    out = bytearray(b"\x1b[0m" + (b"\x1b[2J\x1b[H" if clear else b""))
    for line in grid:
        last = None
        for ch, f, b in line:
            if (f, b) != last:
                out += ("\x1b[0;%s%d;%dm" % ("1;" if f > 7 else "", 30 + _ANSI_TO_PIPE[f & 7], 40 + _ANSI_TO_PIPE[b])).encode("ascii")
                last = (f, b)
            out += ch.encode("cp437", "replace")
        out += b"\x1b[0m"
        if len(line) < width:                         # eine volle Zeile bricht von selbst um
            out += b"\r\n"

    def field(text: str, size: int) -> bytes:
        return text.encode("cp437", "replace")[:size].ljust(size, b" ")

    sauce = (b"SAUCE00" + field(title, 35) + field("", 20) + field("", 20) + time.strftime("%Y%m%d").encode("ascii")
             + struct.pack("<I", len(out)) + bytes([1, 1]) + struct.pack("<HHHH", width, len(grid), 0, 0)
             + bytes([0, 0]) + b"IBM VGA".ljust(22, b"\0"))
    return bytes(out) + b"\x1a" + sauce
