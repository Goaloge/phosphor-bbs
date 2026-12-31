"""E-Mail-Gateway: SMTP-Empfang in die private Post und optionaler Versand über ein Relay.

Empfang: Mails an `handle@<gateway_domain>` (Leerzeichen im Handle als Punkt oder Unterstrich) landen in der
privaten Post des Benutzers. Es werden nur Empfänger dieser Domain angenommen (kein offenes Relay), Größe und
Rate sind begrenzt. Der Server spricht kein STARTTLS - für Betrieb im Internet gehört ein MTA oder ein
TLS-Proxy davor, der die Mail weiterreicht.

Versand: Benutzer ab `email_level` können über ein konfiguriertes SMTP-Relay (`relay_host`) E-Mails schicken,
höchstens `email_daily` pro Tag. Der Absender ist immer `relay_from`; Antworten gehen an handle@gateway_domain.
"""
from __future__ import annotations

import asyncio
import email.utils
import logging
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.parser import BytesParser
from email.policy import SMTP as SMTP_POLICY
from typing import Any, Dict, List, Optional

from .menus import action
from .terminal import esc

log = logging.getLogger("phosphor.smtp")
ADDR_RE = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,253}\.[A-Za-z]{2,24}")
MAX_RCPT = 5
MAX_PER_IP_HOUR = 20
MAX_INBOX = 500
IDLE = 120.0


def mailbox_address(handle: str, domain: str) -> str:
    return "%s@%s" % (re.sub(r"[^A-Za-z0-9_\-.]", ".", handle.replace(" ", ".")).lower(), domain)


def find_user(db, local: str) -> Optional[Dict[str, Any]]:
    local = local.strip().lower()
    for cand in (local, local.replace(".", " "), local.replace("_", " ")):
        user = db.get_user_by_handle(cand)
        if user and not user["locked"] and not user.get("system"):
            return user
    return None


def text_of(msg) -> str:
    """Lesbarer Text aus einer Mail: text/plain, sonst HTML ohne Tags; nur druckbare Zeichen."""
    body = ""
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            body = part.get_content()
            if part.get_content_type() == "text/html":
                body = re.sub(r"(?is)<(script|style).*?</\1>", "", body)
                body = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", body)
                body = re.sub(r"<[^>]+>", "", body)
    except (LookupError, ValueError, KeyError):
        body = ""
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(c for c in body if c in "\n\t" or c.isprintable()).strip("\n")


class SmtpServer:
    def __init__(self, bbs):
        self.bbs, self.cfg = bbs, bbs.config
        self._server: Optional[asyncio.AbstractServer] = None
        self._recent: Dict[str, List[float]] = {}

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self.cfg.smtp_host, self.cfg.smtp_port)

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    def rate_ok(self, ip: str) -> bool:
        now = time.time()
        recent = [t for t in self._recent.get(ip, []) if now - t < 3600]
        self._recent[ip] = recent
        return len(recent) < MAX_PER_IP_HOUR

    async def _handle(self, reader, writer) -> None:
        peer = writer.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        try:
            if self.bbs.guard.banned_now(ip):
                writer.write(b"554 Access denied\r\n")
                await writer.drain()
                return
            await self._session(reader, writer, ip)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError, ValueError):
            pass
        except Exception:
            log.exception("SMTP-Sitzung")
        finally:
            writer.close()

    async def _session(self, reader, writer, ip: str) -> None:
        cfg, db = self.cfg, self.bbs.db
        domain = cfg.gateway_domain.lower()

        def out(text: str) -> None:
            writer.write(text.encode("ascii", "replace") + b"\r\n")

        async def readline() -> Optional[str]:
            raw = await asyncio.wait_for(reader.readline(), IDLE)
            return raw.decode("utf-8", "replace").rstrip("\r\n") if raw else None

        out("220 %s ESMTP Phosphor" % domain)
        sender, rcpts, bad = None, [], 0
        while True:
            await writer.drain()
            line = await readline()
            if line is None:
                return
            verb, _, rest = line.strip().partition(" ")
            verb = verb.upper()
            if verb in ("HELO", "EHLO"):
                out("250-%s" % domain if verb == "EHLO" else "250 %s" % domain)
                if verb == "EHLO":
                    out("250-SIZE %d" % (cfg.smtp_max_kb * 1024))
                    out("250 8BITMIME")
                sender, rcpts = None, []
            elif verb == "MAIL":
                m = re.match(r"(?i)^FROM:\s*<([^<>]{0,256})>(.*)$", rest)
                if not m:
                    out("501 Syntax: MAIL FROM:<address>")
                    continue
                size = re.search(r"(?i)\bSIZE=(\d+)", m.group(2))
                if size and int(size.group(1)) > cfg.smtp_max_kb * 1024:
                    out("552 Message too large")
                    continue
                sender, rcpts = m.group(1), []
                out("250 OK")
            elif verb == "RCPT":
                m = re.match(r"(?i)^TO:\s*<([^<>]{1,256})>", rest)
                if sender is None:
                    out("503 Need MAIL first")
                elif not m:
                    out("501 Syntax: RCPT TO:<address>")
                elif len(rcpts) >= MAX_RCPT:
                    out("452 Too many recipients")
                else:
                    local, _, dom = m.group(1).rpartition("@")
                    user = find_user(db, local) if dom.lower() == domain else None
                    if user is None:
                        bad += 1
                        out("550 No such user here")
                        if bad >= 5:
                            out("421 Too many invalid recipients")
                            return
                    elif db.unread_mail(user["id"]) >= MAX_INBOX:
                        out("452 Mailbox full")
                    else:
                        rcpts.append(user)
                        out("250 OK")
            elif verb == "DATA":
                if not rcpts:
                    out("503 Need RCPT first")
                    continue
                if not self.rate_ok(ip):
                    out("451 Too many messages from your address, try later")
                    continue
                out("354 End data with <CR><LF>.<CR><LF>")
                await writer.drain()
                data, size, too_big = [], 0, False
                while True:
                    text = await readline()
                    if text is None:
                        return
                    if text == ".":
                        break
                    if text.startswith(".."):
                        text = text[1:]
                    size += len(text) + 2
                    if size > cfg.smtp_max_kb * 1024:
                        too_big = True
                    elif not too_big:
                        data.append(text)
                if too_big:
                    out("552 Message too large")
                else:
                    self._recent.setdefault(ip, []).append(time.time())
                    self.deliver(ip, sender or "", rcpts, "\r\n".join(data).encode("utf-8", "surrogateescape"))
                    out("250 OK queued")
                sender, rcpts = None, []
            elif verb == "RSET":
                sender, rcpts = None, []
                out("250 OK")
            elif verb == "NOOP":
                out("250 OK")
            elif verb == "QUIT":
                out("221 Bye")
                await writer.drain()
                return
            elif verb in ("VRFY", "EXPN"):
                out("252 Cannot verify")
            else:
                out("500 Command not recognized")

    def deliver(self, ip: str, sender: str, rcpts: List[Dict[str, Any]], data: bytes) -> None:
        db = self.bbs.db
        msg = BytesParser(policy=SMTP_POLICY).parsebytes(data)
        subject = "".join(c for c in str(msg.get("Subject", "")) if c.isprintable()).strip()[:60] or "(no subject)"
        name, addr = email.utils.parseaddr(str(msg.get("From", "")) or sender)
        who = ("%s <%s>" % (name, addr) if name else addr or sender or "unknown")
        who = "".join(c for c in who if c.isprintable())[:60]
        body = text_of(msg)[:32 * 1024] or "(empty message)"
        for user in rcpts:
            db.send_mail(db.network_user_id(), user["id"], subject, body, from_name=who, origin="smtp:" + ip)
        self.bbs.audit("smtp: mail from %s delivered to %s" % (who, ", ".join(u["handle"] for u in rcpts)))


# --- Versand über Relay ---------------------------------------------------------
def send_via_relay(cfg, to_addr: str, subject: str, body: str, reply_to: str, sender_name: str, bare: bool = False) -> None:
    """`bare`: Mail der BBS selbst (z. B. Bestätigungscode): Absender ist die Box, keine „via“-Zeile und keine Fußzeile."""
    # Gateway-Domain für EHLO und Message-ID: smtplib würde sonst socket.getfqdn() fragen, und das kann bei kaputter
    # Namensauflösung 30 Sekunden hängen. Ungültige Werte werden durch "localhost" ersetzt.
    domain = cfg.gateway_domain if re.fullmatch(r"[A-Za-z0-9.-]{1,253}", cfg.gateway_domain or "") else "localhost"
    msg = EmailMessage()
    msg["From"] = email.utils.formataddr((cfg.bbs_name if bare else sender_name + " via " + cfg.bbs_name, cfg.relay_from))
    msg["To"] = to_addr
    msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=domain)
    msg.set_content(body if bare else body + "\n\n--\nSent from %s" % cfg.bbs_name)
    with smtplib.SMTP(cfg.relay_host, cfg.relay_port, timeout=30, local_hostname=domain) as smtp:
        if cfg.relay_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if cfg.relay_user:
            smtp.login(cfg.relay_user, cfg.relay_password)
        smtp.send_message(msg)


@action("email_send")
async def email_send(s, arg: str) -> None:
    from . import messages
    cfg, db = s.server.config, s.server.db
    if not cfg.relay_host or not cfg.relay_from:
        return await s.say("email.off")
    if s.level < cfg.email_level:
        return await s.say("msg.noaccess")
    day = time.strftime("%Y-%m-%d")
    key = "u%d:%s" % (s.user["id"], day)
    used = int(db.kv_get("email", key) or 0)
    if s.level < 200 and used >= cfg.email_daily:
        return await s.say("email.limit", n=cfg.email_daily)
    if await messages._msg_limit_hit(s):
        return
    to_addr = (await s.prompt("email.to", 80)).strip()
    if not to_addr:
        return
    if not ADDR_RE.fullmatch(to_addr):
        return await s.say("email.badaddr")
    subject = "".join(c for c in (await s.prompt("msg.subject", 70)) if c.isprintable()).strip()
    if not subject:
        return await s.say("msg.cancelled")
    body = await messages.edit_text(s, subject, where=to_addr)
    if not body:
        return await s.say("msg.cancelled")
    await s.say("email.sending")
    try:
        await asyncio.get_running_loop().run_in_executor(
            None, send_via_relay, cfg, to_addr, subject, body, mailbox_address(s.user["handle"], cfg.gateway_domain),
            s.user["handle"])
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("E-Mail-Versand fehlgeschlagen: %s", exc)
        return await s.say("email.failed")
    db.kv_set("email", key, str(used + 1))
    db.add_usage(s.user["id"], s.day, msgs=1)
    s.server.audit("%s sent e-mail to %s" % (s.user["handle"], to_addr))
    await s.say("email.sent")
    await s.pause()
