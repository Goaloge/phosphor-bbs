"""Zahlen für den Reiter „Monitor“ der Übersicht (nur lesend) und die Kennung, unter der Anrufer gezählt werden.

Gespeichert wird keine IP-Adresse, sondern ein gekürzter HMAC mit einem Schlüssel, den nur diese Instanz kennt.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PERIODS = (7, 30, 90)
KEEP_DAYS = 90


def who(base: Path, ip: str) -> str:
    path = Path(base) / "data" / "monitor.salt"
    try:
        key = path.read_bytes()
    except OSError:
        key = b""
    if len(key) < 16:
        key = os.urandom(32)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return hmac.new(key, ip.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:16]


def _midnight(now: float, back: int = 0) -> int:
    t = time.localtime(now)
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday - back, 0, 0, 0, 0, 0, -1)))


def _nodelists(base: Path, names: List[str]) -> List[Dict[str, Any]]:
    """Je Netz die neueste Nodelist (data/ftn[/nets/<name>]/nodelist)."""
    out = []
    for n, name in enumerate(names):
        folder = Path(base) / "data" / "ftn" / ("" if n == 0 else "nets/%s" % name) / "nodelist"
        try:
            files = [(p.stat().st_mtime, p.stat().st_size, p.name) for p in folder.iterdir()
                     if p.is_file() and not p.name.startswith(".")]
        except OSError:
            continue
        if files:
            at, size, file = max(files)
            out.append({"network": name, "file": file, "at": int(at), "size": size})
    return out


def report(base: Path, db, days: int = 30, now: Optional[float] = None) -> Dict[str, Any]:
    from .ftn import FtnConfig
    now = time.time() if now is None else now
    days = days if days in PERIODS else 30
    first = _midnight(now, days - 1)
    q = lambda sql, *a: db.conn.execute(sql, a).fetchall()           # noqa: E731
    one = lambda sql, *a: db.conn.execute(sql, a).fetchone()[0]      # noqa: E731
    daily = []
    for i in range(days):
        lo, hi = _midnight(now, days - 1 - i), _midnight(now, days - 2 - i) if i < days - 1 else int(now) + 1
        daily.append({"day": time.strftime("%Y-%m-%d", time.localtime(lo)),
                      "connections": one("SELECT COUNT(*) FROM connections WHERE at>=? AND at<?", lo, hi),
                      "logins": one("SELECT COUNT(*) FROM connections WHERE user_id IS NOT NULL AND at>=? AND at<?", lo, hi)})
    average = one("SELECT AVG(ended-at) FROM connections WHERE user_id IS NOT NULL AND ended IS NOT NULL AND at>=?", first)
    totals = {
        "connections": sum(d["connections"] for d in daily),
        "logins": sum(d["logins"] for d in daily),
        "addresses": one("SELECT COUNT(DISTINCT who) FROM connections WHERE at>=?", first),
        "rejected": one("SELECT COALESCE(SUM(n),0) FROM rejected WHERE day>=?", daily[0]["day"]),
        "dropped": one("SELECT COUNT(*) FROM connections WHERE user_id IS NULL AND ended IS NOT NULL AND at>=?", first),
        "seconds": int(average or 0),
        "users": one("SELECT COUNT(*) FROM users WHERE system=0 AND pw_hash!='!' AND created>=?", first),
    }
    main = FtnConfig.load(Path(base) / "config" / "ftn.json")
    configs = [main] + list(main.networks)
    names = [c.name or "Hauptnetz" for c in configs]
    network_of = {str(l.address): names[n] for n, c in enumerate(configs) for l in c.links}
    nets: Dict[str, Dict[str, Any]] = {}
    for address, files, size, last in q("SELECT address, SUM(files), SUM(bytes), MAX(at) FROM received WHERE at>=? GROUP BY address", first):
        name = network_of.get(address, address)
        row = nets.setdefault(name, {"network": name, "files": 0, "bytes": 0, "last": 0})
        row["files"] += files
        row["bytes"] += size
        row["last"] = max(row["last"], last)
    return {
        "days": daily, "totals": totals, "period": days,
        "networks": sorted(nets.values(), key=lambda r: -r["files"]),
        "downloads": [{"name": r[0], "count": r[1]} for r in q(
            "SELECT name, downloads FROM files WHERE status='ok' AND downloads>0 ORDER BY downloads DESC, name LIMIT 10")],
        "nodelists": _nodelists(base, names),
        "sessions": [{"at": r[0], "name": r[1], "via": r[2], "ended": r[3]} for r in q(
            "SELECT c.at, u.handle, c.via, c.ended FROM connections c LEFT JOIN users u ON u.id=c.user_id "
            "ORDER BY c.id DESC LIMIT 15")],
    }
