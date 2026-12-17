"""Gemeinsames für die zeilenbasierten Zusatzserver (POP3, FTP): Start mit TLS, Verbindungsgrenzen, Anmeldung.

Wie beim NNTP-Gateway gilt: ein Passwort wird nur über TLS oder von dieser Maschine aus angenommen.
"""
from __future__ import annotations

import asyncio
import logging
import ssl
from typing import Any, Dict, Optional

from . import auth
from .nntpd import is_local

log = logging.getLogger("phosphor.server")
MAX_LINE = 1024
IDLE = 600.0
MAX_PER_IP = 5
MAX_TOTAL = 40


class LineServer:
    name = "?"
    busy = b""                                      # Antwort, wenn die Verbindung abgewiesen wird

    def __init__(self, bbs, host: str, port: int, use_tls: bool):
        self.bbs, self.cfg = bbs, bbs.config
        self.host, self._port, self.use_tls = host, port, use_tls
        self.ssl: Optional[ssl.SSLContext] = None
        self._server: Optional[asyncio.AbstractServer] = None
        self._per_ip: Dict[str, int] = {}
        self._writers: set = set()

    async def start(self) -> None:
        if self.use_tls:
            cert, key = self.bbs._path(self.cfg.tls_cert), self.bbs._path(self.cfg.tls_key)
            if not (cert.exists() and key.exists()):
                log.error("%s: TLS ist an, aber das Zertifikat fehlt (%s). Der Server bleibt aus.", self.name, cert)
                return
            self.ssl = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.ssl.minimum_version = ssl.TLSVersion.TLSv1_2
            self.ssl.load_cert_chain(str(cert), str(key))
        try:
            self._server = await asyncio.start_server(self._handle, self.host, self._port, ssl=self.ssl, limit=MAX_LINE * 4)
        except OSError as exc:
            log.error("%s: Port %s lässt sich nicht öffnen: %s", self.name, self._port, exc)

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            for w in list(self._writers):
                w.close()
            await self._server.wait_closed()

    async def _handle(self, reader, writer) -> None:
        peer = writer.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        if self.bbs.guard.banned_now(ip) or self.bbs.guard.blacklisted(ip) or self._per_ip.get(ip, 0) >= MAX_PER_IP \
                or len(self._writers) >= MAX_TOTAL:
            writer.write(self.busy)
            writer.close()
            return
        self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        self._writers.add(writer)
        try:
            await self.session(reader, writer, ip)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError, OSError, ValueError):
            pass
        except Exception:
            log.exception("%s-Sitzung", self.name)
        finally:
            self._per_ip[ip] -= 1
            self._writers.discard(writer)
            writer.close()

    async def session(self, reader, writer, ip: str) -> None:
        raise NotImplementedError

    def secure(self, ip: str) -> bool:
        return self.ssl is not None or is_local(ip)

    async def login(self, handle: str, password: str, ip: str) -> Optional[Dict[str, Any]]:
        db = self.bbs.db
        user = db.get_user_by_handle(handle[:40])
        ok = await asyncio.get_running_loop().run_in_executor(
            None, auth.verify_password, password, user["pw_hash"] if user else auth.DUMMY_HASH)
        if self.bbs.guard.banned_now(ip):
            return None
        if user and ok and not user["locked"] and not user.get("system"):
            return user
        self.bbs.guard.fail(ip)
        log.warning("%s-Fehlversuch von %s (Benutzer %r)", self.name, ip, handle[:20])
        return None


def server_context(bbs) -> Optional[ssl.SSLContext]:
    """TLS-Kontext für STARTTLS, wenn ein Zertifikat da ist."""
    cert, key = bbs._path(bbs.config.tls_cert), bbs._path(bbs.config.tls_key)
    if not (cert.exists() and key.exists()):
        return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        ctx.load_cert_chain(str(cert), str(key))
    except (OSError, ssl.SSLError):
        return None
    return ctx


async def upgrade_tls(reader, writer, ctx: ssl.SSLContext) -> None:
    """Eine offene Verbindung auf TLS umstellen (Python 3.9 hat noch kein `StreamWriter.start_tls`)."""
    if reader._buffer:                              # schon Gesendetes vor dem Handschlag: Einschleusen verhindern
        raise ConnectionError("data before TLS handshake")
    await writer.drain()
    transport = writer.transport
    protocol = transport.get_protocol()
    new = await asyncio.wait_for(asyncio.get_running_loop().start_tls(transport, protocol, ctx, server_side=True), 30)
    writer._transport = reader._transport = protocol._transport = new
    protocol._over_ssl = True


async def read_line(reader) -> Optional[str]:
    raw = await asyncio.wait_for(reader.readline(), IDLE)
    if not raw:
        return None
    if len(raw) > MAX_LINE:
        raise ValueError("line too long")
    return raw.decode("utf-8", "replace").rstrip("\r\n")
