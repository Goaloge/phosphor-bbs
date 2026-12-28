"""POP3-Server: die private Post mit einem Mailprogramm abholen.

Gelöscht (DELE) wird erst beim sauberen QUIT; abgeholte Nachrichten gelten dann als gelesen. Anmeldung mit dem
BBS-Konto, nur über TLS oder von dieser Maschine aus.
"""
from __future__ import annotations

import email.utils
from email.header import Header
from typing import Any, Dict, List

from . import msgansi
from .lineserver import LineServer, read_line, server_context, upgrade_tls
from .nntpd import clean_header

MAX_MAILS = 500


def _encode(text: str) -> str:
    return text if text.isascii() else Header(text, "utf-8").encode(linesep="\r\n")


def render_mail(domain: str, user: Dict[str, Any], m: Dict[str, Any]) -> bytes:
    def address(name: str) -> str:
        local = "".join(c if c.isascii() and (c.isalnum() or c in "._-") else "." for c in name) or "unknown"
        return "%s <%s@%s>" % (_encode(clean_header(name, 40).replace('"', "").replace("<", "").replace(">", "")), local, domain)

    lines = ["From: " + address(m["from_handle"]), "To: " + address(user["handle"]),
             "Subject: " + _encode(clean_header(m["subject"], 120) or "(no subject)"),
             "Date: " + email.utils.formatdate(m["created"], localtime=False),
             "Message-ID: <p%d@%s>" % (m["id"], domain), "MIME-Version: 1.0",
             "Content-Type: text/plain; charset=utf-8", "Content-Transfer-Encoding: 8bit", ""]
    lines += msgansi.plain(m["body"]).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8", "replace")


class Pop3Server(LineServer):
    name = "POP3"
    busy = b"-ERR try again later\r\n"

    async def session(self, reader, writer, ip: str) -> None:
        db = self.bbs.db

        def out(*lines: str) -> None:
            writer.write("".join(l + "\r\n" for l in lines).encode("utf-8"))

        def multi(data: bytes) -> None:
            for line in data.split(b"\r\n")[:-1]:
                writer.write((b"." if line.startswith(b".") else b"") + line + b"\r\n")
            out(".")

        starttls = None if self.ssl else server_context(self.bbs)
        encrypted = False
        out("+OK %s POP3 ready" % clean_header(self.cfg.bbs_name, 40))
        name, user, box, deleted, seen = "", None, [], set(), set()
        while True:
            await writer.drain()
            text = await read_line(reader)
            if text is None:
                return
            cmd, _, arg = text.partition(" ")
            cmd = cmd.upper()
            if cmd == "QUIT":
                if user:
                    for i in seen - deleted:
                        db.mark_mail_read(box[i]["id"])
                    for i in deleted:
                        db.delete_mail(box[i]["id"], user["id"])
                out("+OK bye")
                await writer.drain()
                return
            if cmd == "STLS":
                if user or encrypted or not starttls:
                    out("-ERR not possible")
                    continue
                out("+OK begin TLS")
                await upgrade_tls(reader, writer, starttls)
                encrypted, name = True, ""
            elif cmd == "CAPA":
                secure = encrypted or self.secure(ip)
                out("+OK", *(["USER"] if secure else []), *(["STLS"] if starttls and not encrypted else []),
                    "TOP", "UIDL", ".")
            elif cmd == "NOOP":
                out("+OK")
            elif user is None:
                if cmd not in ("USER", "PASS"):
                    out("-ERR log in first")
                elif not (encrypted or self.secure(ip)):
                    out("-ERR encryption required: use TLS or connect locally")
                elif cmd == "USER":
                    name = arg.strip()
                    out("+OK")
                else:
                    user, name = (await self.login(name, arg, ip) if name else None), ""
                    if user is None:
                        out("-ERR authentication failed")
                        continue
                    rows = db.inbox(user["id"])[:MAX_MAILS]
                    for row in sorted(rows, key=lambda r: r["id"]):
                        m = db.get_mail(row["id"], user["id"])
                        if m:
                            box.append({"id": m["id"], "data": render_mail(self.cfg.gateway_domain, user, m)})
                    out("+OK %d messages" % len(box))
            else:
                self._command(cmd, arg.split(), box, deleted, seen, out, multi)

    def _command(self, cmd: str, args: List[str], box, deleted, seen, out, multi) -> None:
        live = [i for i in range(len(box)) if i not in deleted]
        if cmd == "STAT":
            return out("+OK %d %d" % (len(live), sum(len(box[i]["data"]) for i in live)))
        if cmd == "RSET":
            deleted.clear()
            return out("+OK")
        if cmd in ("LIST", "UIDL"):
            def item(i: int) -> str:
                return "%d %s" % (i + 1, len(box[i]["data"]) if cmd == "LIST" else "m%d" % box[i]["id"])
            if not args:
                return out("+OK", *[item(i) for i in live], ".")
        if cmd not in ("LIST", "UIDL", "RETR", "TOP", "DELE"):
            return out("-ERR unknown command")
        if not args or not args[0].isdigit() or int(args[0]) - 1 not in live:
            return out("-ERR no such message")
        i = int(args[0]) - 1
        if cmd in ("LIST", "UIDL"):
            out("+OK " + item(i))
        elif cmd == "DELE":
            deleted.add(i)
            out("+OK")
        elif cmd == "RETR":
            seen.add(i)
            out("+OK")
            multi(box[i]["data"])
        else:
            if len(args) < 2 or not args[1].isdigit():
                return out("-ERR syntax")
            head, _, body = box[i]["data"].partition(b"\r\n\r\n")
            lines = body.split(b"\r\n")[:-1][:int(args[1])]
            out("+OK")
            multi(head + b"\r\n\r\n" + b"".join(l + b"\r\n" for l in lines))
