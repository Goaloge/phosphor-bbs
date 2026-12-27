"""RLogin-Doors: Der Anrufer wird zu einem anderen Server weitergereicht (zum Beispiel DoorParty), wahlweise durch einen
SSH-Tunnel (braucht `asyncssh`). Eintrag in config/doors.json:

    {"key": "P", "name": "DoorParty", "type": "rlogin",
     "rlogin_host": "dp.example.org", "rlogin_port": 513, "rlogin_tag": "xyz", "rlogin_code": "bordello",
     "ssh_host": "dp.example.org", "ssh_port": 2022, "ssh_user": "...", "ssh_password": "..."}

Die RLogin-Anmeldung besteht aus drei Feldern: ein je Benutzer gleichbleibendes, nur der BBS bekanntes Passwort, der Name
`[tag]Handle` und als Terminaltyp die Kennung des Spiels (leer = Menü des Servers)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

log = logging.getLogger("phosphor.rlogin")
CONNECT_TIMEOUT = 20


def problem(d: Dict[str, Any]) -> str:
    """Was fehlt dem Eintrag zum Starten? "" = nichts."""
    if not str(d.get("rlogin_host") or "").strip():
        return "rlogin_host (Server) fehlt."
    for name in ("rlogin_port", "ssh_port"):
        v = d.get(name)
        if v is not None and not (type(v) is int and 1 <= v <= 65535):
            return "%s muss eine Zahl von 1 bis 65535 sein." % name
    if str(d.get("ssh_host") or "").strip() and not (d.get("ssh_user") and d.get("ssh_password")):
        return "Für den SSH-Tunnel fehlen ssh_user und ssh_password."
    return ""


def _private_file(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as f:
        f.write(data)


def user_password(base: Path, user_id: int) -> str:
    """Gleichbleibendes Passwort je Benutzer. Der Schlüssel dazu liegt in config/ und wird mitgesichert: Geht er verloren,
    erkennt der Server die Benutzer nicht wieder."""
    path = Path(base) / "config" / "rlogin_secret"
    try:
        secret = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        secret = ""
    if not secret:
        secret = secrets.token_hex(32)
        _private_file(path, secret + "\n")
    return hmac.new(secret.encode("ascii"), str(user_id).encode("ascii"), hashlib.sha256).hexdigest()[:20]


def handshake(door: Dict[str, Any], handle: str, password: str) -> bytes:
    tag = str(door.get("rlogin_tag") or "").strip().strip("[]")
    name = ("[%s]%s" % (tag, handle)) if tag else handle
    term = str(door.get("rlogin_code") or "").strip() or "ansi-bbs/115200"
    parts = [password, name, term]
    return b"\0" + b"".join(p.replace("\0", "").encode("cp437", "replace") + b"\0" for p in parts)


async def _tunnel(base: Path, door: Dict[str, Any]):
    """SSH-Verbindung zum Server. Beim ersten Mal wird dessen Schlüssel gemerkt, danach muss er passen."""
    import asyncssh
    host, port = str(door["ssh_host"]).strip(), int(door.get("ssh_port") or 22)
    pin = Path(base) / "config" / ("rlogin_hostkey_%s_%d" % (re.sub(r"[^A-Za-z0-9.-]", "_", host), port))
    known: Optional[tuple] = None
    if pin.is_file():
        known = ([asyncssh.import_public_key(pin.read_text(encoding="ascii"))], [], [])
    conn = await asyncssh.connect(host, port=port, username=str(door["ssh_user"]), password=str(door["ssh_password"]),
                                  known_hosts=known, client_keys=None, agent_path=None, config=None)
    if known is None:
        _private_file(pin, conn.get_server_host_key().export_public_key().decode("ascii"))
    return conn


async def run(s, door: Dict[str, Any], deadline: float, transcode, closing) -> int:
    """Verbinden und Bytes in beide Richtungen reichen, bis eine Seite auflegt oder die Zeit um ist. -1 = keine Verbindung."""
    base = s.server.base_dir
    host, port = str(door["rlogin_host"]).strip(), int(door.get("rlogin_port") or 513)
    conn = writer = None
    try:
        async def connect():
            nonlocal conn
            if str(door.get("ssh_host") or "").strip():
                conn = await _tunnel(base, door)
                return await conn.open_connection(host, port)
            return await asyncio.open_connection(host, port)

        reader, writer = await asyncio.wait_for(connect(), CONNECT_TIMEOUT)
        writer.write(handshake(door, s.user["handle"], user_password(base, s.user["id"])))
        first = await asyncio.wait_for(reader.read(4096), CONNECT_TIMEOUT)
    except ImportError:
        log.error("RLogin-Door %s: für den SSH-Tunnel fehlt das Paket asyncssh", door.get("key"))
        first = b""
    except Exception as exc:                          # Netz, Anmeldung, fremder Schlüssel: nie die Sitzung abreißen
        log.warning("RLogin-Door %s: %s: %s", door.get("key"), type(exc).__name__, exc)
        first = b""
    if not first:
        if writer is not None:
            writer.close()
        if conn is not None:
            conn.close()
        return -1
    s.server.audit("door %s started by %s on node %d" % (door["key"], s.user["handle"], s.node))
    if first.startswith(b"\0"):                       # Bestätigung des Servers
        first = first[1:]

    async def pump_out() -> None:
        data = first or await reader.read(4096)
        while data:
            await s.stream.write_raw(transcode(data))
            data = await reader.read(4096)

    async def pump_in() -> None:
        while True:
            data = await s.stream.read_raw_some(1024, 1.0)
            if data:
                writer.write(data)
                await writer.drain()

    tasks = [asyncio.ensure_future(pump_out()), asyncio.ensure_future(pump_in())]
    s.activity = "door:" + str(door["key"])
    try:
        while time.time() < deadline and not closing(s):
            done, _ = await asyncio.wait(tasks, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            if done:
                exc = tasks[1].exception() if tasks[1] in done else None
                if exc is not None and not isinstance(exc, OSError):
                    raise exc                         # Anrufer weg oder untätig: wie bei anderen Doors
                break
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        writer.close()
        if conn is not None:
            conn.close()
        s.activity = "menu"
        try:
            await s.stream.purge_raw()
        except Exception:
            pass
    return 0
