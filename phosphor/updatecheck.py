"""Hinweis auf neue Versionen: fragt die Release-Seite des Projekts auf GitHub nach der neuesten Version.

Gesendet wird nur eine anonyme GET-Anfrage mit dem Programmnamen; nichts von der BBS, den Anrufern oder dem Rechner.
Das Ergebnis wird zwischengespeichert (zwölf Stunden), Fehler (kein Netz, Zugriffsgrenze) bleiben still. Es wird nichts
heruntergeladen oder installiert."""
import json
import os
import re
import threading
import time
import urllib.request
from typing import Any, Dict, Optional, Tuple

REPO = "Goaloge/phosphor-bbs"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
PAGE = "https://github.com/%s/releases/latest" % REPO
MAX_AGE = 12 * 3600
RETRY = 1800                      # nach einem Fehlschlag frühestens in einer halben Stunde noch einmal


def parse(version: str) -> Optional[Tuple[int, ...]]:
    """'v0.36.1' -> (0, 36, 1); None, wenn es keine Versionsnummer ist."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(version or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest: str, current: str) -> bool:
    a, b = parse(latest), parse(current)
    return bool(a and b and a > b)


def fetch(timeout: float = 5.0) -> Dict[str, Any]:
    """Neueste veröffentlichte Version. Löst bei Netzfehlern eine Ausnahme aus."""
    if os.environ.get("PHOSPHOR_NO_UPDATE_CHECK"):                          # für Tests und Rechner ohne Netz
        raise OSError("Abfrage abgeschaltet")
    req = urllib.request.Request(API, headers={"User-Agent": "phosphor-bbs", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:                  # nur https://api.github.com
        data = json.loads(r.read(200000).decode("utf-8"))
    tag = str(data.get("tag_name") or "")
    if parse(tag) is None:
        raise ValueError("keine Versionsnummer")
    url = str(data.get("html_url") or "")
    return {"tag": tag, "url": url if url.startswith("https://github.com/%s/" % REPO) else PAGE}


class Checker:
    """Hält das letzte Ergebnis und aktualisiert es bei Bedarf im Hintergrund (blockiert nie die Oberfläche)."""

    def __init__(self, current: str, enabled, fetcher=None, clock=time.time):
        self.current, self.enabled, self.fetcher, self.clock = current, enabled, fetcher, clock
        self.result: Optional[Dict[str, Any]] = None
        self.checked = 0.0                      # wann zuletzt versucht
        self.ok = False
        self._busy = False
        self._lock = threading.Lock()

    def _run(self) -> None:
        try:
            result = (self.fetcher or fetch)()
            ok = True
        except Exception:
            result, ok = None, False
        with self._lock:
            if ok:
                self.result = result
            self.ok, self.checked, self._busy = ok, self.clock(), False

    def poll(self, wait: bool = False) -> Dict[str, Any]:
        """Stand für die Oberfläche: {'enabled', 'latest', 'newer', 'url'}. Startet bei Bedarf eine Abfrage."""
        if not self.enabled():
            return {"enabled": False, "newer": False}
        with self._lock:
            age = self.clock() - self.checked
            due = not self._busy and (age > (MAX_AGE if self.ok else RETRY) or self.checked == 0.0)
            if due:
                self._busy = True
        if due:
            t = threading.Thread(target=self._run, daemon=True)
            t.start()
            if wait:
                t.join()
        with self._lock:
            r = dict(self.result) if self.result else None
        if not r:
            return {"enabled": True, "newer": False}
        return {"enabled": True, "newer": is_newer(r["tag"], self.current), "latest": r["tag"].lstrip("v"), "url": r["url"]}
