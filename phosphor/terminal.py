"""Terminal-Abstraktion: Pipe-Farbcodes (|00-|23), MCI-Platzhalter, Zeileneingabe."""
from __future__ import annotations

import asyncio
import re
from typing import Dict, Optional

from .telnet import IdleTimeout, TelnetStream

# Mystic-/Pascal-Farbreihenfolge -> ANSI-Farbnummer
_ANSI = [0, 4, 2, 6, 1, 5, 3, 7]
_PIPE = re.compile(r"\|(\d\d|[A-Z]{2})")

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


def esc(text: str) -> str:
    """Schützt Benutzertext, damit |-Zeichen darin nicht als Farb-/MCI-Code gelten."""
    return text.replace("|", "|PI")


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
        self.stream.write(render(text, ctx, self.ansi))
        await self.stream.drain()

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
