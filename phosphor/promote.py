"""Aufstieg durch Nutzung: Wer die Bedingungen einer höheren Stufe erfüllt, bekommt sie beim nächsten Anruf.

Die Bedingungen stehen bei den Stufen (`need_calls`, `need_posts`, `need_uploads`, `need_days`; alle angegebenen müssen erfüllt
sein). `promote_max` begrenzt, wie hoch man so kommt; Sysop-Stufen (ab 200) sind nie erreichbar. Es wird nur befördert, nie
herabgestuft. Stufen ohne Bedingung werden nie von selbst vergeben."""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from . import levels, points
from .actions import action
from .terminal import esc

log = logging.getLogger("phosphor")
NEEDS = (("need_calls", "calls"), ("need_posts", "posts"), ("need_uploads", "uploads"), ("need_points", "points"), ("need_days", "days"))
PERKS = ("daily_minutes", "daily_download_mb", "daily_messages", "calls_per_day", "ratio_factor", "ratio_start_mb",
         "timebank_max_minutes")
TOP = 199                                                      # darüber beginnt der Sysop


def stats(db, user: Dict[str, Any]) -> Dict[str, int]:
    posts = db.conn.execute("SELECT COUNT(*) FROM messages WHERE from_id=? AND deleted=0", (user["id"],)).fetchone()[0]
    return {"calls": user["call_count"], "posts": posts, "uploads": user["up_files"], "points": user.get("points", 0),
            "days": max(0, int((time.time() - user["created"]) // 86400))}


def ladder(cfg) -> List[Dict[str, Any]]:
    """Die Stufen, die man sich erarbeiten kann (mit Bedingung und höchstens `promote_max`)."""
    table = getattr(cfg, "levels", None)
    if table is None:
        return []
    table._refresh()
    top = min(cfg.promote_max, TOP)
    return [r for r in table.rows if r["level"] <= top and any(r.get(k) for k, _ in NEEDS)]


def reachable(cfg, level: int, have: Dict[str, int]) -> Optional[Dict[str, Any]]:
    """Die höchste Stufe über `level`, deren Bedingungen alle erfüllt sind."""
    found = None
    for row in ladder(cfg):
        if row["level"] > level and all(have[name] >= row.get(key, 0) for key, name in NEEDS):
            found = row
    return found


def perks(s, row: Dict[str, Any]) -> List[str]:
    """Was diese Stufe bringt, als kurze Zeilen in der Sprache des Anrufers."""
    cfg, out = s.server.config, []
    for key in PERKS:
        value = levels.pick(cfg, row["level"], key)
        if value is None or (key in ("ratio_factor", "ratio_start_mb", "timebank_max_minutes") and key not in row):
            continue
        out.append("%s: %s" % (s.t("rank.perk." + key), value if value or key.startswith(("ratio", "timebank"))
                               else s.t("rank.unlimited")))
    if row.get("group"):
        out.append("%s: %s" % (s.t("rank.perk.group"), row["group"]))
    if row.get("info"):
        out.append(row["info"])
    return out


def title(row: Dict[str, Any]) -> str:
    return row.get("name") or str(row["level"])


async def check(s) -> bool:
    """Nach der Anmeldung: befördern, wenn die Bedingungen erfüllt sind, und den Benutzer unterrichten."""
    cfg, db, user = s.server.config, s.server.db, s.user
    if not cfg.promote_enabled or not user or user["locked"] or user.get("expires") or user["level"] >= TOP:
        return False
    from . import verify
    if verify.active(cfg) and not user.get("email_verified"):
        return False
    row = reachable(cfg, user["level"], stats(db, user))
    if not row:
        return False
    old = user["level"]
    db.update_user(user["id"], level=row["level"])
    if row.get("group"):
        db.join_groups(user["id"], [row["group"]])
    s.user = db.get_user(user["id"])
    log.info("node %d: %s steigt von Stufe %d auf %d auf", s.node, user["handle"], old, row["level"])
    lines = perks(s, row)
    body = s.t("rank.mail.body", handle=user["handle"], rank=title(row), level=row["level"]) + "\n\n" + \
        "\n".join("- " + line for line in lines)
    sysops = [u for u in db.list_users() if u["level"] >= 200 and not u["locked"] and not u["system"] and u["pw_hash"] != "!"]
    try:
        db.send_mail(sysops[0]["id"] if sysops else user["id"], user["id"], s.t("rank.mail.subject", rank=title(row))[:60],
                     body, from_name=cfg.bbs_name)
    except Exception:                                          # die Post darf den Anruf nie abbrechen
        log.exception("node %d: Aufstiegs-Post fehlgeschlagen", s.node)
    await s.say("rank.up", rank=esc(title(row)), level=row["level"])
    for line in lines:
        await s.term.send("  |15%s|07\n" % esc(line))
    await s.pause()
    return True


@action("ranks")
async def ranks(s, arg: str) -> None:
    """Die Rangtabelle mit Bedingungen, Vorteilen und dem eigenen Stand."""
    rows = ladder(s.server.config)
    cfg = s.server.config
    if cfg.points_enabled:
        gives = ", ".join("%s %d" % (s.t("rank.act." + a), points.value(cfg, a)) for a in points.ACTIONS if points.value(cfg, a))
        await s.say("rank.points.title")
        await s.term.send("|07%s\n" % gives)
    if not cfg.promote_enabled or not rows:
        if cfg.points_enabled:
            await s.say("rank.points.you", points=s.server.db.get_user(s.user["id"])["points"])
        else:
            await s.say("rank.none")
        return await s.pause()
    have = stats(s.server.db, s.server.db.get_user(s.user["id"]))
    await s.head("head_ranks", "rank.title", keep=True)
    await s.say("rank.you", level=s.level, calls=have["calls"], posts=have["posts"], uploads=have["uploads"], points=have["points"], days=have["days"])
    await s.say("rank.header")
    used = 6
    for row in rows:
        if used >= max(8, s.term.height - 5):
            await s.pause()
            used = 0
        mark = "|10*" if s.level >= row["level"] else " "
        need = "".join("%7s" % (row.get(key) or "-") for key, _ in NEEDS)
        await s.term.send("%s|15%-18s|11%4d|07%s|07\n" % (mark, esc(title(row)[:18]), row["level"], need))
        text = ", ".join(perks(s, row))
        while text:                                           # Vorteile umbrochen darunter
            cut = len(text) if len(text) <= 72 else max(1, text.rfind(" ", 0, 72))
            await s.term.send("   |08%s|07\n" % esc(text[:cut].strip()))
            text = text[cut:].strip()
            used += 1
        used += 1
    await s.pause()
