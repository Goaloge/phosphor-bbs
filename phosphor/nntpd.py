"""NNTP-Gateway: Nachrichtenbereiche als Newsgruppen `bbs.<bereich>` für normale Newsreader.

Lesen, Überschriften (OVER), Posten und Anmeldung (AUTHINFO USER/PASS). Artikelnummer = Nachrichten-ID.
Die Anmeldung ist nur über TLS oder von dieser Maschine aus erlaubt (sonst liefen Passwörter im Klartext).
Der Absender eines gepostenen Artikels ist immer das angemeldete Konto, nie der From:-Header.
"""
from __future__ import annotations

import asyncio
import email.utils
import logging
import re
import ssl
import time
from email.parser import BytesParser
from email.policy import SMTP as SMTP_POLICY
from typing import Any, Dict, List, Optional, Tuple

from . import msgansi
from . import auth, levels

log = logging.getLogger("phosphor.nntp")
MAX_LINE = 4096
MAX_POST = 64 * 1024
IDLE = 600.0
MAX_PER_IP = 5
MAX_TOTAL = 40
MID_RE = re.compile(r"^<m(\d+)@[^<>\s]+>$")


def is_local(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1") or ip.startswith("::ffff:127.")


def clean_header(text: str, limit: int = 200) -> str:
    return "".join(c if c.isprintable() else " " for c in str(text)).replace("\\", "").strip()[:limit]


def group_name(tag: str) -> str:
    return "bbs." + re.sub(r"[^a-z0-9_\-]", "-", tag.lower())


def message_id(msg_id: int, domain: str) -> str:
    return "<m%d@%s>" % (msg_id, domain)


def render_article(db, domain: str, area: Dict[str, Any], m: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Gibt (Kopfzeilen, Textzeilen) zurück."""
    author = clean_header(m["from_handle"], 40).replace('"', "") or "unknown"
    local = re.sub(r"[^A-Za-z0-9._\-]", ".", author)
    refs = message_id(m["reply_to"], domain) if m["reply_to"] else ""
    body = msgansi.plain(m["body"]).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    headers = ["From: \"%s\" <%s@%s>" % (author, local, domain),
               "Subject: %s" % (clean_header(m["subject"], 120) or "(no subject)"),
               "Date: %s" % email.utils.formatdate(m["created"], localtime=False),
               "Message-ID: %s" % message_id(m["id"], domain),
               "Newsgroups: %s" % group_name(area["tag"]),
               "Path: %s!not-for-mail" % domain,
               "Content-Type: text/plain; charset=utf-8", "Content-Transfer-Encoding: 8bit"]
    if m.get("to_name"):
        headers.append("X-Phosphor-To: %s" % clean_header(m["to_name"], 40))
    if refs:
        headers.append("References: " + refs)
    return headers, body


class NntpServer:
    def __init__(self, bbs):
        self.bbs = bbs
        self.cfg = bbs.config
        self._server: Optional[asyncio.AbstractServer] = None
        self.tls = False
        self._per_ip: Dict[str, int] = {}
        self._total = 0

    async def start(self) -> None:
        ctx = None
        if self.cfg.nntp_tls:
            cert, key = self.bbs._path(self.cfg.tls_cert), self.bbs._path(self.cfg.tls_key)
            if not (cert.exists() and key.exists()):
                log.error("nntp_tls ist an, aber das Zertifikat fehlt (%s). NNTP bleibt aus.", cert)
                return
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(str(cert), str(key))
            self.tls = True
        self._server = await asyncio.start_server(self._handle, self.cfg.nntp_host, self.cfg.nntp_port, ssl=ctx)

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    async def _handle(self, reader, writer) -> None:
        peer = writer.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        if (self.bbs.guard.banned_now(ip) or self._per_ip.get(ip, 0) >= MAX_PER_IP or self._total >= MAX_TOTAL):
            writer.write(b"400 Service temporarily unavailable\r\n")
            writer.close()
            return
        self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        self._total += 1
        try:
            await _Conn(self, reader, writer, ip).run()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError, ValueError):
            pass
        except Exception:
            log.exception("NNTP-Sitzung")
        finally:
            self._per_ip[ip] -= 1
            self._total -= 1
            writer.close()


class _Conn:
    def __init__(self, srv: NntpServer, reader, writer, ip: str):
        self.srv, self.r, self.w, self.ip = srv, reader, writer, ip
        self.bbs, self.db, self.cfg = srv.bbs, srv.bbs.db, srv.cfg
        self.user: Optional[Dict[str, Any]] = None
        self.pending_user: Optional[str] = None
        self.group: Optional[Dict[str, Any]] = None
        self.ids: List[int] = []
        self.cur: Optional[int] = None
        self.secure = srv.tls or is_local(ip)
        self.encrypted = False

    # --- Hilfen ---
    def out(self, *lines: str) -> None:
        for l in lines:
            self.w.write(l.encode("utf-8", "replace") + b"\r\n")

    def multi(self, code: str, text: str, lines: List[str]) -> None:
        self.out("%s %s" % (code, text))
        for l in lines:
            self.out(("." + l) if l.startswith(".") else l)
        self.out(".")

    @property
    def level(self) -> int:
        return self.user["level"] if self.user else 0

    def can_browse(self) -> bool:
        return self.user is not None or self.cfg.nntp_anonymous

    def areas(self) -> List[Dict[str, Any]]:
        if not self.can_browse():
            return []
        return self.db.areas(self.level, self.user["id"] if self.user else 0)

    def area_by_group(self, name: str) -> Optional[Dict[str, Any]]:
        return next((a for a in self.areas() if group_name(a["tag"]) == name.lower()), None)

    def select(self, area: Dict[str, Any]) -> None:
        self.group = area
        self.ids = self.db.message_ids(area["id"])
        self.cur = self.ids[0] if self.ids else None

    async def line(self) -> Optional[str]:
        raw = await asyncio.wait_for(self.r.readline(), IDLE)
        if not raw:
            return None
        if len(raw) > MAX_LINE:
            raise asyncio.LimitOverrunError("line too long", len(raw))
        return raw.decode("utf-8", "replace").rstrip("\r\n")

    def locate(self, arg: str) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """Artikel nach Nummer, Message-ID oder aktuellem Artikel finden: (Bereich, Nachricht)."""
        mid = None
        if arg:
            m = MID_RE.match(arg)
            if m:
                mid = int(m.group(1))
            elif arg.isdigit() and self.group:
                mid = int(arg) if int(arg) in self.ids else None
            else:
                return None
        elif self.group and self.cur is not None:
            mid = self.cur
        if mid is None:
            return None
        msg = self.db.get_message(mid)
        if msg is None:
            return None
        area = next((a for a in self.areas() if a["id"] == msg["area_id"]), None)
        if area is None:
            return None
        return area, msg

    # --- Hauptschleife ---
    async def run(self) -> None:
        self.out("200 %s NNTP ready (posting allowed)" % self.cfg.bbs_name)
        await self.w.drain()
        while True:
            text = await self.line()
            if text is None:
                return
            cmd, _, arg = text.strip().partition(" ")
            cmd, arg = cmd.upper(), arg.strip()
            handler = getattr(self, "c_" + cmd, None)
            if handler is None:
                self.out("500 Unknown command")
            else:
                if await handler(arg) == "quit":
                    await self.w.drain()
                    return
            await self.w.drain()

    # --- Befehle ---
    async def c_QUIT(self, arg):
        self.out("205 Goodbye")
        return "quit"

    async def c_CAPABILITIES(self, arg):
        caps = ["VERSION 2", "IMPLEMENTATION Phosphor BBS", "READER", "POST", "OVER", "LIST ACTIVE NEWSGROUPS OVERVIEW.FMT"]
        from .lineserver import server_context
        if not (self.srv.tls or self.encrypted) and self.user is None and server_context(self.bbs):
            caps.append("STARTTLS")
        if self.secure and self.user is None:
            caps.append("AUTHINFO USER")
        self.multi("101", "Capability list:", caps)

    async def c_STARTTLS(self, arg):
        from .lineserver import server_context, upgrade_tls
        ctx = None if self.srv.tls or self.encrypted else server_context(self.bbs)
        if ctx is None or self.user is not None:
            return self.out("502 Command unavailable")
        self.out("382 Continue with TLS negotiation")
        await upgrade_tls(self.r, self.w, ctx)
        self.encrypted = self.secure = True
        self.pending_user = None

    async def c_MODE(self, arg):
        self.out("200 Reader mode, posting allowed")

    async def c_DATE(self, arg):
        self.out("111 " + time.strftime("%Y%m%d%H%M%S", time.gmtime()))

    async def c_HELP(self, arg):
        self.multi("100", "Help text follows", ["Standard NNTP reader commands; AUTHINFO USER/PASS to log in."])

    async def c_AUTHINFO(self, arg):
        sub, _, val = arg.partition(" ")
        sub = sub.upper()
        if not self.secure:
            return self.out("483 Encryption required: use NNTPS or connect locally")
        if self.user is not None:
            return self.out("502 Already authenticated")
        if sub in ("USER", "PASS") and not val:
            return self.out("501 Syntax error")
        if sub == "USER":
            self.pending_user = val.strip()[:40]
            return self.out("381 Password required")
        if sub == "PASS" and self.pending_user is not None:
            name, self.pending_user = self.pending_user, None
            user = self.db.get_user_by_handle(name)
            ok = await asyncio.get_running_loop().run_in_executor(
                None, auth.verify_password, val, user["pw_hash"] if user else auth.DUMMY_HASH)
            if self.bbs.guard.banned_now(self.ip):
                return self.out("481 Too many failed attempts")
            if user and ok and not user["locked"] and not user.get("system"):
                self.user = user
                return self.out("281 Authentication accepted")
            self.bbs.guard.fail(self.ip)
            log.warning("NNTP-Fehlversuch von %s (Benutzer %r)", self.ip, name[:20])
            return self.out("481 Authentication failed")
        self.out("482 Authentication commands issued out of sequence" if sub in ("USER", "PASS") else "501 Syntax error")

    async def c_LIST(self, arg):
        kind = arg.split(" ")[0].upper() or "ACTIVE"
        if kind == "OVERVIEW.FMT":
            return self.multi("215", "Order of fields", ["Subject:", "From:", "Date:", "Message-ID:", "References:",
                                                          ":bytes", ":lines"])
        if kind not in ("ACTIVE", "NEWSGROUPS"):
            return self.out("501 Unsupported LIST keyword")
        lines = []
        for a in self.areas():
            ids = self.db.message_ids(a["id"])
            if kind == "ACTIVE":
                lines.append("%s %d %d %s" % (group_name(a["tag"]), ids[-1] if ids else 0, ids[0] if ids else 1,
                                              "y" if self.user and self.level >= a["write_level"] and self.db.acs_ok(
                                                  a["post_acs"], self.user["id"], self.level) else "n"))
            else:
                lines.append("%s\t%s" % (group_name(a["tag"]), clean_header(a["name"] + " - " + a["description"], 100)))
        self.multi("215", "Information follows", lines)

    async def c_NEWGROUPS(self, arg):
        self.multi("231", "New newsgroups follow", [])

    async def c_GROUP(self, arg):
        area = self.area_by_group(arg)
        if area is None:
            return self.out("411 No such newsgroup")
        self.select(area)
        self.out("211 %d %d %d %s" % (len(self.ids), self.ids[0] if self.ids else 0, self.ids[-1] if self.ids else 0,
                                     group_name(area["tag"])))

    async def c_LISTGROUP(self, arg):
        name = arg.split(" ")[0]
        if name:
            area = self.area_by_group(name)
            if area is None:
                return self.out("411 No such newsgroup")
            self.select(area)
        elif self.group is None:
            return self.out("412 No newsgroup selected")
        self.multi("211", "%d %d %d %s list follows" % (len(self.ids), self.ids[0] if self.ids else 0,
                                                       self.ids[-1] if self.ids else 0, group_name(self.group["tag"])),
                   [str(i) for i in self.ids])

    async def _article(self, arg, what: str):
        found = self.locate(arg)
        if found is None:
            if not arg and self.group is None:
                return self.out("412 No newsgroup selected")
            return self.out("430 No such article" if arg else "420 Current article number is invalid")
        area, m = found
        if arg and not MID_RE.match(arg):
            self.cur = m["id"]
        number = m["id"] if (self.group and self.group["id"] == area["id"]) else 0
        headers, body = render_article(self.db, self.cfg.gateway_domain, area, m)
        mid = message_id(m["id"], self.cfg.gateway_domain)
        if what == "STAT":
            return self.out("223 %d %s" % (number, mid))
        code = {"ARTICLE": "220", "HEAD": "221", "BODY": "222"}[what]
        lines = headers + [""] + body if what == "ARTICLE" else headers if what == "HEAD" else body
        self.multi(code, "%d %s" % (number, mid), lines)

    async def c_ARTICLE(self, arg): await self._article(arg, "ARTICLE")
    async def c_HEAD(self, arg): await self._article(arg, "HEAD")
    async def c_BODY(self, arg): await self._article(arg, "BODY")
    async def c_STAT(self, arg): await self._article(arg, "STAT")

    async def _step(self, delta: int):
        if self.group is None:
            return self.out("412 No newsgroup selected")
        if self.cur is None or self.cur not in self.ids:
            return self.out("420 Current article number is invalid")
        i = self.ids.index(self.cur) + delta
        if not 0 <= i < len(self.ids):
            return self.out("421 No next article" if delta > 0 else "422 No previous article")
        self.cur = self.ids[i]
        self.out("223 %d %s" % (self.cur, message_id(self.cur, self.cfg.gateway_domain)))

    async def c_NEXT(self, arg): await self._step(1)
    async def c_LAST(self, arg): await self._step(-1)

    async def c_OVER(self, arg):
        if self.group is None and not MID_RE.match(arg or ""):
            return self.out("412 No newsgroup selected")
        if MID_RE.match(arg or ""):
            found = self.locate(arg)
            msgs = [found[1]] if found else []
        else:
            lo, hi = 0, 10 ** 9
            if arg:
                m = re.match(r"^(\d+)(-(\d*))?$", arg)
                if not m:
                    return self.out("501 Syntax error")
                lo = int(m.group(1))
                hi = lo if m.group(2) is None else (int(m.group(3)) if m.group(3) else 10 ** 9)
            else:
                if self.cur is None:
                    return self.out("420 Current article number is invalid")
                lo = hi = self.cur
            ids = [i for i in self.ids if lo <= i <= hi][:2000]
            msgs = [self.db.get_message(i) for i in ids]
            msgs = [m for m in msgs if m]
            if not msgs:
                return self.out("423 No articles in that range")
        lines = []
        for m in msgs:
            headers, body = render_article(self.db, self.cfg.gateway_domain, self.group or {"tag": "x"}, m)
            h = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in headers}
            lines.append("\t".join([str(m["id"]), h["subject"], h["from"], h["date"], h["message-id"],
                                    h.get("references", ""), str(sum(len(b) + 2 for b in body)), str(len(body))]))
        self.multi("224", "Overview information follows", lines)

    c_XOVER = c_OVER

    async def c_POST(self, arg):
        if self.user is None:
            return self.out("480 Authentication required")
        self.out("340 Send article to be posted")
        await self.w.drain()
        raw, size = [], 0
        while True:
            text = await self.line()
            if text is None:
                return "quit"
            if text == ".":
                break
            if text.startswith(".."):
                text = text[1:]
            size += len(text) + 2
            if size <= MAX_POST:
                raw.append(text)
        if size > MAX_POST:
            return self.out("441 Posting failed: article too large")
        self.out(await self._store_post("\r\n".join(raw).encode("utf-8", "surrogateescape")))

    async def _store_post(self, data: bytes) -> str:
        db, user, cfg = self.db, self.user, self.cfg
        msg = BytesParser(policy=SMTP_POLICY).parsebytes(data)
        groups = [g.strip().lower() for g in str(msg.get("Newsgroups", "")).split(",") if g.strip()]
        area = next((a for g in groups for a in [self.area_by_group(g)] if a), None)
        if area is None:
            return "441 Posting failed: no valid newsgroup"
        if user["level"] < area["write_level"] or not db.acs_ok(area["post_acs"], user["id"], user["level"]):
            return "440 Posting not permitted in this group"
        day = time.strftime("%Y-%m-%d")
        limit = 0 if user["level"] >= 200 else levels.pick(cfg, user["level"], "daily_messages")
        if limit and db.usage(user["id"], day)["msgs"] >= limit:
            return "441 Posting failed: daily message limit reached"
        subject = clean_header(str(msg.get("Subject", "")), 60) or "(no subject)"
        try:
            part = msg.get_body(preferencelist=("plain",))
            body = part.get_content() if part is not None else ""
        except (LookupError, ValueError, KeyError):
            body = data.split(b"\r\n\r\n", 1)[-1].decode("utf-8", "replace")
        body = "".join(c for c in body.replace("\r\n", "\n").replace("\r", "\n") if c == "\n" or c == "\t" or c.isprintable())
        body = body.strip("\n")
        if not body.strip():
            return "441 Posting failed: empty article"
        reply = None
        refs = str(msg.get("References", "")).split()
        if refs:
            m = MID_RE.match(refs[-1])
            parent = db.get_message(int(m.group(1))) if m else None
            if parent and parent["area_id"] == area["id"]:
                reply = parent["id"]
        try:
            mid = db.post_message(area["id"], user["id"], subject, body[:MAX_POST], reply_to=reply)
        except ValueError:
            return "441 Posting failed: this board requires your real name (set it in your profile)"
        db.add_usage(user["id"], day, msgs=1)
        self.bbs.audit("%s posted via NNTP to %s (message %d)" % (user["handle"], area["tag"], mid))
        await self.bbs.plugins.emit("message_posted", session=None, area=area, message_id=mid, subject=subject)
        return "240 Article received OK"
