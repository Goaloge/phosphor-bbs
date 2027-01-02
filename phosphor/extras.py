"""Zusatzfunktionen für Anrufer: Voting Booth (Umfragen) und BBS-Liste.

Umfragen: eine Stimme pro Benutzer, anonym (die Oberfläche zeigt nie, wer wie gestimmt hat). Das Ergebnis sehen Benutzer
nach ihrer Stimme, bei geschlossenen Umfragen oder über „nur Ergebnis“. Der Sysop legt Umfragen an, schließt und löscht sie.

BBS-Liste: Anrufer schlagen BBSen vor (Name, Adresse, Port, Sysop, Software, Beschreibung). Die Liste dient nur zum
Nachschlagen, die BBS baut selbst keine Verbindungen zu den Adressen auf. Vorschläge erscheinen nach Freigabe durch einen Sysop.
"""
from __future__ import annotations

from collections import Counter

import ipaddress
import re
from typing import Any, Dict, List, Optional, Tuple

from . import listview, points
from .menus import action
from .terminal import clean_text, esc

POLL_QUESTION_MAX = 120
POLL_OPTION_MAX = 60
POLL_OPEN_MAX = 50                 # so viele offene Umfragen gleichzeitig
BAR_WIDTH = 30

BBS_PAGE = 12
BBS_MAX = 2000                     # Einträge insgesamt (freigegeben und wartend)
BBS_PENDING_PER_USER = 5

_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


def valid_host(host: str) -> bool:
    """Gültiger Hostname oder gültige IP-Adresse (nur zur Anzeige, wird nie angerufen)."""
    host = host.strip().lower()
    if not host or len(host) > 253:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    labels = host.rstrip(".").split(".")
    if not all(_LABEL.match(x) for x in labels):
        return False
    return not labels[-1].isdigit()          # „1.2.3“ ist weder Name noch Adresse


def _bar(votes: int, total: int) -> str:
    n = round(BAR_WIDTH * votes / total) if total else 0
    return "|10" + "█" * n + "|08" + "░" * (BAR_WIDTH - n)


def _pick(raw: str, count: int) -> Optional[int]:
    """Nummer 1..count aus einer Eingabe, sonst None."""
    raw = raw.strip()
    return int(raw) - 1 if raw.isdigit() and 1 <= int(raw) <= count else None


# --- Voting Booth ----------------------------------------------------------------
async def _show_results(s, poll: Dict[str, Any]) -> None:
    options = s.server.db.poll_options(poll["id"])
    total = sum(o["votes"] for o in options)
    mine = s.server.db.poll_voted(poll["id"], s.user["id"])
    await s.say("poll.results", q=esc(poll["question"]), n=total,
                state=s.t("poll.closed" if poll["closed"] else "poll.open"))
    for o in options:
        pct = round(100 * o["votes"] / total) if total else 0
        mark = "|14*" if o["id"] == mine else " "
        await s.term.send("%s |07%s |11%3d%% |07%s |08(%d)|07\n" % (mark, _bar(o["votes"], total), pct, esc(o["text"]), o["votes"]))


async def _vote(s, poll: Dict[str, Any]) -> bool:
    """Abstimmen oder Ergebnis zeigen. False, wenn nichts angezeigt wurde (dann ohne Pause weiter)."""
    db = s.server.db
    options = db.poll_options(poll["id"])
    if poll["closed"] or db.poll_voted(poll["id"], s.user["id"]) is not None:
        await _show_results(s, poll)
        return True
    await s.say("poll.question", q=esc(poll["question"]))
    for n, o in enumerate(options, 1):
        await s.term.send("|14%2d|08)|07 %s\n" % (n, esc(o["text"])))
    raw = (await s.prompt("poll.choose", 3)).strip()
    if raw == "0":
        await _show_results(s, poll)
        return True
    pick = _pick(raw, len(options))
    if pick is None:
        return False
    result = db.poll_vote(poll["id"], s.user["id"], options[pick]["id"], s.level)
    if result != "ok":
        await s.say("poll.err." + result)
        return True
    points.award(s.server, s.user["id"], "vote")
    await s.say("poll.thanks")
    await _show_results(s, db.get_poll(poll["id"]))
    return True


async def required_polls(s) -> None:
    """Nach der Anmeldung: Pflicht-Umfragen, bis abgestimmt ist (oder aufgelegt wird)."""
    db = s.server.db
    for p in db.required_polls(s.level, s.user["id"]):
        await s.say("poll.required")
        while True:
            fresh = db.get_poll(p["id"])                          # kann inzwischen geschlossen oder gelöscht sein
            if not fresh or fresh["closed"] or db.poll_voted(p["id"], s.user["id"]) is not None:
                break
            await _vote(s, fresh)


@action("poll")
async def poll(s, arg: str) -> None:
    db = s.server.db
    s.activity = "voting booth"
    while True:
        polls = db.list_polls(s.level, s.user["id"])
        await s.head("head_poll", "poll.title")
        if not polls:
            await s.say("poll.none")
            await s.pause()
            return
        for n, p in enumerate(polls[:99], 1):
            state = "|08%s" % s.t("poll.closed") if p["closed"] else ("|10" + s.t("poll.open") if p["voted"] else "|14" + s.t("poll.new"))
            await s.term.send("|14%2d|08)|07 %s |08(%d) %s|07\n" % (n, esc(p["question"][:56]), p["votes"], state))
        pick = _pick(await s.prompt("poll.pick", 3), min(len(polls), 99))
        if pick is None:
            return
        if await _vote(s, polls[pick]):
            await s.pause()


async def _new_poll(s) -> None:
    db = s.server.db
    open_count = sum(1 for p in db.list_polls(255, s.user["id"]) if not p["closed"])
    if open_count >= POLL_OPEN_MAX:
        await s.say("poll.adm.toomany", n=POLL_OPEN_MAX)
        return
    question = clean_text(await s.prompt("poll.adm.q", POLL_QUESTION_MAX))
    if not question:
        return
    options: List[str] = []
    await s.say("poll.adm.opts")
    while len(options) < 10:
        text = clean_text(await s.prompt("poll.adm.opt", POLL_OPTION_MAX, n=len(options) + 1))
        if not text:
            break
        options.append(text)
    if len(options) < 2:
        await s.say("poll.adm.few")
        return
    raw = (await s.prompt("poll.adm.level", 3)).strip()
    level = int(raw) if raw.isdigit() and int(raw) <= 255 else 0
    pid = db.create_poll(question, options, level)
    s.server.audit("%s created poll #%d: %s" % (s.user["handle"], pid, question))
    await s.say("poll.adm.created")


@action("adm_polls")
async def adm_polls(s, arg: str) -> None:
    if s.level < 200:
        return
    db = s.server.db
    s.activity = "polls admin"
    while True:
        polls = db.list_polls(255, s.user["id"])
        await s.head("head_poll", "poll.adm.title", keep=True)
        for n, p in enumerate(polls[:99], 1):
            state = s.t("poll.closed" if p["closed"] else "poll.open")
            if p["required"]:
                state += ", " + s.t("poll.adm.required")
            await s.term.send("|14%2d|08)|07 %s |08(%d, %s, L%d)|07\n" % (n, esc(p["question"][:50]), p["votes"], state, p["min_level"]))
        raw = (await s.prompt("poll.adm.cmds", 8)).strip().upper()
        if not raw:
            return
        if raw == "N":
            await _new_poll(s)
            continue
        cmd, num = raw[0], raw[1:].strip()
        pick = _pick(num, min(len(polls), 99)) if cmd in "CDRP" else None
        if pick is None:
            continue
        p = polls[pick]
        if cmd == "C":
            db.set_poll_closed(p["id"], not p["closed"])
            s.server.audit("%s %s poll #%d" % (s.user["handle"], "reopened" if p["closed"] else "closed", p["id"]))
        elif cmd == "P":
            db.set_poll_required(p["id"], not p["required"])
            s.server.audit("%s set poll #%d required=%s" % (s.user["handle"], p["id"], not p["required"]))
        elif cmd == "R":
            await _show_results(s, p)
            await s.pause()
        elif cmd == "D" and await s.confirm("poll.adm.del", default=False, q=esc(p["question"][:50])):
            db.delete_poll(p["id"])
            s.server.audit("%s deleted poll #%d: %s" % (s.user["handle"], p["id"], p["question"]))
            await s.say("poll.adm.deleted")


# --- BBS-Liste ---------------------------------------------------------------------
def _bbs_line(n: int, b: Dict[str, Any]) -> str:
    return "|14%3d|08)|07 |15%-28s|07 |11%s|08:%d|07\n" % (n, esc(b["name"][:28]), esc(b["host"][:30]), b["port"])


async def _bbs_details(s, b: Dict[str, Any]) -> None:
    art = s.theme.screen("bbs_detail", s.lang, s.term.columns) if s.term.ansi else None
    if art:                                  # das Bild des Themes; |XN Name, |XH Adresse, |XP Port, |XS Sysop, |XW Software, |XD Info, |XA Eingetragen von
        fields = {"XN": b["name"], "XH": b["host"], "XP": b["port"], "XS": b["sysop"] or "-", "XW": b["software"] or "-",
                  "XD": b["description"] or "-", "XA": b.get("adder") or "-"}
        await s.term.send("|CL" + art + "|07", {**s.ctx(), **fields})
        await s.pause()
        return
    await s.say("bbs.detail", name=esc(b["name"]), host=esc(b["host"]), port=b["port"], sysop=esc(b["sysop"] or "-"),
                software=esc(b["software"] or "-"), desc=esc(b["description"] or "-"), adder=esc(b.get("adder") or "-"))
    await s.pause()


async def _ask_bbs(s) -> Optional[Tuple[str, str, int, str, str, str]]:
    name = clean_text(await s.prompt("bbs.add.name", 40))
    if not name:
        return None
    host = clean_text(await s.prompt("bbs.add.host", 80)).lower()
    if not valid_host(host):
        await s.say("bbs.add.badhost")
        return None
    raw = (await s.prompt("bbs.add.port", 5)).strip()
    if raw and not (raw.isdigit() and 1 <= int(raw) <= 65535):
        await s.say("bbs.add.badport")
        return None
    port = int(raw) if raw else 23
    sysop = clean_text(await s.prompt("bbs.add.sysop", 30))
    software = clean_text(await s.prompt("bbs.add.software", 30))
    desc = clean_text(await s.prompt("bbs.add.desc", 70))
    return name, host, port, sysop, software, desc


async def _add_bbs(s) -> None:
    db, cfg = s.server.db, s.server.config
    is_sysop = s.level >= 200
    if not is_sysop and s.level < cfg.bbslist_level:
        await s.say("bbs.add.level")
        return
    if db.count_bbs() >= BBS_MAX:
        await s.say("bbs.add.full")
        return
    if not is_sysop and db.count_bbs("pending", s.user["id"]) >= BBS_PENDING_PER_USER:
        await s.say("bbs.add.toomany", n=BBS_PENDING_PER_USER)
        return
    entry = await _ask_bbs(s)
    if not entry:
        return
    status = "ok" if is_sysop or not cfg.bbslist_approval else "pending"
    if db.add_bbs(*entry, s.user["id"], status) is None:
        await s.say("bbs.add.dup")
        return
    s.server.audit("%s added BBS %s:%d (%s)" % (s.user["handle"], entry[1], entry[2], status))
    await s.say("bbs.add.done" if status == "ok" else "bbs.add.pending")


async def _dial(s, b: Dict[str, Any]) -> None:
    """Die gewählte BBS per Telnet anrufen, wenn der Sysop es erlaubt (Schalter, Stufe, nur öffentliche Adressen)."""
    from .outbound import dial, public_address
    cfg = s.server.config
    if not cfg.bbslist_dial:
        await s.say("bbs.dial.off")
        return await s.pause()
    if s.level < cfg.bbslist_dial_level:
        await s.say("bbs.dial.level")
        return await s.pause()
    if not await s.confirm("bbs.dial.ask", default=False, name=esc(b["name"]), host=esc(b["host"]), port=b["port"]):
        return
    state, address = await public_address(b["host"], b["port"])
    if state != "ok":
        await s.say("bbs.dial.private" if state == "private" else "bbs.dial.unresolved", host=esc(b["host"]))
        return await s.pause()
    await dial(s, b["host"], b["port"], "cp437", connect_to=address, source="bbslist")


def _bar_line(n: int, b: Dict[str, Any]) -> str:
    return "|14%3d|07  |15%s|07 |11%s|08:%d" % (n + 1, listview.field(b["name"], 28), listview.field(b["host"], 40, pad=False),
                                                b["port"])


async def _bbslist_bar(s) -> None:
    """Die Liste als Lightbar im Rahmen: Enter = Details, A = vorschlagen, S = suchen, C = Suche löschen, Q = zurück."""
    db = s.server.db
    query, start = "", 0
    while True:
        rows = db.list_bbs("ok", query)
        if not rows:
            await s.say("bbs.none")
            if query:
                query = ""
                continue
            return
        info = s.t("bbs.bar.info", n=len(rows)) + (s.t("bbs.bar.query", q=esc(query)) if query else "")
        layout = listview.Layout("head_bbslist", s.t("bbs.bar.title"), s.t("bbs.bar.columns"), (info,))
        event, i = await listview.pick(s, len(rows), lambda n: [_bar_line(n, rows[n])], header=s.t("bbs.title", n=len(rows), page=1, pages=1) + "\n",
                                       hint=s.t("bbs.bar.hint") + (s.t("bbs.bar.hint.dial") if s.server.config.bbslist_dial else ""), keys="ASCD", start=start, layout=layout)
        start = i
        if event == "back":
            return
        if event == "A":
            await _add_bbs(s)
        elif event == "S":
            await s.term.send("|CL")
            query = clean_text(await s.prompt("bbs.search", 40))
            start = 0
        elif event == "C":
            query, start = "", 0
        elif event == "D":
            await _dial(s, rows[i])
        elif event == "enter":
            await _bbs_details(s, rows[i])


@action("bbslist")
async def bbslist(s, arg: str) -> None:
    db = s.server.db
    s.activity = "bbs list"
    if listview.enabled(s) and db.list_bbs("ok", ""):
        return await _bbslist_bar(s)
    query, page = "", 0
    while True:
        rows = db.list_bbs("ok", query)
        pages = max(1, (len(rows) + BBS_PAGE - 1) // BBS_PAGE)
        page = min(page, pages - 1)
        await s.say("bbs.title", n=len(rows), page=page + 1, pages=pages)
        if not rows:
            await s.say("bbs.none")
        for n, b in enumerate(rows[page * BBS_PAGE:(page + 1) * BBS_PAGE], page * BBS_PAGE + 1):
            await s.term.send(_bbs_line(n, b))
        raw = (await s.prompt("bbs.cmds", 40)).strip()
        key = raw.upper()
        if key in ("Q", "0"):
            return
        if not raw or key == "N":
            page = (page + 1) % pages
        elif key == "P":
            page = (page - 1) % pages
        elif key == "A":
            await _add_bbs(s)
        elif key.startswith("S"):
            query = clean_text(raw[1:]) if len(raw) > 1 else clean_text(await s.prompt("bbs.search", 40))
            page = 0
        elif key == "C":
            query, page = "", 0
        elif key.startswith("D") and (pick := _pick(raw[1:], len(rows))) is not None:
            await _dial(s, rows[pick])
        elif (pick := _pick(raw, len(rows))) is not None:
            await _bbs_details(s, rows[pick])


def _dialout_lines(n: int, b: Dict[str, Any]) -> List[str]:
    """Eintrag im Anruf-Bildschirm: darunter blass Software, Sysop und Beschreibung, soweit eingetragen."""
    about = " · ".join(str(x) for x in (b.get("software"), b.get("sysop"), b.get("description")) if x)
    return [_bar_line(n, b)] + (["     |08" + listview.field(about, 68, pad=False)] if about else [])


async def _dialout_pick(s, rows, start: int) -> Tuple[str, int]:
    """Eine Wahl im Anruf-Bildschirm: `enter` (anrufen), `back` (auflegen) oder `Z` (bleiben)."""
    if listview.enabled(s):
        layout = listview.Layout("head_dialout", s.t("dialout.title"), s.t("bbs.bar.columns"), (s.t("dialout.info"),))
        return await listview.pick(s, len(rows), lambda n: _dialout_lines(n, rows[n]), header=s.t("dialout.plain") + "\n",
                                   hint=s.t("dialout.hint"), keys="Z", start=start, layout=layout)
    await s.say("dialout.plain")
    for n, b in enumerate(rows, 1):
        await s.term.send(_bbs_line(n, b))
    raw = (await s.prompt("dialout.cmds", 4)).strip()
    if raw.upper() == "Z":
        return "Z", 0
    pick = _pick(raw, len(rows))
    return ("enter", pick) if pick is not None else ("back", 0)


@action("dialout")
async def dialout(s, arg: str) -> None:
    """Anruf-Bildschirm, gedacht für das Menü `logoff`: eine BBS aus der Liste anrufen, auflegen oder doch bleiben.

    Erscheint nur, wenn der Anrufer anwählen darf und die Liste Einträge hat; sonst läuft die Abmeldung wie gewohnt."""
    cfg = s.server.config
    if not s.user or not cfg.bbslist_dial or s.level < cfg.bbslist_dial_level:
        return
    s.activity = "bbs list"
    start = 0
    while True:
        rows = s.server.db.list_bbs("ok", "")
        if not rows:
            return
        event, i = await _dialout_pick(s, rows, start)
        if event == "back":
            await s.term.send("|CL")
            return
        if event == "Z":
            s.stay = True
            return
        start = i
        await s.term.send("|CL")
        await _dial(s, rows[start])


@action("adm_bbslist")
async def adm_bbslist(s, arg: str) -> None:
    if s.level < 200:
        return
    db = s.server.db
    s.activity = "bbs list admin"
    status = "pending"
    while True:
        rows = db.list_bbs(status)[:99]
        await s.head("head_bbslist", "bbs.adm.title", keep=True, state=s.t("bbs.adm." + status), n=len(rows))
        if not rows:
            await s.say("bbs.none")
        for n, b in enumerate(rows, 1):
            await s.term.send(_bbs_line(n, b))
        raw = (await s.prompt("bbs.adm.cmds", 8)).strip().upper()
        if not raw:
            return
        if raw == "V":
            status = "ok" if status == "pending" else "pending"
            continue
        if raw == "N":
            await _add_bbs(s)
            continue
        cmd = raw[0]
        pick = _pick(raw[1:], len(rows)) if cmd in "ADI" else None
        if pick is None:
            continue
        b = rows[pick]
        if cmd == "I":
            await _bbs_details(s, b)
        elif cmd == "A" and b["status"] != "ok":
            db.set_bbs_status(b["id"], "ok")
            s.server.audit("%s approved BBS %s:%d" % (s.user["handle"], b["host"], b["port"]))
            await s.say("bbs.adm.approved")
        elif cmd == "D" and await s.confirm("bbs.adm.del", default=False, name=esc(b["name"])):
            db.delete_bbs(b["id"])
            s.server.audit("%s deleted BBS %s:%d" % (s.user["handle"], b["host"], b["port"]))
            await s.say("bbs.adm.deleted")


# --- Top-Listen ------------------------------------------------------------
TOP = 10


def toplist_data(db, level: int, uid: int) -> List[Tuple[str, List[Tuple[str, int]]]]:
    """(Überschrift-Schlüssel, Zeilen) der sechs Listen, nur aus Bereichen, die `level`/`uid` sehen darf."""
    users = [u for u in db.list_users() if u["pw_hash"] != "!" and not u["locked"]]
    callers = sorted(((u["handle"], u["call_count"]) for u in users if u["call_count"]), key=lambda x: (-x[1], x[0].casefold()))
    posters = db.top_posters([a["id"] for a in db.areas(level, uid)], TOP)
    files = db.master_files(level, uid, 20000)
    loaders = sorted(((u["handle"], u["dl_files"]) for u in users if u["dl_files"]), key=lambda x: (-x[1], x[0].casefold()))
    posted = dict(db.top_posters([a["id"] for a in db.areas(level, uid)], 100000))
    per_call = sorted(((u["handle"], round(posted[u["handle"]] / u["call_count"], 1)) for u in users
                       if u["call_count"] and posted.get(u["handle"])), key=lambda x: (-x[1], x[0].casefold()))
    handles = {u["id"]: u["handle"] for u in users}
    uploads = Counter(handles[f["uploader_id"]] for f in files if f["uploader_id"] in handles)
    loaded = sorted(((f["name"], f["downloads"]) for f in files if f["downloads"]), key=lambda x: (-x[1], x[0].casefold()))
    return [("top.callers", callers[:TOP]), ("top.posters", posters),
            ("top.uploaders", uploads.most_common(TOP)), ("top.files", loaded[:TOP]),
            ("top.loaders", loaders[:TOP]), ("top.percall", per_call[:TOP])]


def toplist_text(db, theme, lang: str, level: int) -> str:
    """Die Listen als Anzeigedatei mit Pipe-Codes, so wie ein Anrufer mit `level` sie sähe."""
    out = [theme.t(lang, "top.title")]
    for key, rows in toplist_data(db, level, 0):
        if rows:
            out.append(theme.t(lang, key))
            out += ["|08%3d. |15%s|11%6s|07" % (n, esc(name[:30].ljust(30)), count) for n, (name, count) in enumerate(rows, 1)]
    return "\n".join(out) + "|07\n"


TOP_NAMES = {"anrufe": "top.callers", "calls": "top.callers", "nachrichten": "top.posters", "messages": "top.posters",
             "uploads": "top.uploaders", "dateien": "top.files", "files": "top.files", "downloads": "top.loaders",
             "schnitt": "top.percall", "percall": "top.percall"}


@action("toplists")
async def toplists(s, arg: str) -> None:
    """Die Top-Listen (nur aus sichtbaren Bereichen); mit `toplists:uploads` nur eine davon."""
    lists = toplist_data(s.server.db, s.level, s.user["id"])
    only = TOP_NAMES.get(arg.strip().lower())
    if only:
        lists = [(k, r) for k, r in lists if k == only]
    await s.head("head_toplists", "top.title", clear=True)
    for key, rows in lists:
        if not rows and not only:
            continue
        await s.say(key)
        for n, (name, count) in enumerate(rows, 1):
            await s.term.send("|08%3d. |15%s|11%6s|07\n" % (n, esc(name[:30].ljust(30)), count))
        if not rows:
            await s.say("stats.none")
        await s.pause()
