"""Punkte für Aktionen: Anruf, Nachricht, Upload, One-Liner, Umfrage, Door. Wie viel es je Aktion gibt, steht in den Einstellungen.

Anruf und Door zählen nur einmal am Tag, und `points_daily_max` deckelt, was man an einem Tag sammeln kann; so lohnt sich
ständiges Anrufen oder Zumüllen nicht."""
from __future__ import annotations

import time
from typing import Any, Optional

ACTIONS = ("call", "time", "read", "post", "upload", "download", "oneliner", "vote", "door")   # Einstellung: points_<Aktion>
TIME_STEP = 600                                                # „time“ zählt je volle zehn Minuten online
ONCE_A_DAY = ("call", "door")
EVENTS = {"login": "call", "message_posted": "post", "file_uploaded": "upload", "oneliner_added": "oneliner"}


def value(cfg, action: str) -> int:
    return max(0, int(getattr(cfg, "points_" + action, 0) or 0))


def award(server, user_id: int, action: str, count: int = 1) -> int:
    """Punkte gutschreiben; liefert, wie viele es wirklich waren."""
    return give(server.config, server.db, user_id, action, count)


def give(cfg, db, user_id: int, action: str, count: int = 1) -> int:
    amount = value(cfg, action) * max(0, count) if cfg.points_enabled else 0
    if not amount:
        return 0
    return db.add_points(user_id, amount, time.strftime("%Y-%m-%d"), cfg.points_daily_max,
                                action if action in ONCE_A_DAY else "")


def on_event(session: Any, event: str, info: dict) -> None:
    """Am Ereignis-Verteiler: aus Anmeldung, Nachricht, Upload und One-Liner werden Punkte."""
    action: Optional[str] = EVENTS.get(event)
    server = getattr(session, "server", None) or getattr(session, "bbs", None)
    user = getattr(session, "user", None)
    if not action or server is None or not user or info.get("status") == "pending":    # wartende Uploads zählen nicht
        return
    got = award(server, user["id"], action)
    if got:
        user["points"] = user.get("points", 0) + got
