"""QWK-Netz zwischen BBSen.

Hub: die in `qwk_net_accounts` genannten Konten sind andere BBSen. Sie holen `ID.QWK` per FTP und laden `ID.REP`
hoch; der Absendername aus dem Paket bleibt als `Name@Konto` erhalten (so kann sich niemand als örtlicher Benutzer
ausgeben). Knoten: `config/qwknet.json` nennt die Hubs und welche Konferenz in welchen Bereich gehört; `poll` holt
und liefert. Private Post läuft nicht über das Netz.

{"hubs": [{"name": "Hub", "host": "example.org", "port": 2121, "tls": true, "verify": true, "user": "mynode",
           "password": "…", "id": "HUBID", "poll_minutes": 60, "areas": {"1": "general"}}]}
"""
from __future__ import annotations

import ftplib
import io
import json
import logging
import re
import socket
import ssl
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import levels, qwk

log = logging.getLogger("phosphor.qwknet")
BATCH = 200                                          # Nachrichten je REP-Paket
MAX_PACKET = 8 * 1024 * 1024
ORIGIN = "qwk:"


# --- Hub ------------------------------------------------------------------------------------------------
def is_node(cfg, user: Dict[str, Any]) -> bool:
    return user["handle"].lower() in {a.lower() for a in cfg.qwk_net_accounts}


def hub_packet(db, cfg, user: Dict[str, Any]):
    """Wie qwk.build_packet; für ein Netz-Konto ohne private Post."""
    return qwk.build_packet(db, cfg, user, mail=not is_node(cfg, user))


def hub_import(db, cfg, user: Dict[str, Any], data: bytes) -> Tuple[int, List[str]]:
    msgs = qwk.parse_rep(data, qwk.bbs_id(cfg))
    day = time.strftime("%Y-%m-%d")
    if not is_node(cfg, user):
        limit = 0 if user["level"] >= 200 else levels.pick(cfg, user["level"], "daily_messages")
        remaining = max(0, limit - db.usage(user["id"], day)["msgs"]) if limit else None
        return qwk.import_messages(db, user, day, msgs, remaining)
    areas = {a["id"]: a for a in db.areas(user["level"], user["id"])}
    done, problems = 0, []
    for n, m in enumerate(msgs, 1):
        area = areas.get(m["conf"])
        if area is None or user["level"] < area["write_level"] or not db.acs_ok(area.get("post_acs", ""), user["id"], user["level"]):
            problems.append("#%d: no write access to conference %d" % (n, m["conf"]))
            continue
        if not m["body"].strip():
            problems.append("#%d: empty" % n)
            continue
        author = "%s@%s" % (_name(m["from"]) or "unknown", user["handle"])
        to = _name(m["to"]) if m["to"].upper() not in ("", "ALL") else None
        db.post_message(area["id"], user["id"], (m["subject"] or "(no subject)")[:60], m["body"][:qwk.MAX_BODY_BYTES],
                        from_name=author, to_name=to)
        done += 1
    return done, problems


def _name(text: str) -> str:
    return "".join(c for c in text if c.isprintable() and c not in "@|").strip()[:25]


# --- Knoten ---------------------------------------------------------------------------------------------
class _ImplicitFTPS(ftplib.FTP_TLS):
    """ftplib kennt nur „AUTH TLS“; unser Server spricht TLS ab dem ersten Byte."""

    def connect(self, host="", port=0, timeout=-999, source_address=None):
        self.host, self.port = host, port
        if timeout != -999:
            self.timeout = timeout
        self.sock = self.context.wrap_socket(socket.create_connection((host, port), self.timeout), server_hostname=host)
        self.af = self.sock.family
        self.file = self.sock.makefile("r", encoding=self.encoding)
        self.welcome = self.getresp()
        return self.welcome

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        return self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session), size

    def storbinary(self, cmd, fp, blocksize=65536, callback=None, rest=None):
        """Wie ftplib, wartet aber höchstens kurz auf das TLS-Abschiedssignal: asyncio vor Python 3.11 schickt
        nach einem Upload keines zurück, ftplib bliebe dann hängen."""
        self.voidcmd("TYPE I")
        with self.transfercmd(cmd, rest) as conn:
            while True:
                buf = fp.read(blocksize)
                if not buf:
                    break
                conn.sendall(buf)
            conn.settimeout(2)
            try:
                conn.unwrap()
            except (OSError, ValueError):
                pass
        return self.voidresp()


def load(base: Path) -> List[Dict[str, Any]]:
    path = Path(base) / "config" / "qwknet.json"
    if not path.exists():
        return []
    try:
        hubs = json.loads(path.read_text(encoding="utf-8"))["hubs"]
        out = []
        for h in hubs:
            hid = re.sub(r"[^A-Z0-9]", "", str(h["id"]).upper())[:8]
            if not hid or not h["host"] or not h["user"]:
                raise ValueError("id, host und user sind nötig")
            out.append({"name": str(h.get("name") or hid), "id": hid, "host": str(h["host"]), "port": int(h.get("port", 21)),
                        "tls": bool(h.get("tls", True)), "verify": bool(h.get("verify", True)), "user": str(h["user"]),
                        "password": str(h.get("password", "")), "poll_minutes": int(h.get("poll_minutes", 0)),
                        "areas": {int(k): str(v) for k, v in (h.get("areas") or {}).items()}})
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.error("config/qwknet.json ist unbrauchbar: %s", exc)
        return []


def _connect(hub: Dict[str, Any]) -> ftplib.FTP:
    if hub["tls"]:
        ctx = ssl.create_default_context()
        if not hub["verify"]:                        # selbstsigniertes Zertifikat, nur auf ausdrücklichen Wunsch
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        ftp: ftplib.FTP = _ImplicitFTPS(context=ctx)
    elif hub["host"] in ("127.0.0.1", "localhost", "::1"):
        ftp = ftplib.FTP()
    else:
        raise ValueError("ohne TLS wird kein Passwort an einen fremden Rechner geschickt")
    ftp.connect(hub["host"], hub["port"], timeout=60)
    ftp.login(hub["user"], hub["password"])
    if hub["tls"]:
        ftp._prot_p = True                           # type: ignore[attr-defined]
    return ftp


def fetch(hub: Dict[str, Any]) -> Optional[bytes]:
    """Blockierend (im Executor aufrufen): das neue Paket oder None."""
    buf = io.BytesIO()

    def take(chunk: bytes) -> None:
        if buf.tell() + len(chunk) > MAX_PACKET:
            raise ValueError("Paket zu groß")
        buf.write(chunk)

    ftp = _connect(hub)
    try:
        try:
            ftp.retrbinary("RETR /qwk/%s.QWK" % hub["id"], take)
        except ftplib.error_perm as exc:
            if "No new messages" in str(exc):
                return None
            raise
        return buf.getvalue()
    finally:
        ftp.close()


def send(hub: Dict[str, Any], data: bytes) -> str:
    ftp = _connect(hub)
    try:
        return ftp.storbinary("STOR /qwk/%s.REP" % hub["id"], io.BytesIO(data))
    finally:
        ftp.close()


def parse_packet(data: bytes) -> List[Dict[str, Any]]:
    """MESSAGES.DAT eines QWK-Pakets; das Format ist dasselbe wie bei REP."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info = next((i for i in z.infolist() if i.filename.upper() == "MESSAGES.DAT"), None)
        if info is None or info.file_size > MAX_PACKET:
            raise qwk.RepError("MESSAGES.DAT fehlt oder ist zu groß")
        raw = z.read(info)
    return qwk.parse_blocks(raw, limit=10000)


def import_packet(db, owner: int, hub: Dict[str, Any], msgs: List[Dict[str, Any]]) -> Tuple[int, int]:
    """Nachrichten aus dem Netz in die zugeordneten Bereiche legen: (übernommen, ohne Zuordnung)."""
    done = skipped = 0
    for m in msgs:
        area = db.area_by_tag(hub["areas"].get(m["conf"], ""))
        if area is None or not m["body"].strip():
            skipped += 1
            continue
        to = _name(m["to"]) if m["to"].upper() not in ("", "ALL") else None
        author = m["from"] if "@" in m["from"] else "%s@%s" % (_name(m["from"]) or "unknown", hub["id"])
        db.post_message(area["id"], owner, (m["subject"] or "(no subject)")[:60], m["body"],
                        from_name="".join(c for c in author if c != "|")[:40], to_name=to,
                        origin=ORIGIN + hub["id"], net_status="")
        done += 1
    return done, skipped


def outgoing(db, cfg, hub: Dict[str, Any], after: int) -> Tuple[Optional[bytes], int, int]:
    """REP-Paket mit den örtlichen Beiträgen seit Nachricht `after`: (Paket, Anzahl, neue Marke)."""
    blocks = io.BytesIO()
    blocks.write(hub["id"].encode("ascii").ljust(qwk.BLOCK, b" "))
    count, mark = 0, after
    conf_of = {}
    for conf, tag in hub["areas"].items():
        area = db.area_by_tag(tag)
        if area:
            conf_of[area["id"]] = conf
    for m in db.messages_after(list(conf_of), after):
        if count >= BATCH:
            break
        mark = m["id"]
        if (m["origin"] or "").startswith(ORIGIN + hub["id"]):
            continue                                 # kam von diesem Hub
        count += 1
        body = qwk._body_bytes(m["body"])
        blocks.write(qwk._header(count, " ", m["created"], m["to_name"] or "ALL", m["from_handle"], m["subject"], 0,
                                 1 + len(body) // qwk.BLOCK, conf_of[m["area_id"]]))
        blocks.write(body)
    if not count:
        return None, 0, mark
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(hub["id"] + ".MSG", blocks.getvalue())
    return z.getvalue(), count, mark


async def poll(server, hub: Dict[str, Any]) -> str:
    """Einen Hub abfragen und beliefern."""
    import asyncio
    loop = asyncio.get_running_loop()
    db = server.db
    try:
        data = await loop.run_in_executor(None, fetch, hub)
        got, skipped = import_packet(db, db.network_user_id(), hub, parse_packet(data)) if data else (0, 0)
        key = "%s:sent" % hub["id"]
        stored = db.kv_get("qwknet", key)
        if stored is None:                           # erster Kontakt: nicht das ganze Archiv verschicken
            db.kv_set("qwknet", key, str(db.last_message_id()))
            stored = db.kv_get("qwknet", key)
        packet, count, mark = outgoing(db, server.config, hub, int(stored))
        if packet:
            await loop.run_in_executor(None, send, hub, packet)
        db.kv_set("qwknet", key, str(mark))
    except (OSError, EOFError, ValueError, ftplib.Error, zipfile.BadZipFile, qwk.RepError) as exc:
        log.warning("QWK-Netz %s: %s", hub["name"], exc)
        return "qwk %s: failed: %s" % (hub["name"], exc)
    server.audit("qwk net %s: %d received, %d skipped, %d sent" % (hub["name"], got, skipped, count))
    return "qwk %s: %d received, %d skipped, %d sent" % (hub["name"], got, skipped, count)
