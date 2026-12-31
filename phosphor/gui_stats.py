"""Abfragen für die Reiter der Übersicht: Statistik, Live-Netz und Ereignisse (nur lesend)."""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import control

DAYS = 14
LOG_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (\w+) ([\w.]+): (.*)$")


def _midnight(now: float, back: int = 0) -> int:
    t = time.localtime(now)
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday - back, 0, 0, 0, 0, 0, -1)))


def stats(db, now: Optional[float] = None) -> Dict[str, Any]:
    """Anrufe und Nachrichten je Tag, Anmeldungen je Stunde, die Fleißigsten und die größten Bretter."""
    now = time.time() if now is None else now
    q = lambda sql, *a: db.conn.execute(sql, a).fetchall()           # noqa: E731
    one = lambda sql, *a: db.conn.execute(sql, a).fetchone()[0]      # noqa: E731
    first = _midnight(now, DAYS - 1)
    days: List[Dict[str, Any]] = []
    for i in range(DAYS):
        lo, hi = _midnight(now, DAYS - 1 - i), _midnight(now, DAYS - 2 - i) if i < DAYS - 1 else int(now) + 1
        days.append({"day": time.strftime("%Y-%m-%d", time.localtime(lo)),
                     "calls": one("SELECT COUNT(*) FROM calls WHERE at>=? AND at<?", lo, hi),
                     "messages": one("SELECT COUNT(*) FROM messages WHERE deleted=0 AND created>=? AND created<?", lo, hi),
                     "users": one("SELECT COUNT(*) FROM users WHERE system=0 AND pw_hash!='!' AND created>=? AND created<?", lo, hi)})
    hours = [0] * 24
    for (at,) in q("SELECT at FROM calls WHERE at>=?", _midnight(now, 29)):
        hours[time.localtime(at).tm_hour] += 1
    top_users = [dict(handle=r[0], calls=r[1]) for r in q(
        "SELECT u.handle, u.call_count FROM users u WHERE u.system=0 AND u.pw_hash!='!' AND u.call_count>0 "
        "ORDER BY u.call_count DESC, u.handle LIMIT 5")]
    top_areas = [dict(name=r[0], messages=r[1]) for r in q(
        "SELECT a.name, COUNT(m.id) AS n FROM msg_areas a JOIN messages m ON m.area_id=a.id AND m.deleted=0 "
        "GROUP BY a.id ORDER BY n DESC, a.name LIMIT 5")]
    return {
        "days": days, "hours": hours, "top_users": top_users, "top_areas": top_areas,
        "totals": {"users": db.count_users(), "calls": one("SELECT COUNT(*) FROM calls"),
                   "messages": one("SELECT COUNT(*) FROM messages WHERE deleted=0"),
                   "files": one("SELECT COUNT(*) FROM files WHERE status='ok'"),
                   "areas": one("SELECT COUNT(*) FROM msg_areas"),
                   "calls_period": sum(d["calls"] for d in days), "messages_period": sum(d["messages"] for d in days),
                   "since": first},
    }


def _count(folder: Path, pattern: str = "*") -> int:
    try:
        return sum(1 for p in folder.rglob(pattern) if p.is_file() and not p.name.startswith(".") and p.name not in ("index.json", "dropped.json"))
    except OSError:
        return 0


def network(base: Path, db) -> Dict[str, Any]:
    """Je Netz: Adresse, Uplinks mit letztem Anruf und die Ordner (eingegangen, im Ausgang, zurückgehalten, abgelegt, defekt)."""
    from .ftn import FtnConfig
    main = FtnConfig.load(Path(base) / "config" / "ftn.json")
    polls = control.read_polls(base)
    out: List[Dict[str, Any]] = []
    for n, cfg in enumerate([main] + list(main.networks)):
        root = Path(base) / "data" / "ftn" / ("" if n == 0 else "nets/%s" % cfg.name)
        links = []
        for l in cfg.links:
            p = polls.get(str(l.address))
            links.append({"name": l.name, "address": str(l.address), "host": l.host, "poll_minutes": l.poll_minutes,
                          "last": None if not p else {"time": p["time"], "text": p["text"], "running": p["running"]}})
        out.append({"name": cfg.title or cfg.name or cfg.domain or "Hauptnetz", "main": n == 0, "address": str(cfg.address or ""), "domain": cfg.domain,
                    "enabled": cfg.enabled, "links": links,
                    "folders": {"inbound": _count(root / "inbound"), "outbound": _count(root / "outbound"),
                                "held": _count(root / "held", "*.pkt"), "other": _count(root / "other"), "bad": _count(root / "bad")}})
    pending = db.conn.execute("SELECT COUNT(*) FROM netmail_out WHERE status='pending'").fetchone()[0]
    return {"enabled": main.any_enabled(), "networks": out, "netmail_pending": pending,
            "held": control.read_held(base), "online": control.read_online(base)["running"]}


def schedule(base: Path, now: Optional[float] = None) -> List[Dict[str, Any]]:
    """Je Uplink: wann zuletzt und in wie vielen Sekunden wieder abgerufen wird (`due_in` None: nur von Hand oder noch nicht geplant)."""
    from .ftn import FtnConfig
    main = FtnConfig.load(Path(base) / "config" / "ftn.json")
    if not main.any_enabled():
        return []
    now = time.time() if now is None else now
    polls, coming = control.read_polls(base, now), control.read_next(base)
    out = []
    for cfg in [main] + list(main.networks):
        for l in cfg.links:
            p, due = polls.get(str(l.address)) or {}, coming.get(str(l.address))
            out.append({"net": cfg.title or cfg.name or cfg.domain or "Hauptnetz", "address": str(l.address), "poll_minutes": l.poll_minutes,
                        "running": bool(p.get("running")), "last": p.get("time"),
                        "due_in": max(0, int(due - now)) if due and l.poll_minutes else None})
    return out


def _tail(path: Path, lines: int = 400, max_bytes: int = 160 * 1024) -> List[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read()
    except OSError:
        return []
    return data.decode("utf-8", "replace").splitlines()[-lines:]


def _kind(logger: str, level: str, text: str) -> str:
    if level in ("WARNING", "ERROR", "CRITICAL"):
        return "Fehler"
    if logger.endswith(("ftn", "binkp", "tic", "freq")) or "poll" in logger:
        return "Netz"
    if logger.endswith("audit"):
        return "Verwaltung"
    if re.search(r"Verbindung|getrennt|angemeldet|logged", text):
        return "Anrufer"
    return "System"


def events(base: Path, limit: int = 80) -> Dict[str, Any]:
    """Die jüngsten Ereignisse aus bbs.log und audit.log, nach Zeit gemischt."""
    rows: List[Dict[str, Any]] = []
    for name in ("bbs.log", "audit.log"):
        for line in _tail(Path(base) / "data" / "logs" / name):
            m = LOG_LINE.match(line)
            if m:
                at, level, logger, text = m.groups()
                rows.append({"time": at, "level": level, "kind": _kind(logger, level, text), "text": text[:300]})
    rows.sort(key=lambda r: r["time"])
    return {"events": rows[-max(1, min(int(limit), 300)):][::-1]}
