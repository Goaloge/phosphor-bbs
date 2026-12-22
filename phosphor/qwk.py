"""QWK-Offline-Mail: Nachrichten als Paket (BBSID.QWK) herunterladen, Antworten als BBSID.REP hochladen.

Format (klassisches QWK): ZIP mit CONTROL.DAT und MESSAGES.DAT (128-Byte-Blöcke, Zeilenumbruch = 0xE3).
Konferenznummer = ID des Nachrichtenbereichs; Konferenz 0 ist die private Post des Benutzers.
Der Absender einer hochgeladenen Antwort ist immer der angemeldete Benutzer (kein Fälschen von Absendern).
"""
from __future__ import annotations

import io
import logging
import re
import struct
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .menus import action
from .terminal import esc

log = logging.getLogger("phosphor.qwk")
BLOCK = 128
NL = 0xE3
MAX_REP_BYTES = 2 * 1024 * 1024
MAX_REP_MESSAGES = 300
MAX_BODY_BYTES = 32 * 1024


def bbs_id(cfg) -> str:
    raw = cfg.qwk_id or re.sub(r"[^A-Za-z0-9]", "", cfg.bbs_name)[:8] or "PHOSPHOR"
    return re.sub(r"[^A-Z0-9]", "", raw.upper())[:8] or "PHOSPHOR"


def _field(text: str, width: int) -> bytes:
    return text.encode("cp437", "replace")[:width].ljust(width, b" ")


def _body_bytes(body: str) -> bytes:
    data = body.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").encode("cp437", "replace")
    data = data[:MAX_BODY_BYTES].replace(b"\n", bytes([NL]))
    pad = (-len(data)) % BLOCK
    return data + b" " * pad if data else b" " * BLOCK


def _header(number: int, status: str, ts: int, to: str, frm: str, subject: str, ref: int,
            blocks: int, conf: int) -> bytes:
    t = time.localtime(ts)
    head = (status.encode("ascii")[:1] + _field(str(number), 7) + _field(time.strftime("%m-%d-%y", t), 8)
            + _field(time.strftime("%H:%M", t), 5) + _field(to.upper(), 25) + _field(frm, 25)
            + _field(subject, 25) + b" " * 12 + _field(str(ref), 8) + _field(str(blocks), 6)
            + bytes([0xE1]) + struct.pack("<H", conf & 0xFFFF) + struct.pack("<H", number & 0xFFFF) + b" ")
    assert len(head) == BLOCK
    return head


def _long_lines(to: str, frm: str, subject: str) -> str:
    """QWKE: was nicht in die 25 Zeichen des Kopfes passt, steht in ganzer Länge am Anfang des Textes."""
    lines = "".join("%s: %s\n" % (k, v) for k, v in (("To", to), ("From", frm), ("Subject", subject)) if len(v) > 25)
    return lines + "\n" if lines else ""


def _apply_long_lines(msg: Dict[str, Any]) -> None:
    """QWKE-Zeilen einer Antwort übernehmen. Nur, wenn sie das gekürzte Kopffeld fortsetzen, sonst sind sie Text."""
    lines = msg["body"].split("\n")
    used = 0
    for line in lines:
        m = re.match(r"(To|Subject): (.+)$", line)
        if not m:
            break
        key, value = m.group(1).lower(), m.group(2).strip()
        if not msg[key] or not value.lower().startswith(msg[key].lower()):
            break
        msg[key] = value
        used += 1
    if used:
        msg["body"] = "\n".join(lines[used:]).lstrip("\n")


def selected_areas(db, user: Dict[str, Any]) -> List[Dict[str, Any]]:
    areas = db.areas(user["level"], user["id"])
    chosen = db.qwk_selection(user["id"])
    return [a for a in areas if chosen is None or a["id"] in chosen]


def build_packet(db, cfg, user: Dict[str, Any], mail: bool = True) -> Tuple[Optional[bytes], int, Dict[str, Any]]:
    """Gibt (ZIP-Bytes oder None, Anzahl Nachrichten, Zeiger zum Setzen nach erfolgreichem Download) zurück."""
    limit = max(1, cfg.qwk_max_messages)
    areas = selected_areas(db, user)
    out = io.BytesIO()
    out.write(b"Produced by Phosphor BBS".ljust(BLOCK, b" "))
    count = 0
    pointers: Dict[int, int] = {}
    mail_ids: List[int] = []
    # Private Post zuerst (Konferenz 0)
    for m in db.unread_mail_list(user["id"], limit) if mail else []:
        count += 1
        body = _body_bytes(_long_lines(user["handle"], m["from_handle"], m["subject"]) + m["body"])
        blocks = 1 + len(body) // BLOCK
        out.write(_header(count, "+", m["created"], user["handle"], m["from_handle"], m["subject"], 0, blocks, 0))
        out.write(body)
        mail_ids.append(m["id"])
    for a in areas:
        if count >= limit:
            break
        for m in db.unread_messages(user["id"], a["id"], limit - count):
            count += 1
            body = _body_bytes(_long_lines(m["to_name"] or "ALL", m["from_handle"], m["subject"]) + m["body"])
            blocks = 1 + len(body) // BLOCK
            out.write(_header(count, " ", m["created"], m["to_name"] or "ALL", m["from_handle"], m["subject"],
                              m["reply_to"] or 0, blocks, a["id"]))
            out.write(body)
            pointers[a["id"]] = max(pointers.get(a["id"], 0), m["id"])
    if count == 0:
        return None, 0, {}
    now = time.localtime()
    cd = [cfg.bbs_name, "Internet", "000-000-0000", "%s, Sysop" % cfg.sysop_name, "00000,%s" % bbs_id(cfg),
          time.strftime("%m-%d-%Y,%H:%M:%S", now), user["handle"].upper(), "", "0", str(count),
          str(len(areas))]                                         # Konferenzen minus 1 (Konferenz 0 zählt mit)
    cd += ["0", "MAIL"]
    for a in areas:
        cd += [str(a["id"]), re.sub(r"[^A-Za-z0-9_]", "", a["tag"])[:10] or "AREA%d" % a["id"]]
    cd += ["HELLO", "BBSNEWS", "GOODBYE"]
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("CONTROL.DAT", "\r\n".join(cd) + "\r\n")
        z.writestr("MESSAGES.DAT", out.getvalue())
        z.writestr("DOOR.ID", "DOOR = Phosphor\r\nVERSION = 1\r\nSYSTEM = Phosphor BBS\r\n")
        z.writestr("TOREADER.EXT", "".join("AREA %d a\r\n" % a["id"] for a in areas))
        z.writestr("HELLO", "Welcome to %s.\r\n" % cfg.bbs_name)
        z.writestr("BBSNEWS", "\r\n")
        z.writestr("GOODBYE", "Thanks for calling!\r\n")
    return zbuf.getvalue(), count, {"areas": pointers, "mail": mail_ids}


def commit_pointers(db, user_id: int, pointers: Dict[str, Any]) -> None:
    for area_id, last in pointers.get("areas", {}).items():
        db.set_lastread(user_id, area_id, last)
    for mid in pointers.get("mail", []):
        db.mark_mail_read(mid)


class RepError(Exception):
    pass


def parse_rep(data: bytes, expected_id: str) -> List[Dict[str, Any]]:
    """Liest eine REP-Datei (ZIP mit BBSID.MSG). Wirft RepError bei ungültigen Daten."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RepError("not a zip file")
    names = {i.filename.upper(): i for i in z.infolist() if not i.is_dir()}
    info = names.get(expected_id + ".MSG")
    if info is None:
        raise RepError("%s.MSG missing" % expected_id)
    if info.file_size > MAX_REP_BYTES:
        raise RepError("too large")
    with z.open(info) as fh:
        raw = fh.read(MAX_REP_BYTES + 1)
    if len(raw) > MAX_REP_BYTES or len(raw) < BLOCK:
        raise RepError("bad size")
    if not raw[:8].decode("cp437", "replace").strip().upper().startswith(expected_id[:8]):
        raise RepError("wrong BBS id")
    msgs = parse_blocks(raw, MAX_REP_MESSAGES)
    for m in msgs:
        _apply_long_lines(m)
    return msgs


def parse_blocks(raw: bytes, limit: int) -> List[Dict[str, Any]]:
    """Die 128-Byte-Blöcke nach dem Kopfblock (REP und MESSAGES.DAT)."""
    out, pos = [], BLOCK
    while pos + BLOCK <= len(raw) and len(out) < limit:
        h = raw[pos:pos + BLOCK]
        try:
            nblocks = int(h[116:122].decode("ascii").strip() or "0")
        except ValueError:
            raise RepError("bad block count at %d" % pos)
        if nblocks < 1 or pos + nblocks * BLOCK > len(raw):
            raise RepError("message exceeds file")
        text = raw[pos + BLOCK:pos + nblocks * BLOCK]
        pos += nblocks * BLOCK
        if h[122] != 0xE1 and h[122] != 0xE2:                       # gelöscht oder ungültig
            continue
        body = text.replace(bytes([NL]), b"\n").decode("cp437", "replace").rstrip(" \n\x00")
        out.append({
            "conf": struct.unpack("<H", h[123:125])[0],
            "to": h[21:46].decode("cp437", "replace").strip(),
            "from": h[46:71].decode("cp437", "replace").strip(),
            "subject": h[71:96].decode("cp437", "replace").strip(),
            "ref": int(re.sub(r"\D", "", h[108:116].decode("ascii", "replace")) or 0),
            "body": "".join(c for c in body if c == "\n" or c.isprintable()),
        })
    return out


def import_messages(db, user: Dict[str, Any], day: str, msgs: List[Dict[str, Any]],
                    remaining: Optional[int]) -> Tuple[int, List[str]]:
    """Legt hochgeladene Antworten an. Gibt (importiert, Fehlermeldungen) zurück."""
    done, problems = 0, []
    for n, m in enumerate(msgs, 1):
        if remaining is not None and done >= remaining:
            problems.append("#%d: daily message limit reached" % n)
            break
        subject = (m["subject"] or "(no subject)")[:60]
        if not m["body"].strip():
            problems.append("#%d: empty" % n)
            continue
        if m["conf"] == 0:
            target = db.get_user_by_handle(m["to"])
            if not target or target.get("system") or target["locked"]:
                problems.append("#%d: unknown user %s" % (n, m["to"][:20]))
                continue
            db.send_mail(user["id"], target["id"], subject, m["body"])
        else:
            area = next((a for a in db.areas(user["level"], user["id"]) if a["id"] == m["conf"]), None)
            if area is None or user["level"] < area["write_level"] or not db.acs_ok(
                    area.get("post_acs", ""), user["id"], user["level"]):
                problems.append("#%d: no write access to conference %d" % (n, m["conf"]))
                continue
            to = m["to"] if m["to"].upper() not in ("", "ALL") else None
            reply = m["ref"] if m["ref"] and (db.get_message(m["ref"]) or {}).get("area_id") == area["id"] else None
            try:
                db.post_message(area["id"], user["id"], subject, m["body"], reply_to=reply, to_name=to)
            except ValueError:
                problems.append("#%d: this board requires your real name (set it in your profile)" % n)
                continue
        db.add_usage(user["id"], day, msgs=1)
        done += 1
    return done, problems


# --- Menüaktionen ---------------------------------------------------------
@action("qwk_download")
async def qwk_download(s, arg: str) -> None:
    from . import files                                         # späte Importe: files lädt viel
    db, cfg = s.server.db, s.server.config
    s.activity = "qwk"
    data, count, pointers = build_packet(db, cfg, s.user)
    if data is None:
        return await s.say("qwk.nothing")
    name = bbs_id(cfg) + ".QWK"
    await s.say("qwk.ready", n=count, size=len(data) // 1024 + 1)
    with tempfile.TemporaryDirectory(dir=str(s.server.tmp_dir)) as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)
        sent = await files.send_files(s, [(name, path)])
    if sent:
        commit_pointers(db, s.user["id"], pointers)
        s.server.audit("%s downloaded QWK packet (%d messages)" % (s.user["handle"], count))
        await s.say("qwk.done", n=count)
    else:
        await s.say("qwk.kept")
    await s.pause()


@action("qwk_upload")
async def qwk_upload(s, arg: str) -> None:
    from . import files
    db, cfg = s.server.db, s.server.config
    s.activity = "qwk"
    proto = await files.choose_protocol(s, "up")
    if proto is None:
        return
    with tempfile.TemporaryDirectory(dir=str(s.server.tmp_dir)) as tmp:
        got, reason = await files._receive_into(s, proto, Path(tmp))
        rep = next((p for n, p in got if (n or p.name).upper().endswith(".REP")), None)
        if rep is None:
            await s.say("xfer.failed", why=esc(reason or "no .REP file"))
            return await s.pause()
        try:
            msgs = parse_rep(rep.read_bytes(), bbs_id(cfg))
        except RepError as exc:
            await s.say("qwk.badrep", why=esc(str(exc)))
            return await s.pause()
    done, problems = import_messages(db, s.user, s.day, msgs, s.msgs_remaining())
    for area_msg in problems[:10]:
        await s.term.send("|14%s|07\n" % esc(area_msg))
    await s.say("qwk.imported", n=done, bad=len(problems))
    if done:
        s.server.audit("%s uploaded QWK reply (%d messages)" % (s.user["handle"], done))
    await s.pause()


@action("qwk_areas")
async def qwk_areas(s, arg: str) -> None:
    db = s.server.db
    areas = db.areas(s.user["level"], s.user["id"])
    chosen = db.qwk_selection(s.user["id"])
    on = {a["id"] for a in areas} if chosen is None else set(chosen)
    while True:
        await s.head("head_scan", "qwk.areas.title", keep=True, clear=True)
        for n, a in enumerate(areas, 1):
            await s.term.send("|14%3d |%s%s|07 %s\n" % (n, "10[x]" if a["id"] in on else "08[ ]", "", esc(a["name"])))
        await s.say("qwk.areas.prompt", nl=False)
        text = (await s.term.read_line(6)).strip().upper()
        if not text:
            break
        if text == "A":
            on = {a["id"] for a in areas}
        elif text == "N":
            on = set()
        elif text.isdigit() and 1 <= int(text) <= len(areas):
            aid = areas[int(text) - 1]["id"]
            on ^= {aid}
    everything = {a["id"] for a in areas}
    db.set_qwk_selection(s.user["id"], [] if on == everything else (on or [0]))   # [0] = bewusst nichts
    await s.say("qwk.areas.saved")
