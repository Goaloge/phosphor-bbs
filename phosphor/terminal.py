"""Terminal-Abstraktion: Pipe-Farbcodes (|00-|23), MCI-Platzhalter, Zeileneingabe."""
from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, Optional

from . import ticker
from .telnet import IdleTimeout, TelnetStream

# Mystic-/Pascal-Farbreihenfolge -> ANSI-Farbnummer
_ANSI = [0, 4, 2, 6, 1, 5, 3, 7]
_PIPE = re.compile(r"\|(\d\d|[A-Z]{2})")
_ESC = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[78]|\r")
_MARK = re.compile(r"\x00\d+\x00")
_GOTO = re.compile(r"\x1b\[(\d+);(\d+)H")

MODES = {"utf8": ("utf-8", True), "cp437": ("cp437", True), "ascii": ("ascii", False)}


def render(text: str, ctx: Optional[Dict[str, object]] = None, ansi: bool = True) -> str:
    """Ersetzt |NN-Farbcodes, |CL/|RS/|CR und MCI-Codes (z. B. |UN) aus ctx."""
    ctx = ctx or {}

    def sub(m: "re.Match[str]") -> str:
        code = m.group(1)
        if code.isdigit():
            n = int(code)
            if n <= 15:
                return "\x1b[%d;%dm" % (1 if n > 7 else 22, 30 + _ANSI[n & 7]) if ansi else ""
            if n <= 23:
                return "\x1b[%dm" % (40 + _ANSI[n - 16]) if ansi else ""
            return m.group(0)
        if code == "CL":
            return "\x1b[2J\x1b[H" if ansi else "\n"
        if code == "RS":
            return "\x1b[0m" if ansi else ""
        if code == "CR":
            return "\n"
        if code == "PI":
            return "|"
        if code in ctx:
            return str(ctx[code])
        return m.group(0)

    return _PIPE.sub(sub, text)


def _full_lines(out: str, columns: int) -> str:
    """Zeilen über die volle Breite: viele Terminals (SyncTERM, NetRunner) springen nach dem letzten Zeichen sofort in die
    nächste Zeile, der Zeilenumbruch gäbe dann eine Leerzeile. Ein Leerzeichen und Wagenrücklauf wirken auf beiden Arten gleich."""
    lines = out.split("\n")
    for i, line in enumerate(lines[:-1]):
        seen = _ESC.sub("", _GOTO.split(line)[-1])
        lines[i] = line + (" \r" if seen and len(seen) % columns == 0 else "\n")
    return "".join(lines[:-1]) + lines[-1]


def esc(text: str) -> str:
    """Schützt Benutzertext, damit |-Zeichen darin nicht als Farb-/MCI-Code gelten."""
    return text.replace("|", "|PI").replace("{{TICKER ", "{{ticker ").replace("{{ANIM ", "{{anim ")


def clean_text(value: str) -> str:
    """Entfernt Steuerzeichen und Pipes aus Benutzereingaben (gegen ANSI-/Code-Injection)."""
    value = "".join(c for c in value if c.isprintable())
    return value.replace("|", "/").strip()


class Terminal:
    def __init__(self, stream: TelnetStream, idle_timeout: int = 900):
        self.stream = stream
        self.idle_timeout = idle_timeout
        self.ansi = False
        self.mode = "ascii"
        self.size_override = (0, 0)                  # persönliche Bildschirmgröße des Benutzers (0 = vom Terminal)
        self.stop_tickers()                          # Lauftexte des angezeigten Bildschirms

    def set_mode(self, mode: str) -> None:
        self.stream.charset, self.ansi = MODES[mode]
        self.mode = mode

    @property
    def columns(self) -> int:
        """Echte Terminalbreite (Einstellung des Benutzers, sonst vom Terminal gemeldet), ohne Begrenzung."""
        return self.size_override[0] or self.stream.width

    @property
    def width(self) -> int:
        """Breite für das Layout der Menüs und Texte: höchstens 80, sie sind für 80 Spalten gebaut."""
        return min(self.columns, 80)

    @property
    def height(self) -> int:
        return self.size_override[1] or self.stream.height

    def goto(self, x: int, y: int) -> str:
        return "\x1b[%d;%dH" % (y, x) if self.ansi else ""

    async def send(self, text: str, ctx: Optional[Dict[str, object]] = None) -> None:
        if "|CL" in text or "\x1b[2J" in text:
            self.stop_tickers()
        text, found = ticker.extract(text)
        inline: list = []

        def mark(m: "re.Match[str]") -> str:
            inline.append(m)
            return "\x00%d\x00" % (len(inline) - 1)

        if "|TK[" in text or "|AN[" in text or "|BL[" in text:
            text = ticker.INLINE.sub(mark, text)
        out = render(text, ctx, self.ansi)
        if found or inline:
            self.stop_tickers()
        elif self._tickers:
            self._lines += out.count("\n")
        if self.ansi:
            for t in found:
                t["shown"] = [self._plain(f, ctx) for f in t["frames"]] if "frames" in t else self._plain(t["text"], ctx)
                self._tickers.append(t)
        for i, m in enumerate(inline):
            out = self._place(out, "\x00%d\x00" % i, m, text, ctx)
        if self._lines >= self.height or any(not t["row"] and self._lines + t["up"] >= self.height for t in self._tickers):
            self.stop_tickers()                        # der Bildschirm ist weitergerollt: die Stelle stimmt nicht mehr
        self.stream.write(_full_lines(out, self.columns) + (self._frames(0.0) if found else ""))
        await self.stream.drain()

    # --- Lauftexte ------------------------------------------------------
    def _plain(self, text: str, ctx: Optional[Dict[str, object]]) -> str:
        """Lauftext ohne Farbcodes, mit eingesetzten Platzhaltern wie |UN."""
        body = _PIPE.sub(lambda m: "" if m.group(1).isdigit() else m.group(0), text)
        return _ESC.sub("", render(body, ctx, False)).replace("\n", " ")

    def _place(self, out: str, mark: str, m: "re.Match[str]", raw: str, ctx: Optional[Dict[str, object]]) -> str:
        """`|TK[...]`: die Stelle aus der Ausgabe davor bestimmen, dort den Anfang des Textes zeigen."""
        pos = out.find(mark)
        if pos < 0:
            return out
        before, after = out[:pos], out[pos + len(mark):]
        line = _ESC.sub("", before.rsplit("\n", 1)[-1])
        col = len(_MARK.sub("", line)) + 1
        row = None
        if "\x1b[2J\x1b[H" in before:                  # ab dem Löschen ist die Zeile bekannt
            seg = before.rsplit("\x1b[2J\x1b[H", 1)[1]
            row, gotos = 1, list(_GOTO.finditer(seg))
            if gotos:
                last = gotos[-1]
                row, seg = int(last.group(1)), seg[last.end():]
                col = int(last.group(2)) + len(_MARK.sub("", _ESC.sub("", seg.rsplit("\n", 1)[-1])))
                if "\n" in seg:
                    col = len(_MARK.sub("", _ESC.sub("", seg.rsplit("\n", 1)[-1]))) + 1
            else:
                col = len(_MARK.sub("", _ESC.sub("", seg.rsplit("\n", 1)[-1]))) + 1
            row += seg.count("\n")
        kind, first_no, second_no, body = m.group(1), m.group(2), m.group(3), m.group(4)
        room = max(0, self.columns - col + 1)
        if kind == "TK":
            shown: Any = self._plain(body, ctx)
            width = min(int(first_no or max(1, min(len(shown), 60))), room)
            speed = int(second_no or 6)
        else:                                            # Bildfolge; Blinken ist die Folge „Text, leer“
            pictures = [self._plain(body, ctx), ""] if kind == "BL" else [self._plain(f, ctx) for f in body.split(",")]
            shown = ticker.frames(pictures)
            width = min(len(shown[0]) if shown else 0, room)
            speed = int(first_no or (ticker.BLINK_SPEED if kind == "BL" else 4))
        colors = [int(c) for c in re.findall(r"\|(\d\d)", raw[:raw.find(mark)])]
        fg = next((c for c in reversed(colors) if c <= 15), 7)
        bg = next((c - 16 for c in reversed(colors) if 16 <= c <= 23), 0)
        t = {"row": row, "up": None if row else after.count("\n"), "col": col, "width": width,
             "speed": max(1, min(ticker.MAX_SPEED, speed)), "fg": fg, "bg": bg, "shown": shown}
        if row:
            del t["up"]
        first = self._piece(t, width, 0.0) if shown and width else ""
        if self.ansi and shown and width and len(self._tickers) < ticker.MAX_TICKERS:
            self._tickers.append(t)
        return before + first + after

    @staticmethod
    def _piece(t: Dict[str, Any], width: int, elapsed: float) -> str:
        shown, step = t["shown"], int(elapsed * t["speed"])
        if isinstance(shown, list):
            return shown[step % len(shown)][:width]
        return ticker.window(shown, width, step)

    def stop_tickers(self) -> None:
        self._tickers: list = []
        self._lines = 0

    def _frames(self, elapsed: float) -> str:
        out = []
        for t in self._tickers:
            width = min(t["width"], self.columns - t["col"] + 1)
            if width < 1 or (t["row"] or 0) > self.height or not t["shown"]:
                continue
            piece = self._piece(t, width, elapsed)
            colors = render("|%02d|%02d" % (t["fg"], 16 + t["bg"]))
            if t["row"]:
                goto = "\x1b[%d;%dH" % (t["row"], t["col"])
            else:                                       # vom Cursor aus gezählt: so viele Zeilen nach oben
                up = t["up"] + self._lines
                goto = ("\x1b[%dA" % up if up else "") + "\r" + ("\x1b[%dC" % (t["col"] - 1) if t["col"] > 1 else "")
            out.append("\x1b7%s%s%s\x1b[0m\x1b8" % (goto, colors, piece))
        return "".join(out)

    async def animate(self, read):
        """Auf eine Eingabe warten und dabei die Lauftexte des Bildschirms weiterschieben."""
        if not self._tickers or not self.ansi:
            return await read
        task = asyncio.ensure_future(read)
        loop = asyncio.get_running_loop()
        start, last = loop.time(), ""
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=0.05)
                if done:
                    return task.result()
                frame = self._frames(loop.time() - start)
                if frame != last:
                    self.stream.write(frame)
                    await self.stream.drain()
                    last = frame
        finally:
            if not task.done():
                task.cancel()

    async def read_key(self) -> str:
        try:
            return await asyncio.wait_for(self.stream.read_key(), self.idle_timeout)
        except asyncio.TimeoutError:
            raise IdleTimeout()

    async def read_key_within(self, seconds: float) -> Optional[str]:
        """Wie `read_key`, aber None, wenn `seconds` lang nichts kommt. Die Leerlaufgrenze gilt weiterhin."""
        if seconds >= self.idle_timeout:
            return await self.read_key()
        try:
            return await asyncio.wait_for(self.stream.read_key(), seconds)
        except asyncio.TimeoutError:
            return None

    async def read_line(self, maxlen: int = 40, mask: bool = False) -> str:
        buf = []
        while True:
            key = await self.read_key()
            if key == "ENTER":
                self.stream.write("\n")
                await self.stream.drain()
                return "".join(buf)
            if key == "BACKSPACE":
                if buf:
                    buf.pop()
                    self.stream.write("\b \b")
            elif len(key) == 1 and key.isprintable() and len(buf) < maxlen:
                buf.append(key)
                self.stream.write("*" if mask else key)
            await self.stream.drain()
