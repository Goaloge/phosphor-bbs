"""Lokaler Login: einmalige Tickets, mit denen sich der Sysop am eigenen Rechner ohne Passwort anmelden kann.

Wer Dateien im Instanz-Ordner anlegen darf, kann ohnehin die Datenbank ändern (`passwd`, GUI). Ein Ticket ist deshalb nur der
bequeme Weg dorthin: Es entsteht als Datei in `data/local/` (nur lesbar für den Besitzer), gilt 60 Sekunden, kann genau einmal
eingelöst werden und wird nur als SHA-256 gespeichert. Die BBS löst Tickets ausschließlich für Verbindungen von diesem Rechner
(Loopback) ein, nie über das Netz. Wer nur die Telnet-/Web-Ports erreicht, kann keine Datei anlegen und hat nie ein Ticket.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

TTL = 60                                      # Sekunden, die ein Ticket gilt
MAX_PENDING = 20                              # mehr offene Tickets gibt es nie (Aufräumen läuft bei jedem Anlegen)
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{20,64}")


def is_loopback(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1") or ip.startswith("::ffff:127.")


def folder(base: Path) -> Path:
    return Path(base) / "data" / "local"


def _digest(token: str) -> str:
    return hashlib.sha256(("phosphor-local:" + token).encode("utf-8")).hexdigest()


def _sweep(d: Path, now: float) -> int:
    """Abgelaufene Tickets löschen; liefert die Zahl der noch gültigen."""
    alive = 0
    for f in d.glob("*.json"):
        try:
            if json.loads(f.read_text(encoding="utf-8")).get("expires", 0) < now:
                f.unlink()
            else:
                alive += 1
        except (OSError, ValueError):
            try:
                f.unlink()
            except OSError:
                pass
    return alive


def create(base: Path, user_id: int, now: Optional[float] = None) -> str:
    """Neues Ticket für ein Konto anlegen und den Klartext zurückgeben (nur hier, nie auf der Platte)."""
    now = time.time() if now is None else now
    d = folder(base)
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    if _sweep(d, now) >= MAX_PENDING:
        raise RuntimeError("Zu viele offene Tickets. Bitte kurz warten.")
    token = secrets.token_urlsafe(24)
    path = d / (_digest(token) + ".json")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"uid": int(user_id), "expires": now + TTL}, fh)
    return token


def pending(base: Path) -> bool:
    """Gibt es überhaupt ein offenes Ticket? (billig: ohne Ticket verzögert die BBS keine Verbindung)"""
    try:
        return any(Path(folder(base)).glob("*.json"))
    except OSError:
        return False


def consume(base: Path, token: str, now: Optional[float] = None) -> Optional[int]:
    """Ticket einlösen. Liefert die Konto-ID oder None (unbekannt, abgelaufen, schon benutzt). Ein Ticket gilt nur einmal."""
    now = time.time() if now is None else now
    if not isinstance(token, str) or not TOKEN_RE.fullmatch(token):
        return None
    path = folder(base) / (_digest(token) + ".json")
    claimed = path.with_suffix(".used")
    try:
        os.rename(str(path), str(claimed))          # atomar: nur einer gewinnt, auch bei zwei gleichzeitigen Versuchen
    except OSError:
        return None
    try:
        data: Dict[str, Any] = json.loads(claimed.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    finally:
        try:
            claimed.unlink()
        except OSError:
            pass
    if data.get("expires", 0) < now or not isinstance(data.get("uid"), int):
        return None
    return data["uid"]


def pick_user(db, cfg, name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Konto für den lokalen Login: der genannte Benutzer, sonst der Sysop aus der Konfiguration, sonst der erste Sysop."""
    if name:
        user = db.get_user_by_handle(name)
        return user if user and not user["locked"] and user["pw_hash"] != "!" else None
    user = db.get_user_by_handle(cfg.sysop_name)
    if user and not user["locked"]:
        return user
    for u in db.list_users():
        if u["level"] >= 200 and not u["locked"] and not u["system"] and u["pw_hash"] != "!":
            return u
    return None
