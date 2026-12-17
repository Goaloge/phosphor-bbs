"""`phosphor local`: Sysop-Konsole im eigenen Terminalfenster, ohne Telnet-Programm und ohne Passwort.

Der Befehl legt ein einmaliges Ticket an (siehe localtickets.py), verbindet sich mit der laufenden BBS auf diesem Rechner
(127.0.0.1) und reicht Tastatur und Bildschirm durch. Es ist eine echte Sitzung: Sie erscheint in „Wer ist online“, Chat,
Spy und Limits gelten wie bei jedem Anrufer. Beenden: normal abmelden, oder Strg-] (trennt sofort).

Nur macOS und Linux (Terminal im Rohmodus). Unter Windows: Knopf „Lokal anrufen“ in der Steuer-Oberfläche.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import signal
import socket
import sys
from pathlib import Path
from typing import Optional

from . import localtickets
from .config import Config
from .db import Database
from .telnet import DO, DONT, IAC, OPT_LOCAL, OPT_NAWS, OPT_TTYPE, SB, SE, WILL, WONT

QUIT_KEY = b"\x1d"                                     # Strg-]


def charset_mode(encoding: Optional[str]) -> str:
    enc = (encoding or "").lower().replace("-", "").replace("_", "")
    if enc in ("utf8", "utf8sig"):
        return "utf8"
    if enc in ("cp437", "ibm437"):
        return "cp437"
    return "ascii"


def ticket_line(token: str, mode: str) -> bytes:
    """Die Zeile, mit der sich der Client beim Server ausweist."""
    return bytes([IAC, SB, OPT_LOCAL]) + ("%s|%s" % (token, mode)).encode("ascii") + bytes([IAC, SE])


def naws(cols: int, rows: int) -> bytes:
    data = bytes([cols >> 8, cols & 255, rows >> 8, rows & 255]).replace(b"\xff", b"\xff\xff")
    return bytes([IAC, SB, OPT_NAWS]) + data + bytes([IAC, SE])


class Filter:
    """Trennt Telnet-Befehle vom Text und antwortet auf sie. `feed` liefert nur die Daten für den Bildschirm."""

    def __init__(self, size_fn, term: str = "xterm-256color"):
        self.size_fn, self.term = size_fn, term
        self.buf = b""
        self.replies = []

    def feed(self, data: bytes) -> bytes:
        data, out, i = self.buf + data, bytearray(), 0
        self.buf = b""
        while i < len(data):
            b = data[i]
            if b != IAC:
                out.append(b)
                i += 1
                continue
            if i + 1 >= len(data):
                self.buf = data[i:]
                break
            cmd = data[i + 1]
            if cmd == IAC:
                out.append(IAC)
                i += 2
            elif cmd in (DO, DONT, WILL, WONT):
                if i + 2 >= len(data):
                    self.buf = data[i:]
                    break
                self._option(cmd, data[i + 2])
                i += 3
            elif cmd == SB:
                end = data.find(bytes([IAC, SE]), i + 2)
                if end < 0:
                    if len(data) - i > 600:                 # kein Ende in Sicht: verwerfen statt ewig puffern
                        i = len(data)
                    else:
                        self.buf = data[i:]
                    break
                self._sub(data[i + 2:end])
                i = end + 2
            else:
                i += 2
        return bytes(out)

    def _option(self, cmd: int, opt: int) -> None:
        if cmd == DO and opt == OPT_NAWS:
            self.replies.append(bytes([IAC, WILL, OPT_NAWS]) + naws(*self.size_fn()))
        elif cmd == DO and opt == OPT_TTYPE:
            self.replies.append(bytes([IAC, WILL, OPT_TTYPE]))
        elif cmd == DO:
            self.replies.append(bytes([IAC, WONT, opt]))
        elif cmd == WILL and opt in (1, 3):                  # Echo und „Go Ahead unterdrücken“ vom Server: gut so
            self.replies.append(bytes([IAC, DO, opt]))
        elif cmd == WILL:
            self.replies.append(bytes([IAC, DONT, opt]))

    def _sub(self, body: bytes) -> None:
        if len(body) >= 2 and body[0] == OPT_TTYPE and body[1] == 1:
            self.replies.append(bytes([IAC, SB, OPT_TTYPE, 0]) + self.term.encode("ascii") + bytes([IAC, SE]))

    def take(self) -> bytes:
        out, self.replies = b"".join(self.replies), []
        return out


def escape_input(data: bytes) -> bytes:
    """Tasten an die BBS: 0xFF verdoppeln, Enter als CR NUL (so verlangt es Telnet)."""
    return data.replace(b"\xff", b"\xff\xff").replace(b"\r", b"\r\x00")


def terminal_size():
    s = shutil.get_terminal_size((80, 24))
    return s.columns, s.lines


async def _run(host: str, port: int, token: str, mode: str) -> int:
    import termios
    import tty
    reader, writer = await asyncio.open_connection(host, port)
    flt = Filter(terminal_size)
    writer.write(ticket_line(token, mode))
    fd_in = sys.stdin.fileno()
    saved = termios.tcgetattr(fd_in)
    loop = asyncio.get_running_loop()
    done = asyncio.Event()

    def on_stdin() -> None:
        try:
            data = os.read(fd_in, 4096)
        except OSError:
            data = b""
        if not data or QUIT_KEY in data:
            done.set()
            return
        writer.write(escape_input(data))

    def on_resize(*_a) -> None:
        cols, rows = terminal_size()
        writer.write(naws(cols, rows))

    async def pump() -> None:
        try:
            while True:
                data = await reader.read(4096)
                if not data:
                    break
                shown = flt.feed(data)
                reply = flt.take()
                if reply:
                    writer.write(reply)
                if shown:
                    sys.stdout.buffer.write(shown)
                    sys.stdout.buffer.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            done.set()

    try:
        tty.setraw(fd_in)
        loop.add_reader(fd_in, on_stdin)
        try:
            loop.add_signal_handler(signal.SIGWINCH, on_resize)
        except (NotImplementedError, AttributeError):
            pass
        task = asyncio.ensure_future(pump())
        await done.wait()
        task.cancel()
    finally:
        loop.remove_reader(fd_in)
        termios.tcsetattr(fd_in, termios.TCSADRAIN, saved)
        writer.close()
    sys.stdout.write("\r\n")
    return 0


def main(base: Path, user: Optional[str] = None, port: int = 0) -> int:
    if os.name == "nt":
        print("Die Konsole läuft nur unter macOS und Linux. Unter Windows: Knopf „Lokal anrufen“ in der Steuer-Oberfläche.",
              file=sys.stderr)
        return 1
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Dieser Befehl braucht ein Terminalfenster (Tastatur und Bildschirm).", file=sys.stderr)
        return 1
    cfg_path = base / "config" / "bbs.json"
    if not cfg_path.exists():
        print("Keine Konfiguration in %s - zuerst:  python3 -m phosphor init --dir %s" % (base, base), file=sys.stderr)
        return 1
    cfg = Config.load(cfg_path)
    if not cfg.local_login:
        print("Der lokale Login ist abgeschaltet (local_login in bbs.json).", file=sys.stderr)
        return 1
    port = port or cfg.port
    if not port:
        print("Telnet ist ausgeschaltet (port = 0). Der lokale Login braucht den Telnet-Port.", file=sys.stderr)
        return 1
    try:                                                    # läuft die BBS überhaupt?
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        print("Die BBS läuft nicht auf Port %d. Starte sie zuerst (Steuer-Oberfläche oder `python3 -m phosphor run`)." % port,
              file=sys.stderr)
        return 1
    db = Database(base / "data" / "bbs.db")
    try:
        account = localtickets.pick_user(db, cfg, user)
        if account is None:
            print("Kein passendes Konto gefunden%s." % (" für '%s'" % user if user else " (Sysop)"), file=sys.stderr)
            return 1
        token = localtickets.create(base, account["id"])
    finally:
        db.close()
    print("Lokaler Login als %s. Beenden: abmelden oder Strg-]" % account["handle"])
    return asyncio.run(_run("127.0.0.1", port, token, charset_mode(getattr(sys.stdout, "encoding", None))))
