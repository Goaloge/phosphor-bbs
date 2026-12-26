"""Telnet-Protokollschicht: IAC-Verhandlung, Tastenerkennung, Zeichensätze."""
from __future__ import annotations

import asyncio
import re
from typing import Optional, Tuple

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
OPT_BINARY, OPT_ECHO, OPT_SGA, OPT_TTYPE, OPT_NAWS = 0, 1, 3, 24, 31
OPT_LOCAL = 157                       # eigene Option: `IAC SB 157 <ticket>|<modus> IAC SE` (lokaler Login, siehe localtickets.py)

# Rückfall für reine ASCII-Terminals (Boxzeichen, Umlaute, Pfeile ...)
_ASCII_MAP = str.maketrans({
    "─": "-", "━": "-", "═": "=", "│": "|", "║": "|", "┌": "+", "┐": "+", "└": "+",
    "┘": "+", "├": "+", "┤": "+", "┬": "+", "┴": "+", "┼": "+", "╔": "+", "╗": "+",
    "╚": "+", "╝": "+", "╠": "+", "╣": "+", "╦": "+", "╩": "+", "╬": "+",
    "█": "#", "▓": "#", "▒": ":", "░": ".", "■": "*", "•": "*", "·": "-",
    "↑": "^", "↓": "v", "←": "<", "→": ">", "…": "...", "–": "-", "—": "-",
    "„": '"', "“": '"', "”": '"', "‘": "'", "’": "'", "€": "EUR",
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
})

def _in_cp437(char: str) -> bool:
    try:
        char.encode("cp437")
        return True
    except UnicodeEncodeError:
        return False


# DOS-Zeichensatz: Was er nicht kennt (Pfeile, Anführungszeichen, …), wird ersetzt statt zu „?“; Umlaute und Rahmen bleiben.
_CP437_MAP = {code: to for code, to in _ASCII_MAP.items() if not _in_cp437(chr(code))}
_CP437_MAP.update(str.maketrans({"‚": "'", "✓": "+", "✔": "+", "✗": "x", "★": "*", "☆": "*", "×": "x"}))


# Tasten als Eingabebytes (Spy-Übernahme)
KEY_BYTES = {"ENTER": b"\r\0", "BACKSPACE": b"\x7f", "TAB": b"\t", "ESC": b"\x1b", "UP": b"\x1b[A", "DOWN": b"\x1b[B",
             "RIGHT": b"\x1b[C", "LEFT": b"\x1b[D", "HOME": b"\x1b[H", "END": b"\x1b[F", "DELETE": b"\x1b[3~",
             "PGUP": b"\x1b[5~", "PGDN": b"\x1b[6~"}


_CPR = re.compile(rb"\x1b\[(\d{1,4});(\d{1,4})R")          # Antwort auf ESC[6n


class Disconnected(Exception):
    """Gegenstelle hat aufgelegt."""


class IdleTimeout(Disconnected):
    """Zu lange keine Eingabe."""


class TelnetStream:
    def __init__(self, reader, writer, telnet: bool = True):
        self.reader = reader
        self.writer = writer
        self.mirrors: list = []           # Spy-Modus: Funktionen, die jeden ausgegebenen Text mitbekommen
        self._inj = bytearray()           # Spy-Übernahme: eingespeiste Tasten des Sysops
        self._wake: Optional["asyncio.Future"] = None
        self.charset = "ascii"            # 'utf-8' | 'cp437' | 'ascii'
        self.width = 80
        self.height = 24
        self.ttype = ""
        self.local_ticket = ""            # nur gesetzt, wenn der Client eine OPT_LOCAL-Zeile geschickt hat
        self._after_cr = False
        self._rbuf = b""                  # Lesepuffer
        self._rpos = 0
        self._acc = bytearray()           # angefangene Rohdaten-Blöcke
        self._raw_cr = False
        self.bin_in = False               # Telnet-Binary: Client -> Server
        self.bin_out = False              # Telnet-Binary: Server -> Client
        self._offered_bin = False
        self.ctrl_keys = False            # True: Strg-Tasten als CTRL_A … CTRL_Z melden (Vollbild-Editor)
        self.transfer = False             # läuft gerade eine Dateiübertragung? (Spy-Übernahme speist dann nichts ein)
        self.telnet = telnet              # False: SSH o. ä. - keine IAC-Verhandlung, alles ist Nutzdaten
        if not telnet:
            self.bin_in = self.bin_out = True

    def set_size(self, width: int, height: int) -> None:
        if width:
            self.width = max(40, min(width, 200))
        if height:
            self.height = max(10, min(height, 100))

    # --- Ausgabe --------------------------------------------------------
    def encode(self, text: str) -> bytes:
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
        if self.charset == "ascii":
            data = text.translate(_ASCII_MAP).encode("ascii", "replace")
        else:
            if self.charset == "cp437":
                text = text.translate(_CP437_MAP)
            data = text.encode(self.charset, "replace")
        return data.replace(b"\xff", b"\xff\xff") if self.telnet else data

    def write(self, text: str) -> None:
        self.writer.write(self.encode(text))
        for mirror in self.mirrors:
            try:
                mirror(text)
            except Exception:                 # ein Zuschauer darf die Sitzung nie stören
                pass

    async def drain(self) -> None:
        try:
            await self.writer.drain()
        except (ConnectionError, OSError) as exc:
            raise Disconnected() from exc

    async def negotiate(self) -> None:
        if not self.telnet:
            return
        self.writer.write(bytes([IAC, WILL, OPT_ECHO, IAC, WILL, OPT_SGA,
                                 IAC, DO, OPT_NAWS, IAC, DO, OPT_TTYPE]))
        await self.drain()

    # --- Terminal-Erkennung ---------------------------------------------
    async def _cursor_report(self, send: bytes, other: bytearray, timeout: float) -> Optional[Tuple[int, int]]:
        """Sendet `send` und wartet auf die Antwort ESC[Zeile;SpalteR. Alles andere (Tasten) sammelt `other`."""
        self.writer.write(send)
        await self.drain()
        got = bytearray()

        async def read() -> Tuple[int, int]:
            while True:
                b = await self._byte()
                if b == IAC and self.telnet:
                    if await self._handle_iac() is None:
                        continue
                got.append(b)
                m = _CPR.search(got)
                if m:
                    row, col = int(m.group(1)), int(m.group(2))   # vor clear(): m zeigt in `got`
                    other.extend(got[:m.start()])
                    got.clear()
                    return row, col
        try:
            return await asyncio.wait_for(read(), timeout)
        except asyncio.TimeoutError:
            other.extend(got)
            return None

    async def detect_terminal(self, timeout: float = 1.0) -> Optional[str]:
        """'utf8' oder 'cp437', wenn das Terminal ANSI beherrscht und der Zeichensatz eindeutig ist, sonst None.
        Probe: ein Zeichen aus drei UTF-8-Bytes schreiben und nach der Cursorspalte fragen (2 = UTF-8, 4 = CP437)."""
        other = bytearray()
        mode = None
        if await self._cursor_report(b"\x1b[6n", other, timeout):
            at = await self._cursor_report(b"\r\xe2\x96\x91\x1b[6n", other, timeout)
            self.writer.write(b"\r\x1b[K")
            await self.drain()
            mode = {2: "utf8", 4: "cp437"}.get(at[1]) if at else None
        if other:                                            # vorausgetippte Tasten bleiben erhalten
            self._rbuf, self._rpos = bytes(other) + self._rbuf[self._rpos:], 0
        return mode

    # --- Eingabe --------------------------------------------------------
    def inject_key(self, key: str) -> bool:
        """Spy-Übernahme: eine Taste so einspeisen, als hätte der Anrufer sie gedrückt. False, wenn sie nicht darstellbar ist
        oder gerade eine Dateiübertragung läuft (Binärmodus)."""
        if self.transfer:
            return False
        data = KEY_BYTES.get(key)
        if data is None:
            if len(key) != 1 or not key.isprintable():
                return False
            data = key.encode(self.charset if self.charset in ("utf-8", "cp437") else "ascii", "replace")
        if self.telnet:
            data = data.replace(b"\xff", b"\xff\xff")
        self._inj.extend(data)
        if self._wake is not None and not self._wake.done():
            self._wake.set_result(None)
        return True

    async def _fill_buffer(self) -> None:
        """Wartet auf Daten vom Anrufer oder auf eingespeiste Tasten (Spy-Übernahme)."""
        if self._inj:
            self._rbuf, self._rpos = bytes(self._inj), 0
            self._inj.clear()
            return
        task = asyncio.ensure_future(self.reader.read(4096))
        wake = self._wake = asyncio.get_running_loop().create_future()
        try:
            await asyncio.wait({task, wake}, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            if task.done() and not task.cancelled() and task.exception() is None and task.result():
                self._rbuf, self._rpos = task.result(), 0        # nichts verlieren, wenn gerade Daten kamen
            else:
                task.cancel()
                # Erst warten, bis der abgebrochene Lesevorgang den StreamReader freigegeben hat; sonst scheitert die
                # nächste Eingabe (Python 3.12/3.13) mit "read() called while another coroutine is already waiting".
                await asyncio.gather(task, return_exceptions=True)
            raise
        finally:
            self._wake = None
            wake.cancel()
        data = b""
        if task.done() and not task.cancelled():
            exc = task.exception()
            if exc is not None:
                if isinstance(exc, (ConnectionError, OSError)):
                    raise Disconnected() from exc
                raise exc
            data = task.result()
            if not data and not self._inj:
                raise Disconnected()
        else:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        inj = bytes(self._inj)
        self._inj.clear()
        self._rbuf, self._rpos = inj + data, 0

    async def _byte(self) -> int:
        if self._rpos >= len(self._rbuf):
            await self._fill_buffer()
        b = self._rbuf[self._rpos]
        self._rpos += 1
        return b

    async def _handle_iac(self) -> Optional[int]:
        """Verarbeitet eine IAC-Sequenz. Gibt 255 zurück, wenn es ein Datenbyte 0xFF war."""
        cmd = await self._byte()
        if cmd == IAC:
            return IAC
        if cmd in (DO, DONT, WILL, WONT):
            opt = await self._byte()
            if opt == OPT_BINARY:
                if cmd == DO:
                    self.bin_out = True
                    if not self._offered_bin:
                        self.writer.write(bytes([IAC, WILL, OPT_BINARY]))
                elif cmd == WILL:
                    self.bin_in = True
                    if not self._offered_bin:
                        self.writer.write(bytes([IAC, DO, OPT_BINARY]))
                elif cmd == DONT:
                    self.bin_out = False
                else:
                    self.bin_in = False
            elif cmd == DO and opt not in (OPT_ECHO, OPT_SGA):
                self.writer.write(bytes([IAC, WONT, opt]))
            elif cmd == WILL and opt == OPT_TTYPE:
                self.writer.write(bytes([IAC, SB, OPT_TTYPE, 1, IAC, SE]))
            elif cmd == WILL and opt != OPT_NAWS:
                self.writer.write(bytes([IAC, DONT, opt]))
        elif cmd == SB:
            data = bytearray()
            while True:
                b = await self._byte()
                if b == IAC:
                    n = await self._byte()
                    if n == SE:
                        break
                    if n == IAC and len(data) < 512:
                        data.append(IAC)
                elif len(data) < 512:
                    data.append(b)
            self._subnegotiation(bytes(data))
        return None

    def _subnegotiation(self, d: bytes) -> None:
        if len(d) >= 5 and d[0] == OPT_NAWS:
            w, h = (d[1] << 8) | d[2], (d[3] << 8) | d[4]
            if w:
                self.width = max(40, min(w, 200))
            if h:
                self.height = max(10, min(h, 100))
        elif len(d) >= 2 and d[0] == OPT_TTYPE and d[1] == 0:
            self.ttype = d[2:42].decode("ascii", "ignore")
        elif len(d) >= 2 and d[0] == OPT_LOCAL:
            self.local_ticket = d[1:120].decode("ascii", "ignore")

    async def read_local_ticket(self, timeout: float) -> str:
        """Wartet kurz auf eine OPT_LOCAL-Zeile (nur für Verbindungen von diesem Rechner, solange ein Ticket offen ist).
        Verarbeitet dabei nur Telnet-Befehle; sobald ein normales Zeichen kommt, endet das Warten, ohne es zu verbrauchen."""
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        try:
            while not self.local_ticket and loop.time() < end:
                if self._rpos >= len(self._rbuf):
                    await asyncio.wait_for(self._fill_buffer(), max(0.01, end - loop.time()))
                if self._rbuf[self._rpos] != IAC:
                    break
                self._rpos += 1
                await self._handle_iac()
        except asyncio.TimeoutError:
            pass
        return self.local_ticket

    async def read_key(self) -> str:
        """Liefert ein Zeichen oder einen Namen: ENTER, BACKSPACE, UP, DOWN, ..."""
        while True:
            b = await self._byte()
            if b == IAC and self.telnet:
                await self._handle_iac()
                continue
            if self._after_cr:
                self._after_cr = False
                if b in (0, 10):
                    continue
            if b == 13:
                self._after_cr = True
                return "ENTER"
            if b == 10:
                return "ENTER"
            if b in (8, 127):
                return "BACKSPACE"
            if b == 9:
                return "TAB"
            if b == 3:
                return "CTRL_C"
            if b == 27:
                key = await self._escape()
                if key:
                    return key
                continue
            if b < 32:
                if self.ctrl_keys and 1 <= b <= 26:
                    return "CTRL_" + chr(64 + b)
                continue
            if b < 128:
                return chr(b)
            ch = await self._high_byte(b)
            if ch:
                return ch

    async def _high_byte(self, b: int) -> Optional[str]:
        if self.charset == "cp437":
            return bytes([b]).decode("cp437")
        if self.charset == "utf-8":
            need = 1 if 0xC0 <= b < 0xE0 else 2 if 0xE0 <= b < 0xF0 else 3 if 0xF0 <= b < 0xF8 else 0
            raw = bytearray([b])
            for _ in range(need):
                raw.append(await self._byte())
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return None
        return None

    async def _escape(self) -> Optional[str]:
        try:
            b = await asyncio.wait_for(self._byte(), 0.1)
        except asyncio.TimeoutError:
            return "ESC"
        if b not in (ord("["), ord("O")):
            return "ESC"
        params = ""
        for _ in range(20):
            c = await self._byte()
            if 0x40 <= c <= 0x7E:
                final = chr(c)
                break
            params += chr(c)
        else:
            return None
        if params.startswith("<"):                          # Maus (SGR): nur Drücken der linken Taste zählt
            p = params[1:].split(";")
            if final == "M" and len(p) == 3 and p[0] == "0" and p[1].isdigit() and p[2].isdigit():
                return "MOUSE:%s:%s" % (p[1], p[2])
            return None
        if final in "ABCDHF":
            return {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT",
                    "H": "HOME", "F": "END"}[final]
        if final == "~":
            return {"1": "HOME", "7": "HOME", "4": "END", "8": "END", "3": "DELETE",
                    "5": "PGUP", "6": "PGDN"}.get(params)
        return None

    # --- Rohmodus für Dateiübertragungen --------------------------------
    def _raw_nb(self) -> Optional[int]:
        """Nächstes Rohbyte aus dem Puffer, ohne zu warten (None = leer oder IAC)."""
        while self._rpos < len(self._rbuf):
            b = self._rbuf[self._rpos]
            if b == IAC and self.telnet:
                return None
            self._rpos += 1
            if self._raw_cr and b == 0 and not self.bin_in:
                self._raw_cr = False                      # CR NUL -> CR
                continue
            self._raw_cr = b == 13
            return b
        return None

    async def _raw(self) -> int:
        while True:
            b = await self._byte()
            if b == IAC and self.telnet:
                lit = await self._handle_iac()
                if lit is not None:
                    self._raw_cr = False
                    return lit
                continue
            if self._raw_cr and b == 0 and not self.bin_in:
                self._raw_cr = False
                continue
            self._raw_cr = b == 13
            return b

    async def _fill(self, n: int) -> None:
        while len(self._acc) < n:
            self._acc.append(await self._raw())

    async def read_raw(self, n: int, timeout: float) -> Optional[bytes]:
        """Genau n Rohbytes oder None bei Zeitüberschreitung (Teilbytes bleiben erhalten)."""
        try:
            await asyncio.wait_for(self._fill(n), timeout)
        except asyncio.TimeoutError:
            return None
        out = bytes(self._acc[:n])
        del self._acc[:n]
        return out

    async def read_raw_some(self, maxn: int, timeout: float) -> bytes:
        """Mindestens 1, höchstens maxn Rohbytes; b'' bei Zeitüberschreitung."""
        first = await self.read_raw(1, timeout)
        if first is None:
            return b""
        out = bytearray(first)
        while len(out) < maxn:
            b = self._raw_nb()
            if b is None:
                break
            out.append(b)
        return bytes(out)

    async def write_raw(self, data: bytes) -> None:
        if self.telnet:
            data = data.replace(b"\xff", b"\xff\xff")
            if not self.bin_out:
                data = data.replace(b"\r", b"\r\x00")
        self.writer.write(data)
        await self.drain()

    async def purge_raw(self) -> None:
        """Verwirft alles, was noch unterwegs ist (z. B. Reste nach einer Übertragung)."""
        self._acc.clear()
        self._rbuf, self._rpos = b"", 0
        while True:
            try:
                data = await asyncio.wait_for(self.reader.read(4096), 0.15)
            except asyncio.TimeoutError:
                return
            except (ConnectionError, OSError) as exc:
                raise Disconnected() from exc
            if not data:
                raise Disconnected()

    async def negotiate_binary(self, wait: float = 0.8) -> None:
        self.transfer = True
        if not self.telnet:
            return
        self._offered_bin = True
        self.writer.write(bytes([IAC, DO, OPT_BINARY, IAC, WILL, OPT_BINARY]))
        await self.drain()

        async def watch() -> None:                # wartet, bis beide Antworten da sind
            while not (self.bin_in and self.bin_out):
                if await self._byte() == IAC:
                    await self._handle_iac()

        try:
            await asyncio.wait_for(watch(), wait)
        except asyncio.TimeoutError:
            pass                                  # Client ohne Binary-Option: trotzdem weiter

    async def end_binary(self) -> None:
        self.transfer = False
        if not self.telnet:
            return
        self._offered_bin = False
        self.writer.write(bytes([IAC, WONT, OPT_BINARY, IAC, DONT, OPT_BINARY]))
        self.bin_in = self.bin_out = False
        await self.drain()
