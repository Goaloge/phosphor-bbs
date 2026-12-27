"""E-Mail-Bestätigung: Ein sechsstelliger Code geht per Mail an die Adresse des Benutzers.

Ablauf: Bei der Registrierung bekommt das neue Konto zunächst nur `verify_level`. Wer den Code eingibt, erhält
`new_user_level`. Der Code wird nie im Klartext gespeichert (nur als Hash), nie ins Log geschrieben, läuft nach
`verify_minutes` ab und verfällt nach 5 Fehlversuchen. Neue Codes sind pro Konto und Tag begrenzt und haben eine
Wartezeit. Gesendet wird über dasselbe SMTP-Relay wie die E-Mails der Benutzer (`relay_host`, `relay_from`).
"""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
from typing import Any, Dict, Optional

from .mailgw import ADDR_RE, send_via_relay
from .menus import action

log = logging.getLogger("phosphor.verify")

COOLDOWN_SECONDS = 60          # frühestens so lange nach dem letzten Code ein neuer
PROMPT_TRIES = 3               # Eingaben pro Aufruf, bevor die Frage endet


def active(cfg) -> bool:
    """Bestätigung ist nur an, wenn sie eingeschaltet ist UND Mail verschickt werden kann."""
    return bool(cfg.email_verify and cfg.relay_host and cfg.relay_from)


def reset_active(cfg) -> bool:
    return bool(cfg.password_reset) and active(cfg)


async def reset_password(s, name: str) -> None:
    """Vergessenes Passwort: Code an die bestätigte Adresse, dann neues Passwort.

    Nach außen sieht es für jeden Namen gleich aus, damit sich so keine Konten erraten lassen. Sysops und Konten
    ohne bestätigte Adresse bekommen keine Mail."""
    from . import auth
    cfg, db = s.server.config, s.server.db
    user = db.get_user_by_handle(name)
    if user and (not user["email_verified"] or user["locked"] or user["level"] >= 200 or user["pw_hash"] == "!"):
        user = None
    if user:
        task = asyncio.ensure_future(send_code(s, user, "reset"))        # nicht warten: die Dauer verriete das Konto
        _sending.add(task)
        task.add_done_callback(_sending.discard)
    await s.say("reset.sent")
    for _ in range(PROMPT_TRIES):
        raw = (await s.prompt("verify.ask.reset", 12)).strip()
        if not raw:
            return
        if user and db.check_verify_code(user["id"], raw) == "ok":
            break
        await s.say("reset.bad")
    else:
        return
    await s.say_password_rules()
    for _ in range(3):
        new = await s.prompt("pw.new", 64, mask=True)
        problem = auth.password_problem(cfg, new)
        if problem:
            await s.say(problem[0], **problem[1])
            continue
        if new != await s.prompt("pw.new2", 64, mask=True):
            await s.say("reg.pw.mismatch")
            continue
        db.set_password(user["id"], await s.hash_password(new))
        db.update_user(user["id"], failed_logins=0)
        s.server.audit("password reset by e-mail for %s from %s" % (user["handle"], s.ip))
        return await s.say("reset.done")


_sending: set = set()


def new_code() -> str:
    return "%06d" % secrets.randbelow(1000000)


async def send_code(s, user: Dict[str, Any], kind: str = "verify") -> str:
    """Neuen Code erzeugen und mailen. Ergebnis: `sent`, `limit`, `wait`, `noaddr` oder `fail`."""
    cfg, db = s.server.config, s.server.db
    addr = (user.get("email") or "").strip()
    if not ADDR_RE.fullmatch(addr):
        return "noaddr"
    now = int(time.time())
    key = "u%d" % user["id"]
    day = time.strftime("%Y-%m-%d")
    used = int(db.kv_get("verify", "%s:%s" % (key, day)) or 0)
    if used >= cfg.verify_daily:
        return "limit"
    last = int(db.kv_get("verify", "%s:last" % key) or 0)
    if now - last < COOLDOWN_SECONDS:
        return "wait"
    db.kv_set("verify", "%s:%s" % (key, day), str(used + 1))      # Versuche zählen, auch wenn der Versand scheitert
    db.kv_set("verify", "%s:last" % key, str(now))
    code = new_code()
    lang = user.get("lang") or cfg.default_lang
    subject = s.server.theme.t(lang, kind + ".mail.subject", bbs=cfg.bbs_name)[:78]
    body = s.server.theme.t(lang, kind + ".mail.body", handle=user["handle"], code=code, bbs=cfg.bbs_name,
                            minutes=cfg.verify_minutes)
    db.set_verify_code(user["id"], code, now + cfg.verify_minutes * 60)
    try:
        await asyncio.get_running_loop().run_in_executor(
            None, lambda: send_via_relay(cfg, addr, subject, body, cfg.relay_from, cfg.bbs_name, bare=True))
    except Exception as e:                                          # der Code steht nirgends im Log, nur der Fehlertyp
        db.clear_verify_code(user["id"])
        log.warning("Bestätigungs-Mail an Konto %d fehlgeschlagen: %s", user["id"], type(e).__name__)
        return "fail"
    log.info("Bestätigungs-Mail an Konto %d gesendet", user["id"])
    return "sent"


async def _prompt_code(s, user: Dict[str, Any]) -> bool:
    """Code abfragen. `R` schickt einen neuen, Enter beendet die Frage. True, wenn bestätigt."""
    cfg, db = s.server.config, s.server.db
    for _ in range(PROMPT_TRIES + 3):
        raw = (await s.prompt("verify.ask", 12)).strip()
        if not raw:
            await s.say("verify.later")
            return False
        if raw.lower() == "r":
            result = await send_code(s, user)
            await s.say("verify.send." + result)
            if result not in ("sent",):
                return False
            continue
        result = db.check_verify_code(user["id"], raw)
        if result == "ok":
            return await _confirmed(s, user)
        await s.say("verify.code." + result)
        if result in ("expired", "locked", "none"):
            return False
    return False


async def _confirmed(s, user: Dict[str, Any]) -> bool:
    cfg, db = s.server.config, s.server.db
    fresh = db.get_user(user["id"])
    if fresh["level"] == min(cfg.verify_level, cfg.new_user_level) and fresh["level"] < cfg.new_user_level:
        db.update_user(user["id"], level=cfg.new_user_level)         # nur das Startkonto wird befördert, nie ein höheres
    s.user = db.get_user(user["id"])
    await s.say("verify.ok", level=s.user["level"])
    log.info("node %d: E-Mail von %s bestätigt", s.node, s.user["handle"])
    return True


async def offer(s) -> bool:
    """Direkt nach der Registrierung: Code senden und abfragen. Wer jetzt nicht bestätigt, kann es im Profil (B) nachholen."""
    user = s.user
    await s.say("verify.sending", email=_esc(user["email"]))
    result = await send_code(s, user)
    await s.say("verify.send." + result)
    if result != "sent":
        return False
    return await _prompt_code(s, user)


def _esc(text: str) -> str:
    from .terminal import esc
    return esc(text)


@action("verify_email")
async def verify_email(s, arg: str) -> None:
    """Profil: E-Mail-Adresse bestätigen (Code anfordern und eingeben)."""
    cfg, db = s.server.config, s.server.db
    user = db.get_user(s.user["id"])
    if not active(cfg):
        await s.say("verify.off")
        return await s.pause()
    if user["email_verified"]:
        await s.say("verify.already")
        return await s.pause()
    pending = bool(user["verify_hash"]) and user["verify_expires"] >= time.time() and user["verify_tries"] < db.MAX_VERIFY_TRIES
    if pending:
        await s.say("verify.pending")                                # ein gültiger Code liegt schon vor: erst den eingeben
    else:
        await s.say("verify.sending", email=_esc(user["email"] or "-"))
        result = await send_code(s, user)
        await s.say("verify.send." + result)
        if result != "sent":
            return await s.pause()
    await _prompt_code(s, db.get_user(user["id"]))
    await s.pause()
