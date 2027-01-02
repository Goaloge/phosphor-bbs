"""Scrollbare Lightbar-Liste für Nachrichten- und Dateibereiche (Mystic-Stil).

Pfeil auf/ab bewegt den Balken, Pfeil links/rechts und Bild auf/ab blättern seitenweise, und Pos1/Ende springen, die Liste scrollt, wenn sie nicht auf den Bildschirm passt.
`pick` liefert zurück, was der Benutzer gewählt hat; was dann passiert, entscheiden die Aufrufer. Nur mit ANSI und eingeschalteter
Lightbar (siehe `enabled`); sonst bleiben die klassischen nummerierten Listen.
"""
from __future__ import annotations

import asyncio
import re
from typing import Awaitable, Callable, List, NamedTuple, Optional, Set, Tuple

from . import barcolor, ticker
from .terminal import esc

HEADING = "\x00"                                   # Zeilenanfang: Trennzeile, wird nie als Balken gezeichnet
MIN_HEIGHT = 8                                    # kleinere Fenster: klassische Liste
FRAME_MIN = (40, 14)                              # kleinere Fenster: Liste ohne Rahmen
MIN_ROWS = 5                                      # so viele Zeilen bleiben neben einem Kopfbild mindestens
_COLOR = re.compile(r"\|(?:0\d|1[0-5])")          # Vordergrundfarben (werden im Balken ersetzt)
_ANY_PIPE = re.compile(r"\|\d\d")
_TOKEN = re.compile(r"\|PI|\|\d\d|.", re.S)

RowLines = Callable[[int], List[str]]

# Felder, die zu lang sein dürfen: gekürzt mit „»“, in der Zeile unter dem Balken als Laufschrift
_FIELD = re.compile("\x01(\\d+)\x02([^\x03\x04]*)(?:\x03([^\x04]*))?\x04")
MARQUEE_PAUSE, MARQUEE_SPEED = 1.5, 5             # Sekunden bis zum Start, Zeichen je Sekunde


def field(text: str, width: int, pad: bool = True, short: str = "") -> str:
    """Benutzertext für eine Spalte der Breite `width`. Was nicht hineinpasst, bleibt ganz erhalten und wird erst beim
    Zeichnen gekürzt oder bewegt (`expand`). `short` ist eine eigene Kurzform statt „»“ am Ende; beginnt sie mit \x05,
    ist sie eine fertige Zeile mit Farbcodes (Benutzertext darin schon geschützt)."""
    text = "".join(c for c in str(text) if c.isprintable())
    if width <= 0:
        return ""
    if len(text) <= width:
        return esc(text.ljust(width) if pad else text)
    return "\x01%d\x02%s%s\x04" % (width, text, "\x03" + short if short else "")


def expand(line: str, offset: Optional[int] = None, mark: str = "»") -> str:
    """Lange Felder einsetzen: ohne `offset` gekürzt (mit `mark`), sonst der Ausschnitt der Laufschrift."""
    def piece(m: "re.Match[str]") -> str:
        width, text = int(m.group(1)), m.group(2)
        if offset is None:
            if (m.group(3) or "").startswith("\x05"):
                return m.group(3)[1:]
            return esc(m.group(3) or text[:width - len(mark)] + mark)
        return esc(ticker.window(text, width, offset))

    return _FIELD.sub(piece, line)


async def _key_while_moving(term, paint: Callable[[int], Awaitable[None]]) -> str:
    """Auf eine Taste warten und dabei die Laufschrift weiterschieben. Das Lesen wird nie abgebrochen und neu begonnen,
    damit keine halbe Tastenfolge verloren geht."""
    task = asyncio.ensure_future(term.read_key())
    loop = asyncio.get_running_loop()
    start, last = loop.time(), 0
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=0.1)
            if done:
                return task.result()
            offset = int(max(0.0, loop.time() - start - MARQUEE_PAUSE) * MARQUEE_SPEED)
            if offset != last:
                last = offset
                await paint(offset)
    finally:
        if not task.done():
            task.cancel()


def enabled(s) -> bool:
    """Lightbar-Listen gibt es mit ANSI, dem Menümodus „Lightbar“ und einem Fenster von mindestens 8 Zeilen."""
    return bool(s.term.ansi and (s.user or {}).get("menu_mode", "") == "" and s.term.height >= MIN_HEIGHT)


def visible_len(text: str) -> int:
    """Sichtbare Zeichen eines Textes mit Farbcodes (|NN wird nicht gezählt, |PI ist ein Zeichen, lange Felder zählen
    mit ihrer Spaltenbreite)."""
    return len(_ANY_PIPE.sub("", expand(text).replace("|PI", "x")))


def bar(text: str, width: int, color: str = "|17|15") -> str:
    """Zeile als Balken: weiß auf blau, aufgefüllt bis zur Breite."""
    plain = _COLOR.sub("", text)
    pad = max(0, width - visible_len(plain))
    return "%s%s%s|16|07" % (color, plain, " " * pad)


def plain_line(text: str) -> str:
    return "%s|07\x1b[K" % text                    # Rest der Zeile löschen, falls hier eben der Balken war


def fit(count: int, top: int, avail: int, row_lines: RowLines) -> List[Tuple[int, int]]:
    """Zeilen ab `top`, die in `avail` Bildschirmzeilen passen: Liste aus (Nummer, Zeilenzahl); mindestens eine."""
    out: List[Tuple[int, int]] = []
    used = 0
    for i in range(top, count):
        h = max(1, len(row_lines(i)))
        if out and used + h > avail:
            break
        out.append((i, h))
        used += h
    return out


def peek(count: int, win: List[Tuple[int, int]], avail: int, row_lines: RowLines) -> List[Tuple[int, int]]:
    """Die nächste Zeile angeschnitten, wenn unter den ganzen noch mindestens zwei Bildschirmzeilen frei sind: sonst sähe
    eine Liste mit hohen Einträgen (Dateibeschreibungen) so aus, als käme nichts mehr."""
    rest = avail - sum(h for _, h in win)
    i = win[-1][0] + 1
    return [(i, rest)] if rest >= 2 and i < count else []


class Layout(NamedTuple):
    """Rahmen-Layout einer Liste: `art` ist der Name einer Anzeigedatei über dem Rahmen (z. B. `head_files`),
    `title` steht im oberen Rand, `info` sind Zeilen darunter, `columns` die Spaltenüberschrift."""
    art: str
    title: str
    columns: str = ""
    info: Tuple[str, ...] = ()


def clip(text: str, width: int) -> str:
    """Text mit Farbcodes auf `width` sichtbare Zeichen kürzen (|PI zählt als ein Zeichen und wird nie zerteilt)."""
    out, used = [], 0
    for tok in _TOKEN.findall(text):
        if tok != "|PI" and _ANY_PIPE.fullmatch(tok):
            out.append(tok)
        elif used < width:
            out.append(tok)
            used += 1
    return "".join(out)


def pad(text: str, width: int) -> str:
    text = clip(text, width)
    return text + " " * (width - visible_len(text))


def plain_title(text: str) -> str:
    """Überschrift wie "|11=== Dateibereiche ===" ohne Farben und Zierstriche."""
    return _ANY_PIPE.sub("", text).strip().strip("=═").strip()


def art_lines(s, name: str, width: int) -> List[str]:
    text = s.theme.screen(name, s.lang, s.term.columns) if name else None
    if not text:
        return []
    lines = text.replace("|CL", "").replace("|RS", "").replace("|CR", "\n").rstrip("\n ").split("\n")
    return [clip(line.rstrip("\r"), width) for line in lines]


def thumb(count: int, top: int, shown: int, height: int) -> Tuple[int, int]:
    """Lage und Länge des Schiebers im Rollbalken."""
    size = max(1, min(height, height * shown // max(1, count)))
    last = max(1, count - shown)
    return min(height - size, (height - size) * top // last), size


def _wrap(hint: str, width: int) -> List[str]:
    """An den Trennzeichen zwischen den Tasten umbrechen."""
    lines = [""]
    for part in re.split(r"( [·-] )", hint):
        if len(lines[-1]) + len(part) <= width:
            lines[-1] += part
        elif part.strip() not in ("·", "-"):
            lines.append(part[:width])
    return [l.rstrip(" ·-") for l in lines]


async def pick(s, count: int, row_lines: RowLines, **options) -> Tuple[str, int]:
    """Wie `_pick`, aber ohne blinkenden Cursor hinter der Tastenzeile."""
    await s.term.send("\x1b[?25l")
    try:
        return await _pick(s, count, row_lines, **options)
    finally:
        try:
            await s.term.send("\x1b[?25h")
        except (ConnectionError, OSError):
            pass


async def _pick(s, count: int, row_lines: RowLines, *, header: str, hint: str = "", keys: str = "", start: int = 0,
               marks: Optional[Set[int]] = None, layout: Optional[Layout] = None) -> Tuple[str, int]:
    """Zeigt die Liste und wartet auf eine Wahl.

    `row_lines(i)` liefert die Bildschirmzeilen (mit Farbcodes) der Zeile i, `header` den Kopf (endet mit Zeilenumbruch),
    `keys` zusätzliche Buchstaben, die zurückgegeben werden. Mit `marks` markiert die Leertaste Zeilen (die Aufrufer
    zeigen die Markierung in `row_lines`). Rückgabe `(Ereignis, Nummer)`: `enter` (Enter), `back` (Q oder
    Esc) oder ein Buchstabe aus `keys`; Nummer ist die Zeile unter dem Balken.
    """
    barc = barcolor.bar(s)                                        # Farbe des Balkens; `color` unten ist die des Rahmens
    color = barc
    if count <= 0:
        return "back", 0
    term = s.term
    width = max(20, term.width - 1)
    framed = bool(layout and term.width >= FRAME_MIN[0] and term.height >= FRAME_MIN[1])
    inner = width - 4                                             # "║ " Zeile " ║"
    if framed:
        color, accent = s.t("list.frame"), s.t("list.title")
        title = " %s " % clip(layout.title, width - 8)
        boxed = lambda line: "%s║|07 %s|07 %s║|07" % (color, pad(line, inner), color)
        head = [color + "╔═╡" + accent + title + color + "╞" + "═" * max(0, width - 5 - visible_len(title)) + "╗|07"]
        head += [boxed(line) for line in layout.info]
        if layout.columns:
            head += [boxed(layout.columns), color + "╟" + "─" * (width - 2) + "╢|07"]
        art = art_lines(s, layout.art, width)
        if term.height - len(art) - len(head) - 2 < MIN_ROWS:      # Kopfbild zu hoch für dieses Fenster
            art = []
        header = "".join(line + "|16|07\n" for line in art + head)
    first_y = header.count("\n") + 1
    hints = _wrap(hint, width)                                     # lange Tastenzeilen umbrechen statt abschneiden
    footer_y = max(first_y + 2, term.height - len(hints))
    avail = max(1, footer_y - first_y)
    sel = max(0, min(start, count - 1))
    top = 0
    digits = ""
    wanted = {k.upper() for k in keys}

    def window() -> List[Tuple[int, int]]:
        nonlocal top
        top = max(0, min(top, count - 1))
        if sel < top:
            top = sel
        while True:
            win = fit(count, top, avail, row_lines)
            if win and sel <= win[-1][0]:
                return win
            if top >= sel:
                return win
            top += 1

    def paint(i: int, y: int, h: int, offset: Optional[int] = None) -> str:
        lines = row_lines(i)[:h] or [""]
        out = []
        for n, line in enumerate(lines):
            chosen = i == sel and not line.startswith(HEADING)
            moved = None if line.startswith(HEADING) or i != sel else offset
            line = expand(line.lstrip(HEADING), moved)
            if framed:
                body = bar(clip(line, inner), inner, barc) if chosen else pad(line, inner) + "|07"
                out.append(term.goto(1, y + n) + "%s║|07 %s %s%s|07\x1b[K" % (color, body, color, edge(y + n - first_y)))
                continue
            text = bar(line, width, barc) if chosen else plain_line(line)
            out.append(term.goto(1, y + n) + text)
        return "".join(out)

    def edge(row: int) -> str:
        """Rechter Rand: Rollbalken, sobald die Liste nicht ganz zu sehen ist."""
        if shown >= count:
            return "║"
        at, size = thumb(count, top, shown, avail)
        return "█" if at <= row < at + size else "░"

    def keys_help() -> str:
        return "".join(term.goto(1, footer_y + 1 + n) + "|08" + line + "|07\x1b[K" for n, line in enumerate(hints))

    def status(win_end: int) -> str:
        extra = "  |15Nr: %s|07" % digits if digits else ""
        arrows = "  |08%s%s|07" % ("^" if top > 0 else " ", "v" if win_end < count else " ")     # ASCII: gilt für alle Zeichensätze
        if framed:
            label = "|15 %d/%d%s " % (sel + 1, count, "  Nr: " + digits if digits else "") + color
            first = color + "╚═" + label + "═" * max(0, width - 3 - visible_len(label)) + "╝|07\x1b[K"
            return term.goto(1, footer_y) + first + keys_help()
        return term.goto(1, footer_y) + "|08%d/%d|07%s%s\x1b[K" % (sel + 1, count, extra, arrows) + keys_help()

    full = True
    old_sel = sel
    old_top = top
    while True:
        win = window()
        win_end = win[-1][0] + 1
        shown = len(win)
        out: List[str] = []
        if full:
            out.append("|CL" + header)
        if full or top != old_top:
            y = first_y
            for i, h in win + peek(count, win, avail, row_lines):
                out.append(paint(i, y, h))
                y += h
            while y < footer_y:                                   # Rest des Bereichs leeren (nach Scrollen oder Löschen)
                empty = "%s║%s%s|07" % (color, " " * (width - 2), edge(y - first_y)) if framed else ""
                out.append(term.goto(1, y) + empty + "\x1b[K")
                y += 1
        else:                                                         # nur Balken verschoben: zwei Zeilen neu zeichnen
            y = first_y
            for i, h in win:
                if i in (sel, old_sel):
                    out.append(paint(i, y, h))
                y += h
        out.append(status(win_end))
        await term.send("".join(out), s.ctx())
        full, old_sel, old_top = False, sel, top

        at_y, moving = first_y, None
        for i, h in win:
            if i == sel and any(_FIELD.search(l) for l in row_lines(i)[:h] if not l.startswith(HEADING)):
                moving = (i, at_y, h)
            at_y += h
        if moving:
            async def move(offset: int, row: Tuple[int, int, int] = moving) -> None:
                await term.send(paint(*row, offset=offset), s.ctx())

            key = await _key_while_moving(term, move)
            old_top = top
            await term.send(paint(*moving), s.ctx())              # wieder gekürzt, falls der Balken weiterwandert
        else:
            key = await term.read_key()
        page = max(1, len(win) - 1)
        if key == "UP":
            sel, digits = max(0, sel - 1), ""
        elif key == "DOWN":
            sel, digits = min(count - 1, sel + 1), ""
        elif key == "PGUP" or key == "LEFT":
            sel, digits = max(0, sel - page), ""
        elif key == "PGDN" or key == "RIGHT":
            sel, digits = min(count - 1, sel + page), ""
        elif key == "HOME":
            sel, digits = 0, ""
        elif key == "END":
            sel, digits = count - 1, ""
        elif key == "?":
            full = True
        elif key == "ENTER":
            if digits:
                n = int(digits)
                digits = ""
                if 1 <= n <= count:
                    return "enter", n - 1
                continue
            return "enter", sel
        elif key == "BACKSPACE":
            digits = digits[:-1]
        elif key == " " and marks is not None:
            marks.symmetric_difference_update({sel})                   # die Zeile wird beim nächsten Zeichnen neu gemalt
            sel = min(count - 1, sel + 1)
        elif len(key) == 1 and key.isdigit():
            digits = (digits + key)[:6]
        elif key == "ESC":
            return "back", sel
        elif len(key) == 1 and key.upper() in wanted:
            return key.upper(), sel
        elif len(key) == 1 and key.upper() == "Q":
            return "back", sel
