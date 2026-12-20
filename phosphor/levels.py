"""Rechte und Limits pro Sicherheitsstufe (wie der „Security Level Editor“ bei Mystic).

`config/levels.json` ist eine Liste von Stufen, jede mit `level` (Zahl) und beliebigen der Werte unten. Für einen Benutzer
gilt der Eintrag mit der **höchsten Stufe, die höchstens so hoch ist wie seine eigene**. Ein fehlender Wert heißt: es gilt die
allgemeine Einstellung aus bbs.json. Die Reihenfolge der Vorrangs ist also: Benutzer → Stufe → allgemein (Gruppen kommen dazu).

Beispiel: `[{"level": 10, "name": "Neu", "daily_minutes": 30}, {"level": 20, "name": "Mitglied", "daily_minutes": 120}]`.
Gibt es die Datei nicht, ändert sich nichts."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Schlüssel -> (kleinster, größter Wert); alle ganze Zahlen außer start_menu/name (Text)
NUMBERS = {
    "daily_minutes": (0, 1440),            # Minuten pro Tag (0 = unbegrenzt)
    "daily_download_mb": (0, 10_000_000),  # Download-MB pro Tag
    "daily_messages": (0, 100_000),        # Nachrichten pro Tag
    "calls_per_day": (0, 1000),            # Anrufe pro Tag (0 = unbegrenzt)
    "ratio_factor": (0, 100),              # Upload-Faktor
    "ratio_start_mb": (0, 100_000),        # Start-Guthaben
    "timebank_max_minutes": (0, 100_000),  # größtes Time-Bank-Guthaben
    "need_calls": (0, 1_000_000),          # Aufstieg: so viele Anrufe
    "need_posts": (0, 1_000_000),          # ... Nachrichten
    "need_uploads": (0, 1_000_000),        # ... Uploads
    "need_points": (0, 100_000_000),       # ... Punkte
    "need_days": (0, 36_500),              # ... Tage seit der Anmeldung
}
TEXTS = {"name": 40, "start_menu": 30, "group": 24, "info": 60}
MAX_LEVELS = 100
CHECK_EVERY = 3.0


def clean(entries: Any) -> List[Dict[str, Any]]:
    """Prüft eine Liste; ValueError mit verständlichem Text bei Fehlern. Liefert sie nach Stufe sortiert."""
    if not isinstance(entries, list):
        raise ValueError("Erwartet wird eine Liste von Stufen.")
    out: List[Dict[str, Any]] = []
    seen = set()
    for n, e in enumerate(entries[:MAX_LEVELS], 1):
        if not isinstance(e, dict):
            raise ValueError("Zeile %d: kein Eintrag." % n)
        lv = e.get("level")
        if isinstance(lv, bool) or not isinstance(lv, int) or not 0 <= lv <= 255:
            raise ValueError("Zeile %d: Die Stufe muss eine Zahl von 0 bis 255 sein." % n)
        if lv in seen:
            raise ValueError("Die Stufe %d kommt doppelt vor." % lv)
        seen.add(lv)
        row: Dict[str, Any] = {"level": lv}
        for k, (lo, hi) in NUMBERS.items():
            v = e.get(k)
            if v is None or v == "":
                continue
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise ValueError("Stufe %d, %s: ganze Zahl von %d bis %d erwartet." % (lv, k, lo, hi))
            row[k] = v
        for k, mx in TEXTS.items():
            v = e.get(k)
            if v is None or v == "":
                continue
            if not isinstance(v, str) or len(v) > mx or not v.isprintable():
                raise ValueError("Stufe %d, %s: Text bis %d Zeichen erwartet." % (lv, k, mx))
            if k == "start_menu" and not all(c.isalnum() or c == "_" for c in v):
                raise ValueError("Stufe %d: Das Start-Menü darf nur Buchstaben, Ziffern und _ enthalten." % lv)
            row[k] = v
        out.append(row)
    return sorted(out, key=lambda r: r["level"])


class Levels:
    """Liest config/levels.json und gibt je Stufe die Werte zurück. Fehlerhafte Dateien werden ignoriert (und gemeldet)."""

    def __init__(self, base: Path):
        self.path = Path(base) / "config" / "levels.json"
        self.rows: List[Dict[str, Any]] = []
        self.error = ""
        self._stamp: Optional[tuple] = None
        self._checked = float("-inf")

    def _refresh(self) -> None:
        now = time.monotonic()
        if now - self._checked < CHECK_EVERY:
            return
        self._checked = now
        try:
            st = self.path.stat()
            stamp = (st.st_mtime, st.st_size)
        except OSError:
            self.rows, self.error, self._stamp = [], "", None
            return
        if stamp == self._stamp:
            return
        self._stamp = stamp
        try:
            self.rows = clean(json.loads(self.path.read_text(encoding="utf-8")))
            self.error = ""
        except (OSError, ValueError) as exc:
            self.rows, self.error = [], str(exc)

    def row(self, level: int) -> Dict[str, Any]:
        """Der Eintrag, der für diese Stufe gilt (leer, wenn keiner)."""
        self._refresh()
        found: Dict[str, Any] = {}
        for r in self.rows:
            if r["level"] <= level:
                found = r
            else:
                break
        return found

    def get(self, level: int, key: str) -> Any:
        return self.row(level).get(key)


def pick(cfg: Any, level: int, key: str) -> Any:
    """Wert für `key`: der der Stufe, sonst die allgemeine Einstellung `cfg.<key>`."""
    lv = getattr(cfg, "levels", None)
    v = lv.get(level, key) if lv is not None else None
    return getattr(cfg, key, 0) if v is None else v          # calls_per_day gibt es nur hier: ohne Eintrag unbegrenzt (0)
