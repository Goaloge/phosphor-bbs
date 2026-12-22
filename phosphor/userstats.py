"""Statistiken als Menübefehle für Anrufer: Auslastung, Tageswerte, Aufkommen, Systeminfo, Stufen, Jahre, letzte Uploads.

Gezählt wird nur, was die BBS selbst gespeichert hat. Bretter und Dateien nur, soweit der Anrufer sie sehen darf."""
from __future__ import annotations

import time
from typing import Any, List

from . import __version__
from .files import human
from .menus import action
from .terminal import esc

BAR = 40


def _num(arg: str, default: int, low: int, high: int) -> int:
    return min(high, max(low, int(arg))) if arg.strip().isdigit() else default


async def _bars(s, rows: List[tuple]) -> None:
    """Zeilen (Beschriftung, Wert) mit Balken; der größte Wert füllt die volle Breite."""
    top = max([v for _, v in rows] or [0]) or 1
    width = max(10, min(BAR, s.term.columns - 30))
    char = "█" if s.term.ansi else "#"
    for label, value in rows:
        bar = char * (max(1, value * width // top) if value else 0)
        await s.term.send("|11%-20s |10%s|07 %s%d\n" % (label[:20], bar, "" if bar else " ", value))


def _visible_areas(s) -> List[Any]:
    return s.server.db.areas(s.level, s.user["id"])


def _count(s, sql: str, *args: Any) -> int:
    return s.server.db.conn.execute(sql, args).fetchone()[0]


@action("usage")
async def usage(s, arg: str) -> None:
    """Anrufe nach Uhrzeit der letzten N Tage (Vorgabe 30)."""
    days = _num(arg, 30, 1, 3650)
    hours = [0] * 24
    for (at,) in s.server.db.conn.execute("SELECT at FROM calls WHERE at>=?", (int(time.time()) - days * 86400,)):
        hours[time.localtime(at).tm_hour] += 1
    await s.head("head_stats", "stats.usage", clear=True, keep=True, n=days)
    await _bars(s, [("%02d:00" % h, v) for h, v in enumerate(hours)])
    await s.pause()


@action("daystats")
async def daystats(s, arg: str) -> None:
    """Anrufe, Nachrichten und neue Benutzer je Tag (Vorgabe 14 Tage)."""
    days = _num(arg, 14, 1, 60)
    await s.head("head_stats", "stats.days", clear=True, keep=True, n=days)
    now = time.localtime()
    ids = [a["id"] for a in _visible_areas(s)] or [0]
    marks = ",".join("?" * len(ids))
    for back in range(days):
        lo = int(time.mktime((now.tm_year, now.tm_mon, now.tm_mday - back, 0, 0, 0, 0, 0, -1)))
        hi = int(time.mktime((now.tm_year, now.tm_mon, now.tm_mday - back + 1, 0, 0, 0, 0, 0, -1)))
        await s.say("stats.days.row", day=time.strftime("%d.%m.%Y", time.localtime(lo)),
                    calls=_count(s, "SELECT COUNT(*) FROM calls WHERE at>=? AND at<?", lo, hi),
                    msgs=_count(s, "SELECT COUNT(*) FROM messages WHERE deleted=0 AND created>=? AND created<? "
                                   "AND area_id IN (%s)" % marks, lo, hi, *ids),
                    users=_count(s, "SELECT COUNT(*) FROM users WHERE system=0 AND pw_hash!='!' AND created>=? AND created<?", lo, hi))
    await s.pause()


@action("msgstats")
async def msgstats(s, arg: str) -> None:
    """Die Bretter mit den meisten Nachrichten der letzten N Tage (Vorgabe 30)."""
    days = _num(arg, 30, 1, 3650)
    since = int(time.time()) - days * 86400
    rows = [(a["name"], _count(s, "SELECT COUNT(*) FROM messages WHERE deleted=0 AND created>=? AND area_id=?", since, a["id"]))
            for a in _visible_areas(s)]
    rows = sorted((r for r in rows if r[1]), key=lambda r: (-r[1], r[0].casefold()))
    await s.head("head_stats", "stats.msgs", clear=True, keep=True, n=days, total=sum(v for _, v in rows))
    await _bars(s, [(esc(n), v) for n, v in rows[:15]])
    if not rows:
        await s.say("stats.none")
    await s.pause()


@action("sysinfo")
async def sysinfo(s, arg: str) -> None:
    cfg = s.server.config
    up = int(time.time() - s.server.started)
    rows = [("sys.name", esc(cfg.bbs_name)), ("sys.sysop", esc(cfg.sysop_name)), ("sys.software", "Phosphor BBS " + __version__),
            ("sys.uptime", "%dd %02d:%02d" % (up // 86400, up % 86400 // 3600, up % 3600 // 60)),
            ("sys.online", len(s.server.nodes)),
            ("sys.users", _count(s, "SELECT COUNT(*) FROM users WHERE locked=0 AND system=0 AND pw_hash!='!'")),
            ("sys.calls", _count(s, "SELECT COUNT(*) FROM calls")),
            ("sys.msgs", _count(s, "SELECT COUNT(*) FROM messages WHERE deleted=0")),
            ("sys.files", _count(s, "SELECT COUNT(*) FROM files WHERE status='ok'"))]
    await s.head("head_sysinfo", "sys.title", clear=True)
    for key, value in rows:
        await s.term.send("|11%-18s|15%s|07\n" % (s.t(key), value))
    await s.pause()


@action("levels")
async def levels_overview(s, arg: str) -> None:
    """Die Stufen aus dem Stufen-Editor mit ihren Grenzen; die eigene ist markiert."""
    table = s.server.config.levels
    mine = table.row(s.level).get("level")          # row() liest die Datei bei Bedarf neu
    await s.head("head_ranks", "levels.title", keep=True, clear=True, level=s.level)
    if not table.rows:
        await s.say("levels.none")
    for row in table.rows:
        parts = [s.t("levels." + key, n=row[key]) for key in ("daily_minutes", "calls_per_day", "daily_messages", "daily_download_mb")
                 if row.get(key)]
        await s.term.send("%s|15%3d  |11%-20s |07%s|07\n" % ("|14>" if row["level"] == mine else " ", row["level"],
                                                             esc(str(row.get("name", "")))[:20], ", ".join(parts)))
    await s.pause()


@action("yearstats")
async def yearstats(s, arg: str) -> None:
    """Ein Kalenderjahr, Monat für Monat (Vorgabe: das laufende)."""
    year = _num(arg, time.localtime().tm_year, 1980, 2100)
    calls, msgs = [], []
    ids = [a["id"] for a in _visible_areas(s)] or [0]
    marks = ",".join("?" * len(ids))
    for month in range(1, 13):
        lo = int(time.mktime((year, month, 1, 0, 0, 0, 0, 0, -1)))
        hi = int(time.mktime((year, month + 1, 1, 0, 0, 0, 0, 0, -1)))
        calls.append(("%02d/%d" % (month, year), _count(s, "SELECT COUNT(*) FROM calls WHERE at>=? AND at<?", lo, hi)))
        msgs.append(("%02d/%d" % (month, year), _count(s, "SELECT COUNT(*) FROM messages WHERE deleted=0 AND created>=? "
                                                          "AND created<? AND area_id IN (%s)" % marks, lo, hi, *ids)))
    await s.head("head_stats", "stats.year.calls", clear=True, keep=True, year=year, total=sum(v for _, v in calls))
    await _bars(s, calls)
    await s.pause()
    await s.say("stats.year.msgs", year=year, total=sum(v for _, v in msgs))
    await _bars(s, msgs)
    await s.pause()


@action("lastuploads")
async def lastuploads(s, arg: str) -> None:
    """Die zuletzt hochgeladenen Dateien (Vorgabe 100), neueste zuerst."""
    from .files import browse, listed
    rows = listed(s, s.server.db.master_files(s.level, s.user["id"], _num(arg, 100, 1, 500)))
    if not rows:
        await s.say("stats.none")
        return await s.pause()
    await browse(s, s.t("stats.uploads"), rows)
