"""Daten für die Übersichtsseite der Steuer-Oberfläche: Zahlen, letzte Anrufer, wer ist online und was Aufmerksamkeit braucht."""
from __future__ import annotations

import importlib.util
import shutil
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import archives, control
from .config import Config

BACKUP_WARN_DAYS = 7
CERT_WARN_DAYS = 30
DISK_WARN_MB = 500
ORDER = {"bad": 0, "warn": 1, "info": 2}


def cert_days_left(path: Path, now: Optional[float] = None) -> Optional[int]:
    """Tage bis zum Ablauf eines PEM-Zertifikats (negativ = abgelaufen). None, wenn openssl fehlt oder die Datei nicht lesbar ist."""
    exe = shutil.which("openssl")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "x509", "-enddate", "-noout", "-in", str(path)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    line = out.stdout.strip()
    if out.returncode != 0 or not line.startswith("notAfter="):
        return None
    try:
        end = datetime.strptime(line[len("notAfter="):].replace("  ", " ").strip(), "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    now = time.time() if now is None else now
    return int((end.timestamp() - now) // 86400)


def backup_age_days(base: Path, now: Optional[float] = None) -> Optional[float]:
    """Alter der neuesten Sicherung in Tagen, None wenn es keine gibt."""
    folder = Path(base) / "data" / "backups"
    try:
        newest = max(p.stat().st_mtime for p in folder.glob("*.tar.gz"))
    except (OSError, ValueError):
        return None
    now = time.time() if now is None else now
    return max(0.0, (now - newest) / 86400)


def attention(base: Path, cfg: Config, counts: Dict[str, Any], now: Optional[float] = None) -> List[Dict[str, Any]]:
    """Was der Sysop wissen sollte. Jeder Eintrag: level (bad/warn/info), text, tab (Reiter, der hilft, oder None)."""
    now = time.time() if now is None else now
    out: List[Dict[str, Any]] = []

    def add(level: str, text: str, tab: Optional[str] = None) -> None:
        out.append({"level": level, "text": text, "tab": tab})

    from .events import parse, read_state
    try:
        entries = parse((Path(base) / "config" / "events.json").read_text(encoding="utf-8"))
    except OSError:
        entries = []
    except ValueError as exc:
        entries = []
        add("bad", "events.json ist fehlerhaft, es läuft kein Ereignis: %s" % exc, "tools")
    state = read_state(base)
    failed = [e["name"] for e in entries if e.get("enabled", True) and state.get(e["name"], {}).get("status") == "failed"]
    if failed:
        add("warn", "Ereignis fehlgeschlagen: %s. Unter „Werkzeuge“ steht der Grund." % ", ".join(failed[:5]), "tools")
    if cfg.email_verify and not (cfg.relay_host and cfg.relay_from):
        add("warn", "Die E-Mail-Bestätigung ist eingeschaltet, aber es ist kein Mail-Relay eingetragen. Neue Benutzer bekommen "
                    "dann ohne Code die Startstufe.", "config")
    tls_on = bool(cfg.tls_port or cfg.web_tls or cfg.nntp_tls)
    if tls_on:
        cert = Path(cfg.tls_cert)
        cert = cert if cert.is_absolute() else Path(base) / cert
        if not cert.exists():
            add("bad", "TLS ist eingeschaltet, aber das Zertifikat fehlt (%s). Unter „Werkzeuge“ lässt es sich erzeugen." % cfg.tls_cert, "tools")
        else:
            days = cert_days_left(cert, now)
            if days is not None and days < 0:
                add("bad", "Das TLS-Zertifikat ist seit %d Tagen abgelaufen." % -days, "tools")
            elif days is not None and days < CERT_WARN_DAYS:
                add("warn", "Das TLS-Zertifikat läuft in %d Tagen ab." % days, "tools")
    if cfg.host not in ("127.0.0.1", "localhost", "::1") and not (cfg.tls_port or cfg.ssh_port):
        add("info", "Die BBS ist im Netz erreichbar, aber nur über unverschlüsseltes Telnet. Passwörter laufen im Klartext. "
                    "Für Zugriff aus dem Internet SSH oder TLS einschalten.", "config")
    if cfg.ssh_port and importlib.util.find_spec("asyncssh") is None:
        add("warn", "SSH ist eingestellt, aber das Python-Paket asyncssh fehlt (pip install asyncssh). Ohne startet SSH nicht.")
    if cfg.web_port and cfg.web_host not in ("127.0.0.1", "localhost", "::1"):
        add("info", "Das Web-Terminal ist von außen erreichbar. Stelle einen Reverse-Proxy mit TLS davor.", "config")
    if cfg.block_countries.strip():
        from . import geoblock
        lack = geoblock.CountryBlock(base, cfg.block_countries).missing()
        if lack:
            add("warn", "Für gesperrte Länder fehlen die Adresslisten (%s). Sie sperren erst, wenn die Listen da sind: "
                        "python3 -m phosphor countries %s --dir %s" % (", ".join(c.upper() for c in lack), " ".join(lack), base), "config")
    lacking = archives.missing(cfg.archivers)
    if lacking:
        add("warn", archives.missing_hint(lacking))
    age = backup_age_days(base, now)
    if age is None:
        add("info", "Es gibt noch keine Sicherung.", "tools")
    elif age > BACKUP_WARN_DAYS:
        add("warn", "Die letzte Sicherung ist %d Tage alt." % int(age), "tools")
    if counts.get("pending_files"):
        add("info", "%d Upload(s) warten auf Freigabe (im Sysop-Menü der BBS unter Dateien)." % counts["pending_files"])
    if counts.get("pending_bbs"):
        add("info", "%d Vorschlag/Vorschläge für die BBS-Liste warten auf Prüfung." % counts["pending_bbs"], "bbs")
    try:
        free_mb = shutil.disk_usage(str(Path(base) if Path(base).exists() else Path(base).parent)).free // (1024 * 1024)
    except OSError:
        free_mb = None
    if free_mb is not None and free_mb < DISK_WARN_MB:
        add("warn", "Auf dem Datenträger sind nur noch %d MB frei." % free_mb)
    out.sort(key=lambda e: ORDER[e["level"]])
    return out


def counts_and_recent(db, now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else now
    today = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    one = lambda sql, *a: db.conn.execute(sql, a).fetchone()[0]       # noqa: E731
    counts = {
        "users": db.count_users(),
        "messages": one("SELECT COUNT(*) FROM messages WHERE deleted=0"),
        "files": one("SELECT COUNT(*) FROM files WHERE status='ok'"),
        "calls_today": one("SELECT COUNT(*) FROM calls WHERE at>=?", int(today)),
        "pending_files": one("SELECT COUNT(*) FROM files WHERE status='pending'"),
        "pending_bbs": one("SELECT COUNT(*) FROM bbs_list WHERE status='pending'"),
    }
    return {"counts": counts, "recent": db.recent_calls(8)}


PORT_KEYS = ("port", "tls_port", "ssh_port", "web_port", "nntp_port", "smtp_port", "pop3_port", "ftp_port")


def reach(cfg: Config, timeout: float = 0.25) -> Dict[str, bool]:
    """Antwortet der Port gerade? Ein kurzer Verbindungsversuch auf diesem Rechner (ohne etwas zu senden), je eingestelltem Port."""
    out: Dict[str, bool] = {}
    for key in PORT_KEYS:
        port = int(getattr(cfg, key, 0) or 0)
        if not port:
            continue
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=timeout):
                out[key] = True
        except OSError:
            out[key] = False
    return out


def online(base: Path) -> Dict[str, Any]:
    return control.read_online(base)
