"""E-Mails an den Sysop: Hinweis bei einer neuen Anmeldung und ein regelmäßiger Statistik-Bericht.

Gesendet wird über dasselbe SMTP-Relay wie die übrigen Mails (`relay_host`, `relay_from`) an `report_email`.
E-Mail-Adresse, Klarname und IP-Adresse der Anrufer stehen absichtlich nicht in den Mails.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import smtplib
import time
from typing import Optional

from . import __version__
from .mailgw import send_via_relay

log = logging.getLogger("phosphor.report")
RETRY = 3600
_tasks: set = set()

TEXT = {
    "de": {"new.subject": "Neuer Benutzer: {handle}",
           "new.body": "Auf {bbs} hat sich jemand neu registriert.\n\nHandle: {handle}\nOrt: {location}\nVerbindung: {via}\nZeit: {when}\n\nAlles Weitere steht in deiner Post in der BBS.",
           "subject": "{bbs}: Statistik der letzten {days} Tage",
           "period": "Zeitraum: {a} bis {b}", "calls": "Anrufe", "newusers": "Neue Benutzer", "msgs": "Neue Nachrichten",
           "uploads": "Neue Dateien", "pending": "Dateien warten auf Freigabe", "total": "Stand insgesamt",
           "users": "Benutzer", "files": "Dateien", "allmsgs": "Nachrichten", "free": "Freier Platz", "boards": "Aktivste Bretter"},
    "en": {"new.subject": "New user: {handle}",
           "new.body": "Somebody registered on {bbs}.\n\nHandle: {handle}\nPlace: {location}\nConnection: {via}\nTime: {when}\n\nEverything else is in your mail on the BBS.",
           "subject": "{bbs}: statistics for the last {days} days",
           "period": "Period: {a} to {b}", "calls": "Calls", "newusers": "New users", "msgs": "New messages",
           "uploads": "New files", "pending": "Files waiting for approval", "total": "Totals",
           "users": "Users", "files": "Files", "allmsgs": "Messages", "free": "Free space", "boards": "Busiest boards"},
}


def _text(cfg) -> dict:
    return TEXT["en" if cfg.default_lang == "en" else "de"]


def ready(cfg) -> bool:
    return bool(cfg.report_email and cfg.relay_host and cfg.relay_from)


async def _send(cfg, subject: str, body: str) -> bool:
    subject = "".join(c for c in subject if c.isprintable())[:120]
    try:
        await asyncio.get_running_loop().run_in_executor(
            None, lambda: send_via_relay(cfg, cfg.report_email, subject, body, cfg.relay_from, cfg.bbs_name, bare=True))
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        log.warning("Bericht-Mail nicht gesendet: %s", exc)
        return False
    return True


def _spawn(coro) -> None:
    task = asyncio.get_running_loop().create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def new_user(cfg, user, via: str) -> None:
    """Nach einer Registrierung; wartet nicht auf den Mailserver."""
    if not cfg.notify_email_new_user or not ready(cfg):
        return
    t = _text(cfg)
    body = t["new.body"].format(bbs=cfg.bbs_name, handle=user["handle"], location=user.get("location") or "-",
                                via=via, when=time.strftime("%d.%m.%Y %H:%M"))
    _spawn(_send(cfg, t["new.subject"].format(handle=user["handle"]), body))


def compose(server, now: int):
    cfg, t = server.config, _text(server.config)
    since = now - cfg.report_days * 86400
    q = lambda sql, *a: server.db.conn.execute(sql, a).fetchall()       # noqa: E731
    one = lambda sql, *a: server.db.conn.execute(sql, a).fetchone()[0]  # noqa: E731
    day = lambda at: time.strftime("%d.%m.%Y", time.localtime(at))      # noqa: E731
    people = "u.system=0 AND u.pw_hash!='!'"
    new = [r[0] for r in q("SELECT handle FROM users u WHERE %s AND created>=? ORDER BY created" % people, since)]
    lines = [t["period"].format(a=day(since), b=day(now)), "",
             "%s: %d" % (t["calls"], one("SELECT COUNT(*) FROM calls WHERE at>=?", since)),
             "%s: %d%s" % (t["newusers"], len(new), " (%s)" % ", ".join(new[:20]) if new else ""),
             "%s: %d" % (t["msgs"], one("SELECT COUNT(*) FROM messages WHERE deleted=0 AND created>=?", since)),
             "%s: %d" % (t["uploads"], one("SELECT COUNT(*) FROM files WHERE status='ok' AND uploaded>=?", since)),
             "%s: %d" % (t["pending"], one("SELECT COUNT(*) FROM files WHERE status='pending'"))]
    boards = q("SELECT a.name, COUNT(*) AS n FROM messages m JOIN msg_areas a ON a.id=m.area_id "
               "WHERE m.deleted=0 AND m.created>=? GROUP BY a.id ORDER BY n DESC, a.name LIMIT 5", since)
    if boards:
        lines += ["", t["boards"] + ":"] + ["  %4d  %s" % (n, name) for name, n in boards]
    lines += ["", t["total"] + ":",
              "  %s: %d" % (t["users"], one("SELECT COUNT(*) FROM users u WHERE %s" % people)),
              "  %s: %d" % (t["allmsgs"], one("SELECT COUNT(*) FROM messages WHERE deleted=0")),
              "  %s: %d" % (t["files"], one("SELECT COUNT(*) FROM files WHERE status='ok'")),
              "  %s: %.1f GB" % (t["free"], shutil.disk_usage(str(server.base_dir)).free / 1024 ** 3),
              "", "Phosphor BBS %s" % __version__]
    return t["subject"].format(bbs=cfg.bbs_name, days=cfg.report_days), "\n".join(lines)


async def send_report(server, now: int) -> bool:
    subject, body = compose(server, now)
    if not await _send(server.config, subject, body):
        return False
    server.db.kv_set("report", "last", str(now))
    server.audit("statistics sent by e-mail")
    return True


def tick(server, now: Optional[float] = None) -> None:
    """Vom Planer regelmäßig aufgerufen; nach einem Fehler neuer Versuch erst in einer Stunde."""
    cfg = server.config
    if cfg.report_days <= 0 or not ready(cfg):
        return
    now = int(now or time.time())
    last = int(server.db.kv_get("report", "last") or 0)
    if last and now - last < cfg.report_days * 86400:
        return
    if now - getattr(server, "report_tried", 0) < RETRY:
        return
    server.report_tried = now
    _spawn(send_report(server, now))
