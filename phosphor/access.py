"""Gruppen und Ratios: wer darf wie viel herunterladen, welche Zusatzlimits gelten.

Guthaben (Credits) in Byte: `ratio_start_mb` für alle + verdientes Guthaben aus Uploads (Größe x Faktor, erst nach
Freigabe) + Korrekturen des Sysops - bezahlte Downloads. Gratis sind Sysop (Stufe 200+), Benutzer und Gruppen mit
"ratio_free" sowie Dateibereiche mit "free_dl". Ist `ratio_enabled` aus, wird nichts abgebucht, Uploads zählen aber.
"""
from __future__ import annotations

from typing import Any, Dict, List

from . import points
from . import levels

MB = 1048576


def groups_of(db, user_id: int) -> List[Dict[str, Any]]:
    return db.user_groups(user_id)


def group_extras(db, user_id: int) -> Dict[str, int]:
    gs = db.user_groups(user_id)
    return {"minutes": sum(g["extra_minutes"] for g in gs), "dl_mb": sum(g["extra_dl_mb"] for g in gs)}


def ratio_exempt(db, user: Dict[str, Any]) -> bool:
    if user["level"] >= 200 or user.get("ratio_free"):
        return True
    return any(g["ratio_free"] for g in db.user_groups(user["id"]))


def factor_for(cfg, db, user: Dict[str, Any]) -> int:
    """Benutzerwert vor Gruppenwert (höchster) vor Standard."""
    if user.get("ratio_factor") is not None:
        return user["ratio_factor"]
    values = [g["ratio_factor"] for g in db.user_groups(user["id"]) if g["ratio_factor"] is not None]
    return max(values) if values else levels.pick(cfg, user["level"], "ratio_factor")


def balance(cfg, db, user_id: int) -> int:
    """Aktuelles Guthaben in Byte (frisch aus der Datenbank, kann durch Korrekturen negativ sein)."""
    row = db.get_user(user_id)
    return (levels.pick(cfg, row["level"], "ratio_start_mb") if row else cfg.ratio_start_mb) * MB + (row["credits"] if row else 0)


def award_upload(cfg, db, user_id: int, size: int) -> int:
    """Verbucht einen freigegebenen Upload; gibt das gutgeschriebene Guthaben zurück."""
    user = db.get_user(user_id)
    if user is None or user["system"]:
        return 0
    credit = size * max(0, factor_for(cfg, db, user))
    db.record_upload(user_id, size, credit)
    return credit


def download_cost(cfg, db, user: Dict[str, Any], files: List[Dict[str, Any]]) -> int:
    """Wie viel Guthaben kosten diese Dateien? 0 bei ausgeschaltetem Ratio, Befreiung oder Gratis-Bereichen."""
    if not cfg.ratio_enabled or ratio_exempt(db, user):
        return 0
    return sum(f["size"] for f in files if not f.get("free_dl"))


def charge_download(cfg, db, user: Dict[str, Any], files: List[Dict[str, Any]]) -> None:
    db.record_download(user["id"], sum(f["size"] for f in files), len(files), download_cost(cfg, db, user, files))
    points.give(cfg, db, user["id"], "download", len(files))
