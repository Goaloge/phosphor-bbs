"""Vollbild-Editor für Nachrichten und Post, mit Zitatfenster.

Läuft nur mit ANSI und einem Fenster ab 40 × 12 Zeichen (`usable`), sonst bleibt der Zeileneditor aus `messages.py`.
Bedienung: tippen mit Wortumbruch, Pfeile/Pos1/Ende/Bild auf/ab, ESC öffnet die Befehlszeile. Strg-Z speichert,
Strg-A bricht ab, Strg-Q öffnet das Zitatfenster, Strg-Y löscht die Zeile; `/s` und `/a` auf eigener Zeile gehen auch.
"""
from __future__ import annotations

import asyncio
import re
import textwrap
from typing import List, Optional

from . import listview, menus, spell
from .telnet import Disconnected
from .terminal import esc

MIN_WIDTH, MIN_HEIGHT = 40, 12
TAB = 4


def usable(s) -> bool:
    return bool(s.server.config.fse_enabled and (s.user or {}).get("editor_mode", "") != "line" and s.term.ansi and s.term.width >= MIN_WIDTH and s.term.height >= MIN_HEIGHT)


def quote_lines(body: str, width: int) -> List[str]:
    """Die Originalnachricht als Zitatzeilen: ohne Steuerzeichen, umgebrochen, mit "> " davor."""
    out: List[str] = []
    for raw in body.split("\n"):
        line = "".join(c for c in raw.expandtabs(TAB) if c.isprintable()).rstrip()
        parts = textwrap.wrap(line, width - 2, drop_whitespace=True) if line else [""]
        out.extend("> " + p for p in parts or [""])
    while out and out[-1] == "> ":
        out.pop()
    return out


class Buffer:
    """Text und Cursor, ohne Bildschirm. `soft[i]`: Zeile i läuft durch Umbruch in der nächsten weiter."""

    def __init__(self, width: int, max_lines: int):
        self.width, self.max_lines = width, max_lines
        self.lines: List[str] = [""]
        self.soft: List[bool] = [False]
        self.row = self.col = 0

    def text(self) -> str:
        lines = [x.rstrip() for x in self.lines]
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines)

    def load(self, text: str) -> None:
        """Vorhandenen Text übernehmen; zu lange Zeilen (schmaleres Fenster) werden umbrochen, Cursor ans Ende."""
        lines: List[str] = []
        for line in text.split("\n"):
            lines += textwrap.wrap(line, self.width) if len(line) > self.width else [line]
        self.lines = lines[:self.max_lines] or [""]
        self.soft = [False] * len(self.lines)
        self.row, self.col = len(self.lines) - 1, len(self.lines[-1])

    def _new_line(self, at: int, text: str) -> None:
        self.lines.insert(at, text)
        self.soft.insert(at, False)

    def insert(self, ch: str) -> bool:
        line = self.lines[self.row]
        new = line[:self.col] + ch + line[self.col:]
        if len(new) > self.width and len(self.lines) >= self.max_lines:
            return False
        self.lines[self.row] = new
        self.col += 1
        self._wrap(self.row)
        return True

    def _wrap(self, i: int) -> None:
        while i < len(self.lines) and len(self.lines[i]) > self.width:
            line = self.lines[i]
            space = line.rfind(" ", 1, self.width + 1)
            cut, skip = (space, 1) if space > 0 else (self.width, 0)
            head, rest = line[:cut], line[cut + skip:]
            self.lines[i] = head
            if self.soft[i] and i + 1 < len(self.lines):
                joint = " " if skip and self.lines[i + 1] and rest else ""
                self.lines[i + 1] = rest + joint + self.lines[i + 1]
            else:
                self._new_line(i + 1, rest)
                self.soft[i] = True
            if self.row == i and self.col > cut:
                self.row, self.col = i + 1, max(0, self.col - cut - skip)
            i += 1

    def enter(self) -> bool:
        if len(self.lines) >= self.max_lines:
            return False
        line = self.lines[self.row]
        self.lines[self.row] = line[:self.col]
        self._new_line(self.row + 1, line[self.col:])
        self.soft[self.row + 1], self.soft[self.row] = self.soft[self.row], False
        self.row, self.col = self.row + 1, 0
        return True

    def _join(self, i: int) -> bool:
        """Zeile i+1 an Zeile i hängen, wenn beides zusammen in eine Zeile passt."""
        if len(self.lines[i]) + len(self.lines[i + 1]) > self.width:
            return False
        self.lines[i] += self.lines.pop(i + 1)
        self.soft[i] = self.soft.pop(i + 1)
        return True

    def backspace(self) -> None:
        if self.col > 0:
            line = self.lines[self.row]
            self.lines[self.row] = line[:self.col - 1] + line[self.col:]
            self.col -= 1
        elif self.row > 0:
            up = len(self.lines[self.row - 1])
            if not self.lines[self.row]:
                self.lines.pop(self.row)
                self.soft.pop(self.row)
                self.soft[self.row - 1] = False
            else:
                self._join(self.row - 1)                     # passt es nicht, geht nur der Cursor hoch
            self.row, self.col = self.row - 1, up

    def delete(self) -> None:
        line = self.lines[self.row]
        if self.col < len(line):
            self.lines[self.row] = line[:self.col] + line[self.col + 1:]
        elif self.row + 1 < len(self.lines):
            self._join(self.row)

    def delete_line(self) -> None:
        if len(self.lines) == 1:
            self.lines, self.soft = [""], [False]
        else:
            self.lines.pop(self.row)
            self.soft.pop(self.row)
            if self.row > 0:
                self.soft[self.row - 1] = False
            self.row = min(self.row, len(self.lines) - 1)
        self.col = 0

    def reflow(self) -> None:
        """Den Absatz um den Cursor neu umbrechen. Leerzeilen und Zitate begrenzen ihn."""
        def plain(i: int) -> bool:
            return bool(self.lines[i].strip()) and not self.lines[i].startswith(">")
        if not plain(self.row):
            return
        first = last = self.row
        while first and plain(first - 1):
            first -= 1
        while last + 1 < len(self.lines) and plain(last + 1):
            last += 1
        text = " ".join(x.strip() for x in self.lines[first:last + 1])
        new = textwrap.wrap(text, self.width, break_on_hyphens=False)
        self.lines[first:last + 1] = new
        self.soft[first:last + 1] = [True] * (len(new) - 1) + [False]
        self.row = first + len(new) - 1
        self.col = len(new[-1])

    def cut_line(self) -> str:
        line = self.lines[self.row]
        self.delete_line()
        return line

    def paste(self, lines: List[str]) -> bool:
        """Ausgeschnittene Zeilen vor der Cursorzeile einfügen; alle oder keine."""
        if len(self.lines) + len(lines) > self.max_lines:
            return False
        if self.row:
            self.soft[self.row - 1] = False
        self.lines[self.row:self.row] = [x[:self.width] for x in lines]
        self.soft[self.row:self.row] = [False] * len(lines)
        self.row, self.col = self.row + len(lines), 0
        return True

    def word_left(self) -> None:
        if self.col == 0:
            return self.move("LEFT", 0)
        head = self.lines[self.row][:self.col].rstrip()
        self.col = head.rfind(" ") + 1

    def word_right(self) -> None:
        line = self.lines[self.row]
        if self.col >= len(line):
            return self.move("RIGHT", 0)
        space = line.find(" ", self.col)
        while 0 <= space < len(line) and line[space] == " ":
            space += 1
        self.col = space if space >= 0 else len(line)

    def delete_word(self) -> None:
        """Das Wort links vom Cursor löschen, am Zeilenanfang wie Rücktaste."""
        if self.col == 0:
            return self.backspace()
        end = self.col
        self.word_left()
        line = self.lines[self.row]
        self.lines[self.row] = line[:self.col] + line[end:]

    def paste_line(self, text: str) -> bool:
        """Eine fertige Zeile (Zitat) vor die Cursorzeile setzen, der Cursor bleibt dahinter."""
        if len(self.lines) >= self.max_lines:
            return False
        if self.col and self.lines[self.row]:
            self.enter()
            if self.lines[self.row] and len(self.lines) >= self.max_lines:
                return False
        if self.row > 0:
            self.soft[self.row - 1] = False
        self._new_line(self.row, text[:self.width])
        self.row, self.col = self.row + 1, 0
        return True

    def move(self, key: str, page: int) -> None:
        if key == "LEFT":
            if self.col > 0:
                self.col -= 1
            elif self.row > 0:
                self.row -= 1
                self.col = len(self.lines[self.row])
        elif key == "RIGHT":
            if self.col < len(self.lines[self.row]):
                self.col += 1
            elif self.row + 1 < len(self.lines):
                self.row, self.col = self.row + 1, 0
        elif key == "HOME":
            self.col = 0
        elif key == "END":
            self.col = len(self.lines[self.row])
        else:
            step = {"UP": -1, "DOWN": 1, "PGUP": -page, "PGDN": page}[key]
            self.row = max(0, min(len(self.lines) - 1, self.row + step))
            self.col = min(self.col, len(self.lines[self.row]))


class Editor:
    def __init__(self, s, subject: str, original: Optional[str], max_lines: int, max_body: int, line_len: int, where: str = ""):
        self.s, self.subject, self.max_lines, self.max_body, self.where = s, subject, max_lines, max_body, where
        width = min(line_len, s.term.width - 1)
        self.buf = Buffer(width, max_lines)
        self.quote = quote_lines(original, width) if original else []
        self.qpos = self.qtop = self.top = 0
        self.quoting = False
        self.note = ""
        self.cut: List[str] = []
        self.on_park = None
        self.cutting = False               # direkt aufeinander folgende Schnitte sammeln
        self.head = self._head_lines()
        self.first = len(self.head) + 1    # Bildschirmzeile der ersten Textzeile

    # --- Bildschirm ------------------------------------------------------
    def _head_lines(self) -> List[str]:
        """Kopf über dem Text: das Bild `edit_head` des Themes (|SU = Betreff, |WH = Bereich oder Empfänger), sonst Betreff und Linie."""
        s = self.s
        theme = getattr(s, "theme", None)
        art = theme.screen("edit_head", s.lang, s.term.columns) if theme else None
        if art:
            text = art.replace("|CL", "").replace("|RS", "").replace("|CR", "\n").rstrip("\n ").replace("|SU", esc(self.subject)).replace("|WH", esc(self.where))
            lines = [x.rstrip("\r") for x in text.split("\n")][:max(1, min(8, s.term.height // 3))]
            return [listview.clip(x, s.term.width - 1) for x in lines] or [""]
        width = s.term.width - 1
        head = "%s: %s" % (s.t("msg.hdr.subject"), self.subject)
        return ["|11" + esc(head[:width]), "|08" + "─" * width]

    def _rows(self) -> int:
        """Zeilen für den Text (ohne Kopf, Statuszeile und Zitatfenster)."""
        return max(3, self.s.term.height - self.first - self._quote_rows())

    def _quote_rows(self) -> int:
        return min(8, max(3, self.s.term.height // 3)) + 1 if self.quoting else 0

    def _at(self, x: int, y: int) -> str:
        return "\x1b[%d;%dH" % (y, x)

    def _line(self, i: int) -> str:
        text = self.buf.lines[i] if i < len(self.buf.lines) else ""
        color = "|03" if text.startswith(">") else "|07"
        return self._at(1, self.first + i - self.top) + color + esc(text) + "\x1b[K"

    def _status(self) -> str:
        t = self.s.t
        hint = self.note or t("fse.hint.quoting" if self.quoting else ("fse.hint.reply" if self.quote else "fse.hint"))
        hint = re.sub(r"\|(\d\d|CL|CR)", "", hint)            # Meldungen aus den Sprachdateien tragen Farbcodes
        pos = "%d/%d " % (self.buf.row + 1, self.max_lines)
        width = self.s.term.width - 1
        return self._at(1, self.s.term.height) + "|17|15" + esc((pos + " " + hint)[:width].ljust(width)) + "|16|07"

    def _cursor(self) -> str:
        if self.quoting:
            return self._at(1, self.first + 1 + self._rows() + self.qpos - self.qtop)
        return self._at(self.buf.col + 1, self.first + self.buf.row - self.top)

    def _scroll(self) -> bool:
        old, rows = self.top, self._rows()
        if self.buf.row < self.top:
            self.top = self.buf.row
        elif self.buf.row >= self.top + rows:
            self.top = self.buf.row - rows + 1
        return old != self.top

    async def draw(self) -> None:
        """Alles neu zeichnen."""
        self._scroll()
        width, rows = self.s.term.width - 1, self._rows()
        out = ["\x1b[0m\x1b[2J"] + [self._at(1, 1 + n) + line + "|16|07" for n, line in enumerate(self.head)]
        out += [self._line(self.top + i) for i in range(rows)]
        if self.quoting:
            height = self._quote_rows() - 1
            self.qtop = min(max(self.qtop, self.qpos - height + 1), self.qpos)
            title = " %s " % self.s.t("fse.quote.title")
            out.append(self._at(1, self.first + rows) + "|08──|11" + esc(title[:width - 2]) + "|08" + "─" * max(0, width - 2 - len(title)))
            for n in range(height):
                i = self.qtop + n
                text = esc(self.quote[i]) if i < len(self.quote) else ""
                color = "|17|15" if i == self.qpos else "|03"
                out.append(self._at(1, self.first + 1 + rows + n) + color + text + "|16|07\x1b[K")
        out.append(self._status() + self._cursor())
        await self.s.term.send("".join(out))

    async def update(self, before: List[str]) -> None:
        """Nach einer Eingabe nur das Nötige zeichnen: alles, wenn sich außer der Cursorzeile etwas geändert hat."""
        lines, row = self.buf.lines, self.buf.row
        if self._scroll() or len(lines) != len(before) or any(a != b for i, (a, b) in enumerate(zip(lines, before)) if i != row):
            return await self.draw()
        await self.s.term.send(self._line(row) + self._status() + self._cursor())

    # --- Eingabe ---------------------------------------------------------
    async def command(self) -> str:
        """ESC: Befehlsfenster (Menü `edit` mit dem Bild `edit_menu`), sonst eine Befehlszeile. Liefert save, abort, quote, delline … oder ""."""
        item = await menus.popup(self.s, "edit")
        if item is not False:                                   # Fenster war da: der gewählte Punkt, bei Esc nichts
            name = str((item or {}).get("action", "")).partition(":")[2]
            return name if name in ("save", "abort", "delline", "cut", "paste", "reflow", "park", "spell", "quote") and (name != "quote" or self.quote) else ""
        keys = "fse.menu.reply" if self.quote else "fse.menu"
        width = self.s.term.width - 1
        await self.s.term.send(self._at(1, self.s.term.height) + "|20|15" + esc(self.s.t(keys)[:width].ljust(width)) + "|16|07")
        key = (await self.s.term.read_key()).upper()
        return {"S": "save", "A": "abort", "Q": "quote" if self.quote else "", "D": "delline",
                "K": "cut", "E": "paste", "U": "reflow", "M": "park", "P": "spell"}.get(key, "")

    def spell(self) -> None:
        """Cursor hinter das nächste unbekannte Wort setzen und es in der Statuszeile nennen."""
        s, buf = self.s, self.buf
        words = spell.dictionary(s.server.base_dir, s.lang)
        if words is None:
            self.note = s.t("fse.spell.none")
            return
        found = spell.next_unknown(buf.lines, buf.row, buf.col, words, s.lang)
        if found is None:
            self.note = s.t("fse.spell.ok")
            return
        buf.row, buf.col = found[0], found[1] + len(found[2])
        self.note = s.t("fse.spell.found", word=found[2])

    def quote_key(self, key: str) -> None:
        last = len(self.quote) - 1
        steps = {"UP": -1, "DOWN": 1, "PGUP": -5, "PGDN": 5, "HOME": -len(self.quote), "END": len(self.quote)}
        if key in steps:
            self.qpos = max(0, min(last, self.qpos + steps[key]))
        elif key in ("ENTER", " "):
            if self.buf.paste_line(self.quote[self.qpos]):
                self.qpos = min(last, self.qpos + 1)
            else:
                self.note = self.s.t("edit.toolines")
        elif key.upper() == "A":
            for line in self.quote:
                if not self.buf.paste_line(line):
                    self.note = self.s.t("edit.toolines")
                    break
            self.quoting = False
        elif key in ("ESC", "CTRL_Q", "LEFT") or key.upper() == "Q":
            self.quoting = False

    async def run(self) -> Optional[str]:
        s, buf = self.s, self.buf
        await self.draw()
        while True:
            key = await s.term.read_key()
            self.note, action = "", ""
            if self.quoting:
                self.quote_key(key)
                await self.draw()
                continue
            before = list(buf.lines)
            if len(key) == 1 and key.isprintable():
                if not buf.insert(key):
                    self.note = s.t("edit.toolines")
            elif key == "ENTER":
                command = buf.lines[buf.row].strip().lower()
                if command in ("/s", "/a"):
                    buf.delete_line()
                    action = "save" if command == "/s" else "abort"
                elif not buf.enter():
                    self.note = s.t("edit.toolines")
            elif key == "BACKSPACE":
                buf.backspace()
            elif key == "DELETE":
                buf.delete()
            elif key == "TAB":
                for _ in range(TAB):
                    buf.insert(" ")
            elif key in ("UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PGUP", "PGDN"):
                buf.move(key, self._rows())
            elif key == "ESC":
                action = await self.command()
            else:
                action = {"CTRL_Z": "save", "CTRL_A": "abort", "CTRL_Q": "quote" if self.quote else "", "CTRL_Y": "delline",
                          "CTRL_K": "cut", "CTRL_U": "paste", "CTRL_B": "reflow", "CTRL_T": "wordleft",
                          "CTRL_R": "wordright", "CTRL_W": "delword", "CTRL_P": "spell"}.get(key, "")
            if action == "save":
                body = buf.text()
                if not body.strip():
                    self.note = s.t("edit.empty")
                elif len(body) > self.max_body:
                    self.note = s.t("edit.toolong")
                else:
                    return body
            elif action == "park" and self.on_park:
                if not buf.text().strip():
                    self.note = s.t("edit.empty")
                else:
                    self.on_park(buf.text())
                    return None
            elif action == "abort":
                if not buf.text().strip():
                    return None
                await s.term.send(self._at(1, s.term.height) + "\x1b[K")
                if await s.confirm("edit.abort.confirm", default=False):
                    return None
            elif action == "spell":
                self.spell()
            elif action == "quote":
                self.quoting = True
            elif action == "delline":
                buf.delete_line()
            elif action == "cut":
                if not self.cutting:
                    self.cut = []
                self.cut.append(buf.cut_line())
            elif action == "paste":
                if not buf.paste(self.cut):
                    self.note = s.t("edit.toolines")
            elif action == "reflow":
                buf.reflow()
            elif action == "wordleft":
                buf.word_left()
            elif action == "wordright":
                buf.word_right()
            elif action == "delword":
                buf.delete_word()
            if key != "ESC" or action:
                self.cutting = action == "cut"
            if action or key == "ESC":
                await self.draw()
            else:
                await self.update(before)


async def edit(s, subject: str, original: Optional[str], max_lines: int, max_body: int, line_len: int,
               initial: str = "", on_drop=None, on_park=None, where: str = "") -> Optional[str]:
    """Text bearbeiten; None, wenn abgebrochen wurde. `initial` füllt den Editor vor, `on_drop(text)` bekommt den
    Stand, wenn die Sitzung mitten im Schreiben abbricht."""
    stream = s.term.stream
    stream.ctrl_keys = True
    try:
        editor = Editor(s, subject, original, max_lines, max_body, line_len, where)
        editor.on_park = on_park
        if initial:
            editor.buf.load(initial)
        try:
            return await editor.run()
        except (Disconnected, asyncio.CancelledError):
            if on_drop:
                on_drop(editor.buf.text())
            raise
    finally:
        stream.ctrl_keys = False
        await s.term.send("\x1b[0m|CL")
