"""Web-Zugang ohne Zusatzpakete: Terminal im Browser (WebSocket) und Sysop-Dashboard.

- `/`        Homepage (siehe homepage.py), wenn eingeschaltet, sonst das Terminal
- `/terminal` Terminal im Browser (eigener, kleiner ANSI-Emulator in phosphor/web/term.js)
- `/admin`   Dashboard für Sysops (HTTP Basic mit BBS-Konto, Stufe 200+): Nodes, Benutzer, Durchsage
- `/ws`      WebSocket zum BBS (nur gleicher Ursprung)

Sicherheit: Standard-Bindung ist 127.0.0.1. Für Zugriff von außen einen Reverse-Proxy mit TLS davorsetzen
oder `web_tls` mit Zertifikat einschalten. Das Dashboard verweigert Anmeldungen über unverschlüsselte
Verbindungen von anderen Rechnern. Schreibende Aufrufe verlangen JSON und denselben Ursprung (gegen CSRF).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import ssl
import struct
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from . import auth, homepage, localtickets

log = logging.getLogger("phosphor.web")
WEB_DIR = Path(__file__).parent / "web"
WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME = 1 << 16
MAX_BODY = 4096
STATIC = {"term.js": "application/javascript", "term.css": "text/css", "admin.js": "application/javascript",
          "admin.css": "text/css"}
SECURITY = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws: wss:; frame-ancestors 'none'; "
                               "base-uri 'none'; form-action 'none'",
}
# Nur für /terminal und nur, wenn die eigene Homepage es einbettet: fremde Seiten dürfen es weiterhin nicht
EMBEDDABLE = {"X-Frame-Options": "SAMEORIGIN",
              "Content-Security-Policy": SECURITY["Content-Security-Policy"].replace("frame-ancestors 'none'", "frame-ancestors 'self'")}
REASONS = {200: "OK", 101: "Switching Protocols", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
           404: "Not Found", 405: "Method Not Allowed", 413: "Payload Too Large", 429: "Too Many Requests"}


class HTTPError(Exception):
    def __init__(self, status: int, text: str = "", headers: Optional[Dict[str, str]] = None):
        self.status, self.text, self.headers = status, text or REASONS.get(status, ""), headers or {}


def _is_loopback(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1") or ip.startswith("::ffff:127.")


# --- WebSocket -------------------------------------------------------------
def encode_frame(opcode: int, payload: bytes) -> bytes:
    n = len(payload)
    if n < 126:
        head = struct.pack("!BB", 0x80 | opcode, n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x80 | opcode, 126, n)
    else:
        head = struct.pack("!BBQ", 0x80 | opcode, 127, n)
    return head + payload


async def read_frame(reader: asyncio.StreamReader) -> Tuple[int, bool, bytes]:
    """Ein Frame vom Client (muss maskiert sein). Gibt (opcode, fin, payload) zurück."""
    b1, b2 = await reader.readexactly(2)
    fin, opcode = bool(b1 & 0x80), b1 & 0x0F
    if b1 & 0x70 or not b2 & 0x80:
        raise ValueError("protocol error")
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack("!H", await reader.readexactly(2))[0]
    elif n == 127:
        n = struct.unpack("!Q", await reader.readexactly(8))[0]
    if n > MAX_FRAME:
        raise ValueError("frame too large")
    mask = await reader.readexactly(4)
    data = bytearray(await reader.readexactly(n))
    for i in range(n):
        data[i] ^= mask[i & 3]
    return opcode, fin, bytes(data)


class WSReader:
    """Eingabe der Web-Sitzung, mit der Schnittstelle des SSH/Telnet-Readers (read, attach)."""

    def __init__(self) -> None:
        self.q: "asyncio.Queue[Optional[bytes]]" = asyncio.Queue()
        self._left = b""
        self._cb = None
        self._size: Optional[Tuple[int, int]] = None

    def attach(self, callback) -> None:
        self._cb = callback
        if self._size:
            callback(*self._size)

    def resize(self, cols: int, rows: int) -> None:
        self._size = (cols, rows)
        if self._cb:
            self._cb(cols, rows)

    async def read(self, n: int) -> bytes:
        if not self._left:
            data = await self.q.get()
            if data is None:
                return b""
            self._left = data
        out, self._left = self._left[:n], self._left[n:]
        return out


class WSWriter:
    def __init__(self, writer: asyncio.StreamWriter):
        self._w = writer
        self._closing = False
        self._lock = asyncio.Lock()

    def write(self, data: bytes) -> None:
        if data and not self._closing:
            for i in range(0, len(data), 8192):
                self._w.write(encode_frame(0x2, data[i:i + 8192]))

    async def drain(self) -> None:
        try:
            await self._w.drain()
        except (ConnectionError, OSError) as exc:
            raise ConnectionResetError(str(exc))

    def send_control(self, opcode: int, payload: bytes = b"") -> None:
        if not self._closing:
            self._w.write(encode_frame(opcode, payload))

    def close(self) -> None:
        if not self._closing:
            self._closing = True
            try:
                self._w.write(encode_frame(0x8, struct.pack("!H", 1000)))
            except Exception:
                pass
            self._w.close()

    def is_closing(self) -> bool:
        return self._closing or self._w.is_closing()

    def get_extra_info(self, name: str, default=None):
        return self._w.get_extra_info(name, default)


# --- HTTP ------------------------------------------------------------------
class WebServer:
    def __init__(self, bbs):
        self.bbs = bbs
        self.cfg = bbs.config
        self._server: Optional[asyncio.AbstractServer] = None
        self.tls = False

    async def start(self) -> None:
        ctx = None
        if self.cfg.web_tls:
            cert, key = self.bbs._path(self.cfg.tls_cert), self.bbs._path(self.cfg.tls_key)
            if not (cert.exists() and key.exists()):
                log.error("web_tls ist an, aber das Zertifikat fehlt (%s). Web-Zugang bleibt aus.", cert)
                return
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(str(cert), str(key))
            self.tls = True
        self._server = await asyncio.start_server(self._handle, self.cfg.web_host, self.cfg.web_port, ssl=ctx)

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    # --- Anfrage lesen -------------------------------------------------
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        keep = False
        try:
            try:
                head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10.0)
                if len(head) > 8192:
                    raise HTTPError(400)
                method, path, headers = self._parse(head)
                if method == "GET" and path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
                    keep = True
                    target = head.split(b" ", 2)[1].decode("latin-1")          # _parse schneidet die Abfrage ab; hier brauchen wir sie
                    await self._websocket(reader, writer, headers, ip, target.partition("?")[2][:200])
                    return
                body = b""
                if method == "POST":
                    n = int(headers.get("content-length", "0") or 0)
                    if n > MAX_BODY:
                        raise HTTPError(413)
                    body = await asyncio.wait_for(reader.readexactly(n), 10.0) if n else b""
                status, ctype, payload, extra = await self._route(method, path, headers, body, ip)
            except HTTPError as exc:
                status, ctype, payload, extra = exc.status, "text/plain; charset=utf-8", exc.text.encode(), exc.headers
            except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
                status, ctype, payload, extra = 400, "text/plain; charset=utf-8", b"Bad Request", {}
            hdrs = {"Content-Type": ctype, "Content-Length": str(len(payload)), "Connection": "close",
                    "Cache-Control": "no-store"}
            hdrs.update(SECURITY)
            hdrs.update(extra)
            out = "HTTP/1.1 %d %s\r\n" % (status, REASONS.get(status, "")) + \
                  "".join("%s: %s\r\n" % kv for kv in hdrs.items()) + "\r\n"
            writer.write(out.encode("latin-1") + payload)
            await writer.drain()
        except (ConnectionError, OSError):
            pass
        except Exception:
            log.exception("Web-Anfrage fehlgeschlagen")
        finally:
            if not keep:
                writer.close()

    @staticmethod
    def _parse(head: bytes) -> Tuple[str, str, Dict[str, str]]:
        lines = head.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) != 3 or not parts[2].startswith("HTTP/"):
            raise HTTPError(400)
        headers: Dict[str, str] = {}
        for line in lines[1:]:
            if not line:
                continue
            k, sep, v = line.partition(":")
            if not sep:
                raise HTTPError(400)
            headers[k.strip().lower()] = v.strip()
        path = parts[1].split("?", 1)[0]
        return parts[0].upper(), path, headers

    @staticmethod
    def _same_origin(headers: Dict[str, str]) -> bool:
        origin, host = headers.get("origin", ""), headers.get("host", "")
        if not origin or not host:
            return False
        return origin.split("://", 1)[-1].lower() == host.lower()

    # --- Routen --------------------------------------------------------
    async def _route(self, method: str, path: str, headers: Dict[str, str], body: bytes, ip: str):
        cfg = self.cfg
        html = "text/html; charset=utf-8"
        if method not in ("GET", "POST"):
            raise HTTPError(405)
        if method == "GET" and path in ("/", "/home.css", "/logo"):
            found = self._home(path)
            if found:
                return 200, found[0], found[1], {}
        if method == "GET" and path in ("/", "/terminal") and cfg.web_terminal:
            conf = homepage.settings(self.bbs.base_dir)
            embed = path == "/terminal" and conf["enabled"] and conf["embed_terminal"]
            return 200, html, self._page("terminal.html"), EMBEDDABLE if embed else {}
        if method == "GET" and path.startswith("/static/"):
            name = path[8:]
            if name in STATIC:
                return 200, STATIC[name] + "; charset=utf-8", self._page(name), {}
            raise HTTPError(404)
        if cfg.web_admin and (path == "/admin" or path.startswith("/api/")):
            user = await self._authenticate(headers, ip)
            if method == "GET" and path == "/admin":
                return 200, html, self._page("admin.html"), {}
            return await self._api(method, path, headers, body, user)
        raise HTTPError(404)

    def _home(self, path: str) -> Optional[Tuple[str, bytes]]:
        base = self.bbs.base_dir
        conf = homepage.settings(base)
        if not conf["enabled"]:
            return None
        design = conf["design"] or self.cfg.theme
        if path == "/":
            return "text/html; charset=utf-8", homepage.render(base, self.cfg, self.bbs.db, conf).encode("utf-8")
        if path == "/home.css":
            return "text/css; charset=utf-8", homepage.stylesheet(base, design).encode("utf-8")
        logo = homepage.look(base, design)["logo"]
        return (homepage.LOGO_TYPES[logo.suffix[1:]][0], logo.read_bytes()) if logo else None

    def _page(self, name: str) -> bytes:
        data = (WEB_DIR / name).read_bytes()
        if name.endswith(".html"):
            data = data.replace(b"{{BBS}}", self.cfg.bbs_name.replace("&", "&amp;").replace("<", "&lt;").encode())
        return data

    async def _authenticate(self, headers: Dict[str, str], ip: str) -> Dict[str, Any]:
        bbs = self.bbs
        challenge = {"WWW-Authenticate": 'Basic realm="Phosphor Admin", charset="UTF-8"'}
        if not (self.tls or _is_loopback(ip)):
            raise HTTPError(403, "The admin dashboard needs TLS (or a local connection / reverse proxy).")
        if bbs.guard.banned_now(ip):
            raise HTTPError(429, "Too many failed attempts.")
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("basic "):
            raise HTTPError(401, "Login required", challenge)
        try:
            name, _, pw = base64.b64decode(auth_header[6:], validate=True).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            raise HTTPError(401, "Login required", challenge)
        user = bbs.db.get_user_by_handle(name)
        loop = asyncio.get_running_loop()
        ok = await loop.run_in_executor(None, auth.verify_password, pw, user["pw_hash"] if user else auth.DUMMY_HASH)
        if user and ok and not user["locked"] and user["level"] >= 200:
            return user
        log.warning("Web-Admin-Fehlversuch von %s (Benutzer %r)", ip, name[:20])
        bbs.guard.fail(ip)
        raise HTTPError(401, "Login required", challenge)

    async def _api(self, method, path, headers, body, user):
        bbs = self.bbs
        js = "application/json; charset=utf-8"

        def reply(obj, status=200):
            return status, js, json.dumps(obj).encode(), {}

        if method == "GET" and path == "/api/status":
            return reply({
                "bbs": self.cfg.bbs_name, "uptime": int(time.time() - bbs.started), "stats": bbs.db.stats(),
                "nodes": [{"node": n, "user": x.user["handle"] if x.user else None, "ip": x.ip, "via": x.via,
                           "activity": x.activity, "since": int(x.since)} for n, x in sorted(bbs.nodes.items())],
                "plugins": sorted(bbs.plugins.loaded), "plugin_errors": bbs.plugins.errors})
        if method == "GET" and path == "/api/users":
            return reply([{"id": u["id"], "handle": u["handle"], "level": u["level"], "locked": bool(u["locked"]),
                           "last_login": u["last_login"], "calls": u["call_count"]}
                          for u in bbs.db.list_users()[:500]])
        if method != "POST":
            raise HTTPError(404)
        if not self._same_origin(headers) or "application/json" not in headers.get("content-type", ""):
            raise HTTPError(403, "Cross-site or non-JSON request refused.")
        try:
            data = json.loads(body.decode("utf-8") or "{}")
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            raise HTTPError(400, "Invalid JSON")
        me = user["handle"]
        if path == "/api/kick":
            sess = bbs.nodes.get(data.get("node"))
            if sess is None:
                raise HTTPError(404, "No such node")
            bbs.audit("web-admin %s kicked node %s" % (me, sess.node))
            sess.stream.writer.close()
            return reply({"ok": True})
        if path == "/api/broadcast":
            text = str(data.get("text", "")).strip()[:100]
            if not text:
                raise HTTPError(400, "Empty text")
            for sess in bbs.nodes.values():
                sess.notices.append("%s: %s" % (me, text))
            bbs.audit("web-admin %s broadcast: %s" % (me, text))
            return reply({"ok": True, "sent": len(bbs.nodes)})
        if path == "/api/lock":
            target = bbs.db.get_user(data.get("id")) if isinstance(data.get("id"), int) else None
            if target is None or target["id"] == user["id"]:
                raise HTTPError(400, "Invalid user")
            locked = 1 if data.get("locked") else 0
            bbs.db.update_user(target["id"], locked=locked)
            bbs.audit("web-admin %s %s user %s" % (me, "locked" if locked else "unlocked", target["handle"]))
            if locked:
                for sess in list(bbs.nodes.values()):
                    if sess.user and sess.user["id"] == target["id"]:
                        sess.stream.writer.close()
            return reply({"ok": True})
        raise HTTPError(404)

    # --- WebSocket -> BBS-Sitzung --------------------------------------
    async def _websocket(self, reader, writer, headers: Dict[str, str], ip: str, query: str = "") -> None:
        def refuse(status: int, text: str) -> None:
            writer.write(("HTTP/1.1 %d %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" % (
                status, REASONS.get(status, ""), len(text), text)).encode())

        if not self.cfg.web_terminal:
            return refuse(404, "Not Found") or writer.close()
        key = headers.get("sec-websocket-key", "")
        if headers.get("sec-websocket-version") != "13" or not key or not self._same_origin(headers):
            refuse(403, "Forbidden")
            writer.close()
            return
        accept = base64.b64encode(hashlib.sha1(key.encode() + WS_GUID).digest()).decode()
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
        await writer.drain()
        ws_in, ws_out = WSReader(), WSWriter(writer)
        preauth = None                                           # lokaler Login: einmaliges Ticket, nur von diesem Rechner
        ticket = (urllib.parse.parse_qs(query).get("ticket") or [""])[0]
        if ticket and self.bbs.config.local_login and _is_loopback(ip):
            preauth = localtickets.consume(self.bbs.base_dir, ticket)
            if preauth is None:
                log.warning("Web: lokales Ticket abgelehnt (%s)", ip)

        async def frames() -> None:
            message = bytearray()
            kind = 0
            try:
                while True:
                    opcode, fin, payload = await read_frame(reader)
                    if opcode == 0x8:
                        return
                    if opcode == 0x9:
                        ws_out.send_control(0xA, payload[:125])
                        continue
                    if opcode == 0xA:
                        continue
                    if opcode in (0x1, 0x2):
                        kind, message = opcode, bytearray(payload)
                    elif opcode == 0x0 and kind:
                        message += payload
                    else:
                        raise ValueError("bad opcode")
                    if len(message) > MAX_FRAME:
                        raise ValueError("message too large")
                    if not fin:
                        continue
                    if kind == 0x2:
                        ws_in.q.put_nowait(bytes(message))
                    else:
                        try:
                            ctl = json.loads(message.decode("utf-8"))
                            if ctl.get("t") == "resize":
                                ws_in.resize(int(ctl["cols"]), int(ctl["rows"]))
                        except (ValueError, KeyError, TypeError, AttributeError):
                            pass
                    kind = 0
            except (asyncio.IncompleteReadError, ConnectionError, OSError, ValueError):
                return
            finally:
                ws_in.q.put_nowait(None)

        async def pinger() -> None:
            while True:
                await asyncio.sleep(25)
                ws_out.send_control(0x9)

        ftask, ptask = asyncio.ensure_future(frames()), asyncio.ensure_future(pinger())
        try:
            await self.bbs.serve(ws_in, ws_out, via="web", secure=self.tls or _is_loopback(ip), telnet=False,
                                 term_mode="utf8", size=(80, 25), preauth_id=preauth, local=preauth is not None)
        finally:
            ptask.cancel()
            ftask.cancel()
            ws_out.close()
