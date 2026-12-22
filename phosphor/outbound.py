"""Ausgehendes Telnet: den Anrufer zu einem anderen System durchschalten (Menüaktion `telnet:host:port`).

Das Ziel steht nur im Menü, das der Sysop schreibt; Anrufer können keine Adresse eingeben."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from typing import Tuple

from .menus import action
from .terminal import esc

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
ECHO, SGA = 1, 3
QUIT = 29                                  # Strg-]
IDLE = 600


def parse_target(arg: str) -> Tuple[str, int, str]:
    """"host", "host:port" oder "host:port,utf8". ValueError bei Unsinn."""
    address, _, charset = arg.strip().partition(",")
    host, _, port = address.partition(":")
    number = int(port) if port else 23
    charset = charset.strip().lower() or "cp437"
    if not host or not 0 < number < 65536 or charset not in ("cp437", "utf8"):
        raise ValueError("bad target")
    return host, number, charset


class TelnetClient:
    """Trennt die Telnet-Steuerfolgen der Gegenseite von den Daten; Zustand bleibt über Blöcke erhalten."""

    def __init__(self):
        self.state, self.verb = "data", 0

    def feed(self, data: bytes) -> Tuple[bytes, bytes]:
        """(Nutzdaten, Antworten an die Gegenseite)"""
        out, reply = bytearray(), bytearray()
        for b in data:
            if self.state == "data":
                if b == IAC:
                    self.state = "iac"
                else:
                    out.append(b)
            elif self.state == "iac":
                if b in (DO, DONT, WILL, WONT):
                    self.verb, self.state = b, "option"
                elif b == SB:
                    self.state = "sub"
                else:
                    if b == IAC:
                        out.append(IAC)
                    self.state = "data"
            elif self.state == "option":
                if self.verb == WILL:
                    reply += bytes([IAC, DO if b in (ECHO, SGA) else DONT, b])
                elif self.verb == DO:
                    reply += bytes([IAC, WILL if b == SGA else WONT, b])
                self.state = "data"
            elif self.state == "sub":
                if b == IAC:
                    self.state = "subiac"
            else:
                self.state = "data" if b == SE else "sub"
        return bytes(out), bytes(reply)


async def public_address(host: str, port: int) -> Tuple[str, str]:
    """Löst `host` auf und prüft, ob jede Adresse im öffentlichen Internet liegt.

    Rückgabe `(Ergebnis, Adresse)`: `ok` mit der Adresse, zu der verbunden wird (so kann der Name zwischen Prüfung und
    Verbindung nicht auf eine interne Adresse umspringen), `private` für interne, Loopback-, Link-Local- und reservierte
    Adressen, `unresolved` wenn der Name sich nicht auflösen lässt."""
    try:
        infos = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), 8)
    except (OSError, asyncio.TimeoutError, UnicodeError):
        return "unresolved", ""
    found = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            return "private", ""
        found.append(str(ip))
    return ("ok", found[0]) if found else ("unresolved", "")


@action("telnet")
async def outbound_telnet(s, arg: str) -> None:
    try:
        host, port, charset = parse_target(arg)
    except ValueError:
        return await s.say("outbound.bad")
    await dial(s, host, port, charset)


async def dial(s, host: str, port: int, charset: str = "cp437", connect_to: str = "", source: str = "menu") -> None:
    """Schaltet den Anrufer zu `host:port` durch (verbunden wird mit `connect_to`, wenn angegeben)."""
    from .doors import _Transcoder, _closing
    await s.say("outbound.connect", host=esc(host))
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(connect_to or host, port), 15)
    except (OSError, asyncio.TimeoutError, UnicodeError):
        await s.say("outbound.failed", host=esc(host))
        return await s.pause()
    s.server.audit("outbound telnet %s:%d by %s on node %d (%s)" % (host, port, s.user["handle"], s.node, source))
    stream, client = s.stream, TelnetClient()
    show = _Transcoder(charset, s.term.mode)
    mine = "utf-8" if s.term.mode == "utf8" else "cp437"
    theirs = "utf-8" if charset == "utf8" else "cp437"
    left = s.time_left()
    deadline = None if left is None else time.time() + max(1, left)
    active = [time.time()]

    async def pump_out() -> None:
        while True:
            data = await reader.read(4096)
            if not data:
                return
            text, reply = client.feed(data)
            if reply:
                writer.write(reply)
            if text:
                await stream.write_raw(show(text))

    async def pump_in() -> None:
        while True:
            data = await stream.read_raw_some(1024, 1.0)
            if not data:
                continue
            active[0] = time.time()
            end = data.find(bytes([QUIT]))
            chunk = data if end < 0 else data[:end]
            if mine != theirs:
                chunk = chunk.decode(mine, "replace").encode(theirs, "replace")
            writer.write(chunk.replace(b"\xff", b"\xff\xff").replace(b"\r\n", b"\r").replace(b"\r", b"\r\x00"))
            await writer.drain()
            if end >= 0:
                return

    tasks = [asyncio.ensure_future(pump_out()), asyncio.ensure_future(pump_in())]
    s.activity = "telnet"
    try:
        while True:
            done, _ = await asyncio.wait(tasks, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            if done:
                error = next(iter(done)).exception()
                if error and not isinstance(error, OSError):
                    raise error
                break
            if (deadline and time.time() >= deadline) or time.time() - active[0] > IDLE or _closing(s):
                break
    finally:
        for task in tasks:
            task.cancel()
        writer.close()
        s.activity = "menu"
    await s.term.send("\x1b[0m|07\n" if s.term.ansi else "\n")
    await s.say("outbound.closed", host=esc(host))
    await s.pause()
