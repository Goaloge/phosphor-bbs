"""Nachrichtenbereiche, private Post, One-Liner und der Zeileneditor."""
from __future__ import annotations

from .db import real_name_of
from .profile import format_time
from . import choice, msgansi, msgart

import asyncio
import random

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from . import fsedit, listview, points, tree
from .menus import action
from .telnet import Disconnected
from .terminal import clean_text, esc

MAX_LINES = 150
QUICK_LIMIT = 200
MAX_BODY = 8000
LINE_LEN = 76


def _ts(t: int) -> str:
    return format_time(t)


def _col(text: Any, width: int) -> str:
    """Spalte fester Breite, mit geschützten |-Zeichen."""
    return esc(str(text)[:width].ljust(width))


TAGLINE_WIDTH, TAGLINE_MAX = 70, 2000


def load_taglines(base_dir, lang: str = "") -> List[str]:
    """Sprüche aus `config/taglines.<Sprache>.txt`, sonst aus `config/taglines.txt` (für alle Sprachen ohne eigene Liste).
    Einer pro Zeile, `#` beginnt einen Kommentar. Fehlen beide Dateien: keine."""
    if lang.isalpha():
        own = _read_taglines(base_dir / "config" / ("taglines.%s.txt" % lang))
        if own:
            return own
    return _read_taglines(base_dir / "config" / "taglines.txt")


def _read_taglines(path) -> List[str]:
    try:
        with open(path, "rb") as fh:
            text = fh.read(256 * 1024).decode("utf-8", "replace")
    except OSError:
        return []
    lines = (clean_text(l)[:TAGLINE_WIDTH] for l in text.splitlines() if not l.lstrip().startswith("#"))
    return [l for l in lines if l][:TAGLINE_MAX]


def _extras(s) -> str:
    """Was unter eine eigene Nachricht kommt: Signatur und, wenn eingeschaltet, eine zufällige Tagline."""
    body = _signature(s)
    user = s.server.db.get_user(s.user["id"])
    lines = load_taglines(s.server.base_dir, s.lang) if user and user["tagline"] else []
    return body + ("\n\n... " + random.choice(lines) if lines else "")


def _signature(s) -> str:
    """Auto-Signatur des Benutzers zum Anhängen an Nachrichten und Post (leer, wenn keine oder abgeschaltet)."""
    if s.server.config.signature_lines <= 0:
        return ""
    user = s.server.db.get_user(s.user["id"])
    sig = (user["signature"] if user else "").strip("\n")
    return "\n\n-- \n" + sig if sig else ""


def wrap_lines(lines: List[str], width: int) -> List[str]:
    """Zu lange Zeilen an Wortgrenzen umbrechen. Passende Zeilen (auch ASCII-Bilder) bleiben unverändert;
    Zitate behalten ihr Zeichen am Anfang jeder Fortsetzung."""
    out: List[str] = []
    for line in lines:
        line = line.rstrip("\r")
        if len(line) <= width:
            out.append(line)
            continue
        quote = re.match(r"^ ?[^\s>]{0,4}> ?", line)
        prefix = quote.group(0) if quote and len(quote.group(0)) < width // 2 else ""
        rest = line[len(prefix):]
        room = width - len(prefix)
        while len(rest) > room:
            cut = rest.rfind(" ", 0, room + 1)
            if cut <= len(rest) - len(rest.lstrip(" ")):          # kein Wortende in Reichweite: hart trennen
                cut = room
            out.append(prefix + rest[:cut].rstrip())
            rest = rest[cut:].lstrip(" ")
        if rest:
            out.append(prefix + rest)
    return out


async def _drop_more(s) -> None:
    """Die Weiter-Zeile wieder entfernen, damit Text und Bilder ohne Lücke weiterlaufen (ohne ANSI: neue Zeile)."""
    await s.term.send("|07\r\x1b[K" if s.term.ansi else "|07\n")


async def _paged(s, lines: List[str], limit: int) -> bool:
    """Gibt Zeilen seitenweise aus. False = Benutzer hat mit Q abgebrochen."""
    count = 0
    rows = wrap_lines(lines, max(20, s.term.width - 1))
    for n, line in enumerate(rows, 1):
        await s.term.send("|07" + esc(line) + "\n")     # „weiter“ ist dunkelgrau: Farbe je Zeile neu setzen
        count += 1
        if count >= limit and n < len(rows):                  # nach der letzten Zeile keine Pause
            count = 0
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await _drop_more(s)
            if key.upper() == "Q":
                return False
    return True


async def _body(s, body: str, limit: int) -> None:
    """Nachrichtentext ausgeben; ANSI-Bilder als fertige Zeilen ohne Umbruch, ohne ANSI-Terminal als reiner Text."""
    if not (s.term.ansi and msgansi.is_art(body)):
        await _paged(s, msgansi.plain(body).split("\n"), limit)
        return
    rows = msgansi.render(body)
    for n, row in enumerate(rows, 1):
        await s.term.send(row + "\n")
        if n % limit == 0 and n < len(rows):
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await _drop_more(s)
            if key.upper() == "Q":
                return


async def _msg_limit_hit(s) -> bool:
    left = s.msgs_remaining()
    if left is not None and left <= 0:
        await s.say("limits.msgs.over")
        return True
    return False


# --- Zeileneditor --------------------------------------------------------
async def edit_text(s, subject: str = "", reply: Optional[Dict[str, Any]] = None,
                    private: bool = False, where: str = "") -> Optional[str]:
    """Nachrichtentext erfassen: Vollbild-Editor, sonst der Zeileneditor (/S speichern, /A abbrechen, /L zeigen, /D n löschen)."""
    original = msgansi.plain(reply["body"]) if reply else None
    db, uid = s.server.db, s.user["id"]
    old = await _offer_draft(s, private)
    initial = old["body"] if old else ""
    if reply and not old and fsedit.usable(s):          # Vollbild-Editor: das Zitat steht schon im Text, wie bei E-Mail
        block = quote_block(s, reply, min(LINE_LEN, s.term.width - 1))
        if block:
            initial, original = "\n".join(block) + "\n", None       # Zitat, Leerzeile, darunter schreibt man
    state = {"id": old["id"] if old else None, "parked": False}

    def keep(text: str) -> None:
        if text.strip():
            state["id"] = db.save_draft(uid, subject, text[:MAX_BODY], private, state["id"])

    def park(text: str) -> None:                 # bewusst „als Entwurf speichern“
        keep(text)
        state["parked"] = True

    if fsedit.usable(s):
        body = await fsedit.edit(s, subject, original, MAX_LINES, MAX_BODY, LINE_LEN, initial, keep, park, where)
    else:
        lines: List[str] = initial.split("\n")[:MAX_LINES] if initial else []
        try:
            body = await _line_editor(s, original, lines, park, reply)
        except (Disconnected, asyncio.CancelledError):
            keep("\n".join(lines))
            raise
    if state["parked"]:
        await s.say("draft.saved", n=db.MAX_DRAFTS)
    elif old:                                # übernommen und bewusst gespeichert oder verworfen: erledigt
        db.delete_draft(uid, old["id"])
    return body


async def _offer_draft(s, private: bool) -> Optional[Dict[str, Any]]:
    """Einen passenden Entwurf anbieten; privater Text nie für ein öffentliches Brett."""
    found = [d for d in s.server.db.drafts(s.user["id"]) if private or not d["private"]]
    if not found:
        return None
    if len(found) == 1:
        return found[0] if await s.confirm("draft.offer", default=False, subject=esc(found[0]["subject"])) else None
    await s.say("draft.list")
    for n, d in enumerate(found, 1):
        await s.term.send("|11%3d |15%s |08%s|07\n" % (n, esc((d["subject"] or "-")[:50]), _ts(d["saved"])))
    raw = (await s.prompt("draft.pick", 2)).strip()
    return found[int(raw) - 1] if raw.isdigit() and 1 <= int(raw) <= len(found) else None


async def _line_editor(s, original: Optional[str], lines: List[str], park=None, reply: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Zeileneditor; arbeitet direkt auf `lines`, damit der Stand bei einem Abbruch greifbar bleibt."""
    if not lines and original and await s.confirm("msg.quote"):
        lines += [x[:LINE_LEN] for x in quote_block(s, reply, LINE_LEN)] if reply else ["> " + line[:LINE_LEN - 2] for line in original.split("\n")[:8]]
    await s.say("edit.help", n=MAX_LINES)
    for i, line in enumerate(lines, 1):
        await s.term.send("|08%02d|07> %s\n" % (i, esc(line)))
    while True:
        await s.term.send("|08%02d|07> |15" % (len(lines) + 1))
        raw = await s.term.read_line(LINE_LEN)
        await s.term.send("|07")
        cmd = raw.strip().lower()
        if cmd in ("/s", "."):
            while lines and not lines[-1].strip():
                lines.pop()
            if not lines:
                await s.say("edit.empty")
                continue
            if sum(len(x) + 1 for x in lines) > MAX_BODY:
                await s.say("edit.toolong")
                continue
            return "\n".join(lines)
        if cmd == "/e" and park:
            if not "".join(lines).strip():
                await s.say("edit.empty")
                continue
            park("\n".join(lines))
            return None
        if cmd == "/a":
            if not lines or await s.confirm("edit.abort.confirm", default=False):
                return None
            continue
        if cmd == "/l":
            for i, line in enumerate(lines, 1):
                await s.term.send("|08%02d|07> %s\n" % (i, esc(line)))
            continue
        m = re.match(r"^/d\s*(\d+)$", cmd)
        if m:
            n = int(m.group(1))
            if 1 <= n <= len(lines):
                del lines[n - 1]
            continue
        if len(lines) >= MAX_LINES:
            await s.say("edit.toolines")
            continue
        lines.append(raw)


# --- Nachrichtenbereiche -------------------------------------------------
def _thread(db, ids: List[int], msg: Dict[str, Any]) -> Tuple[Optional[int], List[int], Optional[int]]:
    """Antwortkette einer Nachricht innerhalb der Liste `ids`: (Stelle der Vorlage, Stellen der Antworten, Stelle der
    nächsten Antwort auf dieselbe Vorlage). Nicht sichtbare (gelöschte, ignorierte) Nachrichten zählen nicht."""
    index = {mid: i for i, mid in enumerate(ids)}
    parent = msg.get("reply_to")
    up = index.get(parent) if parent else None
    kids = [index[i] for i in db.reply_ids(msg["id"]) if i in index]
    later = [index[i] for i in db.reply_ids(parent) if i in index and i > msg["id"]] if parent else []
    return up, kids, (later[0] if later else None)


def _thread_note(s, db, ids: List[int], msg: Dict[str, Any]) -> str:
    up, kids, nxt = _thread(db, ids, msg)
    parts = []
    if up is not None:
        parent = db.get_message(ids[up]) or {}
        parts.append(s.t("msg.thread.to", n=up + 1, who=esc(str(parent.get("from_handle") or "?"))))
    if kids:
        parts.append(s.t("msg.thread.kids", k=len(kids)))
    if nxt is not None:
        parts.append(s.t("msg.thread.next"))
    return "\n".join(parts)                     # je Hinweis eine Zeile


async def _read_head(s) -> int:
    """Bild `head_read` des Themes über einer Nachricht (nur mit ANSI und genug Zeilen); liefert seine Höhe."""
    art = s.theme.screen("head_read", s.lang, s.term.columns) if s.term.ansi and s.term.height >= 20 else None
    if art is None:
        await s.term.send("|CL")
        return 0
    art = art.rstrip("\n")
    await s.term.send("|CL" + art + "|07\n", s.ctx())
    return art.count("\n") + 1


async def _cmd_rule(s) -> None:
    """Linie zwischen Nachricht und Befehlen (Text `msg.rule`, im Backend änderbar; nur ein Leerzeichen = keine Linie)."""
    line = s.t("msg.rule")
    plain = re.sub(r"\|\d\d", "", line).rstrip()
    if not plain.strip():
        return
    if len(plain) >= s.term.width:                        # schmales Terminal: kürzen statt umbrechen
        colour = re.match(r"(?:\|\d\d)*", line).group(0)
        line = colour + plain[:s.term.width - 1]
    await s.term.send(line + "|07\n")


async def _show_message(s, head_key: str, title: str, m: Dict[str, Any], idx: int, total: int, note: str = "") -> None:
    rule = "─" * (s.term.width - 1)
    head = await _read_head(s)
    await s.term.send("|09══[ |15%s|09 ]══ |07%d/%d\n" % (esc(title), idx, total))
    await s.term.send("|11%s: |15%s   |11%s: |15%s\n" % (
        s.t("msg.hdr.from"), esc(m["from_handle"]), s.t("msg.hdr.date"), _ts(m["created"])))
    await s.term.send("|11%s: |15%s\n" % (s.t("msg.hdr.subject"), esc(m["subject"])))
    # Antwortkette gehört zum Kopf (über der Trennlinie), damit sie niemand für Nachrichtentext hält
    notes = note.split("\n") if note else []
    for n, line in enumerate(notes):
        label = s.t("msg.hdr.thread") + ":"
        await s.term.send("|11%s %s|07\n" % (label if n == 0 else " " * len(label), line))
    await s.term.send("|08%s|07\n" % rule)
    # 4 Kopfzeilen, Linie und 2 Befehlszeilen darunter; der Rest gehört dem Text
    await _body(s, m["body"], max(5, s.term.height - 7 - head - len(notes)))


def can_post(s, area: Dict[str, Any]) -> bool:
    """Schreibstufe UND Schreib-ACS des Bereichs müssen passen."""
    return s.level >= area["write_level"] and s.server.db.acs_ok(area.get("post_acs", ""), s.user["id"], s.level)


QUOTE_MAX = 40                                      # so viele Zeilen der Vorlage kommen höchstens ins Zitat
_QUOTE_END = re.compile(r"^(---(\s|$)|-- $|\s*\* Origin:|SEEN-BY:|\x01)")


def quotable(body: str) -> str:
    """Der Teil einer Nachricht, den man zitiert: ohne Signatur, Tearline, Origin-Zeile, SEEN-BY und Tagline."""
    lines: List[str] = []
    for line in body.split("\n"):
        if _QUOTE_END.match(line):
            break
        lines.append(line)
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) > 1 and lines[-1].startswith("... ") and not lines[-2].strip():        # unsere Tagline am Ende
        lines.pop()
    return "\n".join(lines).rstrip()


def quote_block(s, msg: Dict[str, Any], width: int = LINE_LEN) -> List[str]:
    """Antwort-Vorspann wie bei E-Mail: eine Zeile „… schrieb:“, das Zitat mit „> “ davor und eine Leerzeile zum Weiterschreiben."""
    body = quotable(msgansi.plain(msg.get("body") or ""))
    if not body.strip():
        return []
    who = clean_text(str(msg.get("from_handle") or msg.get("from_name") or "?"))[:36]
    quoted = fsedit.quote_lines(body, width)[:QUOTE_MAX]
    return [s.t("msg.quote.attr", name=who, date=_ts(msg["created"])), *quoted, ""]


def reply_subject(subject: str) -> str:
    """Betreff einer Antwort: genau ein "Re: " davor."""
    return ("Re: " + re.sub(r"^(\s*re\s*:\s*)+", "", subject, flags=re.I))[:60]


async def ensure_real_name(s) -> bool:
    """Für Netze mit Echtnamenpflicht: fehlt der Name im Profil, jetzt danach fragen und speichern."""
    if real_name_of(s.user):
        return True
    await s.say("msg.realname.need")
    name = " ".join((await s.prompt("msg.realname.ask", 35)).split())
    if not real_name_of({"real_name": name}):
        await s.say("msg.realname.bad")
        return False
    s.server.db.update_user(s.user["id"], real_name=name)
    s.user["real_name"] = name
    return True


async def write_message(s, area: Dict[str, Any], reply: Optional[Dict[str, Any]] = None,
                        preset: str = "") -> bool:
    if not can_post(s, area):
        await s.say("msg.noaccess")
        return False
    if await _msg_limit_hit(s):
        return False
    if s.server.db.needs_real_name(area["id"]) and not await ensure_real_name(s):
        return False
    if msgart.allowed(s):
        await s.say("msg.art.hint")
    if reply:
        subject = reply_subject(reply["subject"])
        await s.say("msg.subject.auto", subj=esc(subject))
    elif preset:
        subject = preset
        await s.say("msg.subject.auto", subj=esc(subject))
    else:
        subject = (await s.prompt("msg.subject", 60)).strip()
    if not subject:
        await s.say("msg.cancelled")
        return False
    body = await edit_text(s, subject[:60], reply, where=area["name"])
    if body and msgart.allowed(s) and msgart.wanted(body):
        body = await msgart.apply(s, body, bool(area.get("echotag")))
    if not body:
        await s.say("msg.cancelled")
        return False
    body += _extras(s)
    mid = s.server.db.post_message(area["id"], s.user["id"], subject[:60], body,
                                   reply["id"] if reply else None)
    await s.server.plugins.emit("message_posted", session=s, area=area, message_id=mid, subject=subject[:60])
    s.server.db.add_usage(s.user["id"], s.day, msgs=1)
    await s.say("msg.saved")
    return True


async def read_area(s, area: Dict[str, Any], scan: bool = False) -> None:
    db, uid = s.server.db, s.user["id"]
    ids = db.message_ids(area["id"], s.user["id"])
    last = db.lastread(uid, area["id"])
    pos = next((i for i, mid in enumerate(ids) if mid > last), max(0, len(ids) - 1))
    s.activity = "messages"
    listing = not scan and listview.enabled(s) and (s.user or {}).get("msg_index", "") != "off"         # Lightbar: erst die Liste der Betreffzeilen, dann die gewählte Nachricht
    while True:
        if listing and ids:
            last = db.lastread(uid, area["id"])
            chosen = await _list_messages(s, area, ids, last, pos)
            if chosen == WRITE:
                if await _post_from_list(s, area):
                    ids = db.message_ids(area["id"], s.user["id"])
                    pos = len(ids) - 1
                continue
            if chosen is not None and chosen < 0:
                return                                   # Q oder Esc in der Liste: zurück zu den Brettern
            if chosen is not None:
                pos = chosen
            else:
                listing = False                          # keine Lightbar-Liste möglich: wie bisher gleich lesen
        if not ids:
            await _empty_note(s, area)
            if can_post(s, area) and await s.confirm("msg.write.ask"):
                if await write_message(s, area):
                    ids = db.message_ids(area["id"], s.user["id"])
                    pos = 0
                    continue
            return
        pos = max(0, min(pos, len(ids) - 1))
        msg = db.get_message(ids[pos])
        if msg is None:
            ids.pop(pos)
            continue
        await _show_message(s, "", area["name"], msg, pos + 1, len(ids), _thread_note(s, db, ids, msg))
        if msg["id"] > db.lastread(uid, area["id"]):           # nur Neues gibt Punkte, nicht das Wiederlesen
            points.award(s.server, uid, "read")
        db.set_lastread(uid, area["id"], msg["id"])
        while True:
            await _cmd_rule(s)
            key = await choice.prompt(s, "msg.cmds")
            await s.term.send("|07\n")
            k = key.upper() if len(key) == 1 else key
            if key in ("ENTER", "DOWN", "RIGHT") or k == "N":
                if pos + 1 < len(ids):
                    pos += 1
                    break
                if scan:
                    return
                await s.say("msg.last")
            elif key in ("UP", "LEFT") or k == "P":
                if pos > 0:
                    pos -= 1
                    break
                await s.say("msg.first")
            elif k == "R":
                if await write_message(s, area, reply=msg):
                    ids = db.message_ids(area["id"], s.user["id"])
            elif k == "M":
                if msg["from_id"] == uid:
                    await s.say("msg.mailreply.own")
                elif msg.get("origin") or (msg.get("from_name") and msg["from_name"] != real_name_of(db.get_user(msg["from_id"]))):
                    await s.say("msg.mailreply.remote")        # fremdes Netz: gleichnamiger Benutzer hier wäre ein anderer
                else:
                    await write_mail(s, reply=msg)
            elif k == "F":
                if await forward_message(s, area, msg):
                    break                                      # Nachricht neu zeigen
            elif k == "W":
                if await write_message(s, area):
                    ids = db.message_ids(area["id"], s.user["id"])
            elif k == "L":
                chosen = await _list_messages(s, area, ids, last, pos)
                if chosen == WRITE:
                    if await _post_from_list(s, area):
                        ids = db.message_ids(area["id"], s.user["id"])
                    break
                if chosen is not None and chosen >= 0:           # Lightbar-Liste: Enter öffnet die Nachricht
                    pos = chosen
                    break
            elif k == "J":
                raw = (await s.prompt("msg.jump", 6)).strip()
                if raw.isdigit() and 1 <= int(raw) <= len(ids):
                    pos = int(raw) - 1
                    break
            elif k in ("O", "E", "X"):                         # Antwortkette: Vorlage, erste Antwort, nächste Antwort
                up, kids, nxt = _thread(db, ids, msg)
                target = {"O": up, "E": kids[0] if kids else None, "X": nxt}[k]
                if target is None:
                    await s.say({"O": "msg.thread.noup", "E": "msg.thread.nokid", "X": "msg.thread.nonext"}[k])
                else:
                    pos = target
                    break
            elif k == "D":
                if msg["from_id"] != uid and s.level < 200:
                    await s.say("msg.noaccess")
                elif await s.confirm("msg.delete.confirm", default=False):
                    db.delete_message(msg["id"])
                    ids.pop(pos)
                    await s.say("msg.deleted")
                    break
            elif k in ("Q", "ESC"):
                if listing:
                    break                                      # zurück in die Liste
                return


async def _empty_note(s, area: Dict[str, Any]) -> None:
    """Leeres Brett: das Bild `msg_empty` des Themes (|XN = Brettname), ohne ANSI oder ohne Bild nur der Text."""
    art = s.theme.screen("msg_empty", s.lang, s.term.columns) if s.term.ansi else None
    if art:
        await s.term.send("|CL" + art.rstrip("\n") + "|07\n", {**s.ctx(), "XN": area["name"]})
        return
    if listview.enabled(s):                              # aus der Lightbar: nicht hinter die Hinweiszeile schreiben
        await s.term.send("|09══[ |15%s|09 ]══|07\n\n" % esc(area["name"]))
    await s.say("msg.empty")


WRITE = -2                                               # Nachrichtenliste: W gedrückt


async def _post_from_list(s, area: Dict[str, Any]) -> bool:
    if not can_post(s, area):
        await s.say("msg.noaccess")
        await s.pause()
        return False
    return bool(await write_message(s, area))


def new_mark(s) -> str:
    """Zeichen vor ungelesenen Nachrichten (`msg_new_mark`: ein Zeichen, davor wahlweise eine Farbe wie |12)."""
    value = getattr(getattr(getattr(s, "server", None), "config", None), "msg_new_mark", "") or ""
    hit = re.fullmatch(r"(\|(?:0\d|1[0-5]))?(.)", value)
    color, char = (hit.group(1), hit.group(2)) if hit else (None, "*")
    return (color or "|10") + esc(char if char.isprintable() else "*")


def _recipient(s, m: Dict[str, Any]) -> str:
    """„An“: der Empfänger aus dem Netz, sonst wer die beantwortete Nachricht schrieb, sonst „Alle“."""
    if m.get("to_name"):
        return m["to_name"]
    parent = s.server.db.get_message(m["reply_to"]) if m.get("reply_to") else None
    return parent["from_handle"] if parent else s.t("msg.list.all")


def _columns(s, values: Tuple[str, str, str], wide: int) -> str:
    """Betreff, Von und An in Spalten. Ist etwas davon zu lang, läuft unter dem Balken alles zusammen als eine Laufschrift."""
    widths, colors = (wide, 14, 14), ("|15", "|11", "|03")
    cols = " ".join(color + esc(str(v)[:w].ljust(w) if len(str(v)) <= w else str(v)[:w - 1] + "»")
                    for v, w, color in zip(values, widths, colors))
    if all(len(str(v)) <= w for v, w in zip(values, widths)) or not listview.enabled(s):
        return cols
    line = s.t("msg.list.line").replace("{subject}", values[0]).replace("{from}", values[1]).replace("{to}", values[2])
    return listview.field(line, sum(widths) + 2, short="\x05" + cols)


async def _list_messages(s, area: Dict[str, Any], ids: List[int], last: int, pos: int = 0) -> Optional[int]:
    """Nachrichtenliste. Mit Lightbar (scrollbar, Enter öffnet) liefert sie die gewählte Stelle in `ids`, -1 bei Q oder Esc,
    ohne Lightbar zeigt sie die Liste als Text und liefert None."""
    rows, where = [], []                                 # where[i]: Stelle der Zeile i in ids (gelöschte Nachrichten fehlen)
    wide = max(12, s.term.width - 51)                    # der Betreff bekommt, was neben Von, An und Datum frei ist
    header = "|08  #  %s %s %s %s" % tuple(
        s.t("msg.list.col." + name)[:width].ljust(width) for name, width in (("subject", wide), ("from", 14), ("to", 14), ("date", 10)))
    mark_new = new_mark(s)
    for n, mid in enumerate(ids, 1):
        m = s.server.db.get_message(mid)
        if m:
            mark = mark_new if mid > last and m["from_id"] != s.user["id"] else " "
            subject = m["subject"]
            if m.get("reply_to") and not subject.lower().startswith("re:"):     # Antwort ohne „Re:“ vom Absender
                subject = "Re: " + subject
            rows.append("%s|07%3d %s |08%s" % (mark, n, _columns(s, (subject, m["from_handle"], _recipient(s, m)), wide),
                                                format_time(m["created"], clock=False)))
            where.append(n - 1)
    if rows and listview.enabled(s):
        head = "|09══[ |15%s|09 ]══|07\n%s\n" % (esc(area["name"]), header)
        start = max(0, min(len(rows) - 1, next((i for i, w in enumerate(where) if w >= pos), len(rows) - 1)))
        ev, at = await listview.pick(s, len(rows), lambda i: [rows[i]], header=head, hint=s.t("msg.list.hint"),
                                     keys="W", start=start, layout=listview.Layout("head_messages", esc(area["name"]), header))
        await s.term.send("|CL")
        return where[at] if ev == "enter" else WRITE if ev == "W" else -1
    await s.term.send(header + "|07\n")
    await _paged_raw(s, rows, max(5, s.term.height - 5))
    return None


async def post_in(s, area: Dict[str, Any]) -> None:
    """Aus der Brettliste direkt schreiben (Taste W)."""
    await _post_from_list(s, area)


async def _paged_raw(s, rows: List[str], limit: int) -> None:
    """Wie _paged, aber die Zeilen enthalten bereits Farbcodes."""
    count = 0
    for row in rows:
        await s.term.send(row + "|07\n")
        count += 1
        if count >= limit:
            count = 0
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await _drop_more(s)
            if key.upper() == "Q":
                return


async def _board(s, tag: str) -> Optional[Dict[str, Any]]:
    """Das Brett mit diesem Kürzel, sofern der Anrufer es lesen darf."""
    found = next((a for a in s.server.db.areas(s.level, s.user["id"]) if a["tag"].lower() == tag.strip().lower()), None)
    if found is None:
        await s.say("msg.noaccess")
        await s.pause()
    return found


@action("msg_board")
async def msg_board(s, arg: str) -> None:
    """`msg_board:kuerzel` öffnet genau dieses Brett."""
    area = await _board(s, arg)
    if area:
        await read_area(s, area)


@action("msg_post")
async def msg_post(s, arg: str) -> None:
    """`msg_post:kuerzel,Betreff` schreibt in dieses Brett; ohne Betreff wird er erfragt."""
    tag, _, subject = arg.partition(",")
    area = await _board(s, tag)
    if area:
        await write_message(s, area, preset=subject.strip()[:60])


@action("msg_areas")
async def msg_areas(s, arg: str) -> None:
    async def open_area(a: Dict[str, Any]) -> None:
        await read_area(s, a)

    await tree.browse(s, "m", open_area, "msg.areas.title", "msg.areas.header", "msg.areas.prompt", "msg.areas.none")


def _scan_areas(s) -> List[Dict[str, Any]]:
    off = s.server.db.newscan_off(s.user["id"])
    return [a for a in s.server.db.areas(s.level, s.user["id"]) if a["id"] not in off]


@action("msg_scan_areas")
async def msg_scan_areas(s, arg: str) -> None:
    """Wählt aus, welche Bereiche die Suche nach neuen Nachrichten und der Quick-Scan durchsehen."""
    db, uid = s.server.db, s.user["id"]
    size = max(5, s.term.height - 6)
    page = 0
    while True:
        areas = db.areas(s.level, uid)
        if not areas:
            await s.say("msg.areas.none")
            return await s.pause()
        off = db.newscan_off(uid)
        pages = (len(areas) + size - 1) // size
        page %= pages
        await s.head("head_scan", "scan.areas.title", keep=True, clear=True, page=page + 1, pages=pages)
        for n, a in list(enumerate(areas, 1))[page * size:(page + 1) * size]:
            await s.term.send("|14%3d %s|07 %s\n" % (n, "|08[ ]" if a["id"] in off else "|10[x]", esc(a["name"])))
        await s.say("scan.areas.prompt", nl=False)
        text = (await s.term.read_line(6)).strip().upper()
        if not text or text == "Q":
            return
        if text in ("A", "N"):
            for a in areas:
                db.set_newscan(uid, a["id"], text == "A")
        elif text == "+":
            page += 1
        elif text.isdigit() and 1 <= int(text) <= len(areas):
            aid = areas[int(text) - 1]["id"]
            db.set_newscan(uid, aid, aid in off)


def parse_date(text: str) -> Optional[int]:
    """TT.MM.JJJJ oder JJJJ-MM-TT als Zeitpunkt Mitternacht (Ortszeit); None bei Unsinn."""
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(text.strip(), fmt)))
        except (ValueError, OverflowError):
            pass
    return None


@action("msg_pointers")
async def msg_pointers(s, arg: str) -> None:
    """Lesezeiger setzen: alles als gelesen, oder alles ab einem Datum wieder als neu."""
    db, uid = s.server.db, s.user["id"]
    areas = db.areas(s.level, uid)
    if not areas:
        return await s.say("msg.areas.none")
    key = (await choice.prompt(s, "pointers.menu")).upper()
    await s.term.send("|07\n")
    if key not in ("A", "D"):
        return
    since = None
    if key == "D":
        raw = await s.prompt("pointers.date", 10)
        since = parse_date(raw)
        if since is None:
            return await s.say("pointers.baddate" if raw.strip() else "msg.cancelled")
    chosen = await _pick_area(s, areas, "pointers.area")
    if chosen is None:
        return
    for a in chosen:
        db.reset_lastread(uid, a["id"], since)
    await s.say("pointers.done", n=len(chosen))


async def _pick_area(s, areas: List[Dict[str, Any]], prompt: str, everything: bool = True) -> Optional[List[Dict[str, Any]]]:
    """Nummerierte Bereichsauswahl. Leer heißt alle (`everything`) oder Abbruch."""
    await _paged_raw(s, ["|11%3d |15%s" % (n, esc(a["name"])) for n, a in enumerate(areas, 1)], max(5, s.term.height - 4))
    raw = (await s.prompt(prompt, 4)).strip()
    if not raw and everything:
        return areas
    if raw.isdigit() and 1 <= int(raw) <= len(areas):
        return [areas[int(raw) - 1]]
    await s.say("msg.cancelled")
    return None


async def forward_message(s, source: Dict[str, Any], msg: Dict[str, Any]) -> bool:
    """Eine Kopie in ein anderes Brett setzen, in dem der Anrufer schreiben darf."""
    if await _msg_limit_hit(s):
        return False
    db = s.server.db
    areas = [a for a in db.areas(s.level, s.user["id"]) if a["id"] != source["id"] and can_post(s, a)]
    if not areas:
        await s.say("msg.forward.none")
        return False
    chosen = await _pick_area(s, areas, "msg.forward.area", everything=False)
    if chosen is None:
        return False
    head = s.t("msg.forward.head", who=msg["from_handle"], area=source["name"], date=_ts(msg["created"]))
    subject = ("Fwd: " + msg["subject"])[:60]
    if db.needs_real_name(chosen[0]["id"]) and not await ensure_real_name(s):
        return False
    mid = db.post_message(chosen[0]["id"], s.user["id"], subject, (head + "\n\n" + msg["body"])[:MAX_BODY])
    await s.server.plugins.emit("message_posted", session=s, area=chosen[0], message_id=mid, subject=subject)
    db.add_usage(s.user["id"], s.day, msgs=1)
    await s.say("msg.forward.done", area=esc(chosen[0]["name"]))
    return True


@action("msg_quickscan")
async def msg_quickscan(s, arg: str) -> None:
    """Kurzübersicht aller neuen Nachrichten; gelesen wird nur, was man auswählt."""
    db, uid = s.server.db, s.user["id"]
    while True:
        areas, hits, more = {}, [], False
        for a in _scan_areas(s):
            if a["unread"] <= 0:
                continue
            found = db.unread_messages(uid, a["id"], QUICK_LIMIT - len(hits) + 1)
            room = QUICK_LIMIT - len(hits)
            more = more or len(found) > room
            if found[:room]:
                areas[a["id"]] = a
                hits += found[:room]
        if not hits:
            await s.say("msg.scan.none")
            return await s.pause()
        await s.head("head_scan", "quick.title", keep=True, clear=True, n=len(hits), more=s.t("search.more") if more else "")
        await s.say("search.header")
        rows = ["|07%3d |13%s|15%s|11%s|08%s" % (n, _col(areas[h["area_id"]]["tag"], 14), _col(h["from_handle"], 16),
                                                 _col(h["subject"], 26), _ts(h["created"])) for n, h in enumerate(hits, 1)]
        await _paged_raw(s, rows, max(5, s.term.height - 6))
        raw = (await s.prompt("quick.pick", 6)).strip().upper()
        if raw == "M":
            if await s.confirm("quick.markall.confirm", default=False):
                top = db.last_message_id()
                for a in _scan_areas(s):
                    db.set_lastread(uid, a["id"], top)
                await s.say("quick.marked")
                return await s.pause()
        elif raw.isdigit() and 1 <= int(raw) <= len(hits):
            await _read_hits(s, hits, areas, int(raw) - 1, mark=True)
        else:
            return


def _mark_in_order(s, msg: Dict[str, Any]) -> None:
    """Als gelesen merken, aber nur ohne Lücke: ältere ungelesene Nachrichten bleiben neu."""
    db, uid = s.server.db, s.user["id"]
    oldest = db.unread_messages(uid, msg["area_id"], 1)
    if oldest and oldest[0]["id"] == msg["id"]:
        db.set_lastread(uid, msg["area_id"], msg["id"])


@action("msg_newscan")
async def msg_newscan(s, arg: str) -> None:
    found = False
    for a in _scan_areas(s):
        if a["unread"] > 0:
            found = True
            await s.say("msg.scan.area", area=esc(a["name"]), n=a["unread"])
            await read_area(s, a, scan=True)
    await s.say("msg.scan.done" if found else "msg.scan.none")
    await s.pause()


@action("area_add")
async def area_add(s, arg: str) -> None:
    if s.level < 200:
        return await s.say("msg.noaccess")
    db = s.server.db
    tag = (await s.prompt("sysop.area.tag", 40)).strip().lower()
    if not re.match(r"^[a-z0-9_]{2,40}$", tag):
        return await s.say("sysop.area.badtag")
    if db.area_tag_exists(tag):
        return await s.say("sysop.area.exists")
    name = (await s.prompt("sysop.area.name", 30)).strip()
    if not name:
        return await s.say("msg.cancelled")
    desc = (await s.prompt("sysop.area.desc", 60)).strip()
    db.create_area(tag, name, desc)
    await s.say("sysop.area.done")
    await s.pause()


# --- Private Post --------------------------------------------------------
async def write_mail(s, reply: Optional[Dict[str, Any]] = None) -> None:
    db = s.server.db
    if await _msg_limit_hit(s):
        return
    if reply:
        from . import ftn
        remote = ftn.netmail_sender(reply)
        if remote is not None:                           # Antwort auf Netmail geht als Netmail zurück
            return await ftn.reply_netmail(s, reply, *remote)
        target = db.get_user_by_handle(reply["from_handle"])
    else:
        handle = (await s.prompt("mail.to", 20)).strip()
        if not handle:
            return
        target = db.get_user_by_handle(handle)
    if not target:
        return await s.say("mail.nouser")
    if reply:
        subject = reply_subject(reply["subject"])
        await s.say("msg.subject.auto", subj=esc(subject))
    else:
        subject = (await s.prompt("msg.subject", 60)).strip()
    if not subject:
        return await s.say("msg.cancelled")
    body = await edit_text(s, subject[:60], reply, private=True, where=target["handle"])
    if not body:
        return await s.say("msg.cancelled")
    body += _extras(s)
    db.send_mail(s.user["id"], target["id"], subject[:60], body)
    await s.server.plugins.emit("mail_sent", session=s, to_user=target, subject=subject[:60])
    db.add_usage(s.user["id"], s.day, msgs=1)
    await s.say("mail.sent", to=esc(target["handle"]))


async def _read_mails(s, box: List[Dict[str, Any]], pos: int) -> None:
    db, uid = s.server.db, s.user["id"]
    while pos < len(box):
        m = db.get_mail(box[pos]["id"], uid)
        if m is None:
            pos += 1
            continue
        await _show_message(s, "", s.t("menu.mail.title"), m, pos + 1, len(box))
        db.mark_mail_read(m["id"])
        while True:
            key = await choice.prompt(s, "mail.cmds")
            await s.term.send("|07\n")
            k = key.upper() if len(key) == 1 else key
            if key in ("ENTER", "DOWN") or k == "N":
                pos += 1
                break
            if k == "R":
                await write_mail(s, reply=m)
            elif k == "D":
                db.delete_mail(m["id"], uid)
                await s.say("mail.deleted")
                pos += 1
                break
            elif k in ("Q", "ESC"):
                return


async def read_new_mail(s) -> None:
    """Die ungelesene Post der Reihe nach, die älteste zuerst (Frage beim Login)."""
    box = s.server.db.unread_mail_list(s.user["id"], 200)
    s.activity = "mail"
    await _read_mails(s, box, 0)


async def _mail_bar(s) -> None:
    """Posteingang als Lightbar: Enter liest, W schreibt, S zeigt Gesendetes, D löscht, A Rundmail (Sysop), Q zurück."""
    from . import ftn
    db, uid = s.server.db, s.user["id"]
    sysop = s.level >= 200
    start = 0
    while True:
        box = db.inbox(uid)
        if not box:
            return

        def row(n: int) -> List[str]:
            m = box[n]
            mark = new_mark(s) if not m["is_read"] else " "
            remote = ftn.netmail_sender(m)
            who = "|13@|15" + listview.field(remote[0], 15) if remote else "|15" + listview.field(m["from_handle"], 16)      # @ = Netmail
            return ["%s|07%3d %s|11%s|08%s|07" % (mark, n + 1, who, listview.field(m["subject"], 30), _ts(m["created"]))]

        layout = listview.Layout("head_mail", s.t("menu.mail.title"), s.t("mail.header"),
                                 (s.t("mail.bar.info", n=len(box), new=sum(1 for m in box if not m["is_read"])),))
        event, i = await listview.pick(s, len(box), row, header=s.t("menu.mail.title") + "\n",
                                       hint=s.t("mail.bar.hint.sysop" if sysop else "mail.bar.hint"),
                                       keys="WSDA" if sysop else "WSD", start=start, layout=layout)
        start = i
        if event == "back":
            raise _Leave
        await s.term.send("|CL")
        if event == "enter":
            await _read_mails(s, box, i)
        elif event == "W":
            await write_mail(s)
            await s.pause()
        elif event == "S":
            await sent_mail(s)
        elif event == "A":
            await broadcast_mail(s)
            await s.pause()
        elif event == "D" and await s.confirm("mail.delete.confirm", default=False, subj=esc(box[i]["subject"])):
            db.delete_mail(box[i]["id"], uid)


class _Leave(Exception):
    """Der Anrufer hat den Posteingang mit Q verlassen."""


@action("mail")
async def mail(s, arg: str) -> None:
    db = s.server.db
    s.activity = "mail"
    while True:
        if listview.enabled(s) and db.inbox(s.user["id"]):
            try:
                await _mail_bar(s)
            except _Leave:
                return
            continue                                               # Postfach leer geworden: klassische Ansicht
        box = db.inbox(s.user["id"])
        await s.head("head_mail", "mail.title")
        if box:
            await s.say("mail.header")
            from . import ftn
            for n, m in enumerate(box, 1):
                mark = new_mark(s) if not m["is_read"] else " "
                remote = ftn.netmail_sender(m)
                who = "|13@|15" + _col(remote[0], 15) if remote else "|15" + _col(m["from_handle"], 16)   # @ = Netmail
                await s.term.send("%s|07%3d %s|11%s|08%s|07\n" % (
                    mark, n, who, _col(m["subject"], 30), _ts(m["created"])))
        else:
            await s.say("mail.empty")
        sysop = s.level >= 200
        raw = (await s.prompt("mail.prompt.sysop" if sysop else "mail.prompt", 6)).strip().lower()
        if raw in ("", "q"):
            return
        if raw == "w":
            await write_mail(s)
        elif raw == "s":
            await sent_mail(s)
        elif raw == "a" and sysop:
            await broadcast_mail(s)
        elif raw.isdigit() and 1 <= int(raw) <= len(box):
            await _read_mails(s, box, int(raw) - 1)


async def broadcast_mail(s) -> None:
    """Rundmail des Sysops an alle Konten ab einer Stufe (gesperrte und Systemkonten nicht)."""
    db = s.server.db
    raw = (await s.prompt("broadcast.level", 3)).strip()
    if raw and not (raw.isdigit() and int(raw) <= 255):
        return await s.say("msg.cancelled")
    targets = [u for u in db.list_users() if u["level"] >= int(raw or 0) and u["id"] != s.user["id"]
               and not u["locked"] and u["pw_hash"] != "!"]
    if not targets:
        return await s.say("broadcast.nobody")
    subject = (await s.prompt("msg.subject", 60)).strip()
    if not subject:
        return await s.say("msg.cancelled")
    body = await edit_text(s, subject[:60], private=True, where="%d+" % int(raw or 0))
    if not body or not await s.confirm("broadcast.confirm", default=False, n=len(targets)):
        return await s.say("msg.cancelled")
    body += _extras(s)
    for u in targets:
        db.send_mail(s.user["id"], u["id"], subject[:60], body)
    s.server.audit("%s sent mail to all (%d recipients)" % (s.user["handle"], len(targets)))
    await s.say("broadcast.sent", n=len(targets))


async def _show_sent(s, m: Dict[str, Any], idx: int, total: int) -> None:
    rule = "─" * (s.term.width - 1)
    state = s.t("sent.deleted") if m["deleted"] else s.t("sent.read") if m["is_read"] else s.t("sent.unread")
    await s.term.send("|CL|09══[ |15%s|09 ]══ |07%d/%d\n" % (esc(s.t("sent.head")), idx, total))
    await s.term.send("|11%s: |15%s   |11%s: |15%s   %s\n" % (
        s.t("msg.hdr.to"), esc(m["to_handle"]), s.t("msg.hdr.date"), _ts(m["created"]), state))
    await s.term.send("|11%s: |15%s\n|08%s|07\n" % (s.t("msg.hdr.subject"), esc(m["subject"]), rule))
    await _body(s, m["body"], max(5, s.term.height - 6))


async def _delete_sent(s, m: Dict[str, Any]) -> None:
    unread = not m["is_read"] and not m["deleted"]
    if not await s.confirm("sent.retract.confirm" if unread else "sent.remove.confirm", default=False):
        return
    result = s.server.db.delete_sent_mail(m["id"], s.user["id"])
    if result:
        await s.say("sent.retracted" if result == "retracted" else "sent.removed")


async def sent_mail(s) -> None:
    """Gesendete Post ansehen, aus der eigenen Liste entfernen oder (solange ungelesen) zurückziehen."""
    db, uid = s.server.db, s.user["id"]
    while True:
        box = db.sent_mail(uid)[:100]
        await s.head("head_mail", "sent.title", keep=True)
        if not box:
            await s.say("sent.empty")
            return await s.pause()
        await s.say("sent.header")
        for n, m in enumerate(box, 1):
            state = s.t("sent.deleted") if m["deleted"] else s.t("sent.read") if m["is_read"] else s.t("sent.unread")
            await s.term.send("|07%3d |15%s|11%s|08%s %s|07\n" % (
                n, _col(m["to_handle"], 16), _col(m["subject"], 26), _ts(m["created"]), state))
        raw = (await s.prompt("sent.prompt", 6)).strip().lower()
        if raw in ("", "q"):
            return
        num = re.match(r"^(d)?\s*(\d+)$", raw)
        if not num or not 1 <= int(num.group(2)) <= len(box):
            await s.say("sent.nr")
            continue
        m = db.get_sent_mail(box[int(num.group(2)) - 1]["id"], uid)
        if m is None:
            continue
        if num.group(1):
            await _delete_sent(s, m)
            continue
        await _show_sent(s, m, int(num.group(2)), len(box))
        key = await choice.prompt(s, "sent.cmds")
        await s.term.send("|07\n")
        if key.upper() == "D":
            await _delete_sent(s, m)


# --- Suche ---------------------------------------------------------------
SEARCH_LIMIT = 100


async def _read_hits(s, hits: List[Dict[str, Any]], areas: Dict[int, Dict[str, Any]], pos: int, mark: bool = False) -> None:
    db = s.server.db
    while 0 <= pos < len(hits):
        area, msg = areas.get(hits[pos]["area_id"]), db.get_message(hits[pos]["id"])
        if area is None or msg is None:
            hits.pop(pos)
            continue
        await _show_message(s, "", area["name"], msg, pos + 1, len(hits))
        if mark:
            _mark_in_order(s, msg)
        while True:
            key = await choice.prompt(s, "search.cmds")
            await s.term.send("|07\n")
            k = key.upper() if len(key) == 1 else key
            if key in ("ENTER", "DOWN", "RIGHT") or k == "N":
                if pos + 1 < len(hits):
                    pos += 1
                    break
                await s.say("msg.last")
            elif key in ("UP", "LEFT") or k == "P":
                if pos > 0:
                    pos -= 1
                    break
            elif k == "R":
                if can_post(s, area):
                    await write_message(s, area, reply=msg)
                else:
                    await s.say("msg.noaccess")
            elif k in ("Q", "ESC"):
                return


@action("msg_search")
async def msg_search(s, arg: str) -> None:
    """Volltextsuche in allen Bereichen, die dieser Benutzer lesen darf (Rechte, Gruppen und ACS gelten wie sonst)."""
    db = s.server.db
    text = clean_text(await s.prompt("search.prompt", 40))
    if not text:
        return
    if len(text) < 2:
        await s.say("search.short")
        return await s.pause()
    areas = {a["id"]: a for a in db.areas(s.level, s.user["id"])}
    ignored = set(db.twits(s.user["id"]))
    hits = [h for h in db.search_messages(text, list(areas), SEARCH_LIMIT + 1) if h["from_handle"].casefold() not in ignored]
    if not hits:
        await s.say("search.none")
        return await s.pause()
    more = len(hits) > SEARCH_LIMIT
    hits = hits[:SEARCH_LIMIT]
    await s.say("search.found", n=len(hits), more=s.t("search.more") if more else "")
    await s.say("search.header")
    rows = ["|07%3d |13%s|15%s|11%s|08%s" % (n, _col(areas[h["area_id"]]["tag"], 14), _col(h["from_handle"], 16),
                                             _col(h["subject"], 26), _ts(h["created"])) for n, h in enumerate(hits, 1)]
    await _paged_raw(s, rows, max(5, s.term.height - 6))
    while True:
        raw = (await s.prompt("search.pick", 6)).strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(hits):
            return
        await _read_hits(s, hits, areas, int(raw) - 1)


# --- One-Liner -----------------------------------------------------------
@action("oneliners")
async def oneliners(s, arg: str) -> None:
    db = s.server.db
    s.activity = "oneliners"
    await s.head("head_oneliners", "one.title")
    rows = db.recent_oneliners(12)
    if not rows:
        await s.say("one.empty")
    for r in rows:
        await s.term.send("|11%s|08: |15%s|07\n" % (_col(r["handle"], 14).rstrip(), esc(r["text"])))
    if await s.confirm("one.add", default=False):
        text = (await s.prompt("one.text", 60)).strip()
        if text:
            db.add_oneliner(s.user["id"], text)
            await s.server.plugins.emit("oneliner_added", session=s, text=text)
            await s.say("one.added")
    await s.pause()
