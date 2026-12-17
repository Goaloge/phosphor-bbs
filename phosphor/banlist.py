"""Gesperrte Benutzernamen und E-Mail-Adressen (Muster mit * und ?), aus Textdateien in config/.

`banned_names.txt` und `banned_emails.txt`: ein Muster pro Zeile, `#` beginnt einen Kommentar. Groß-/Kleinschreibung
spielt keine Rolle, `*` steht für beliebig viele, `?` für ein Zeichen. Beispiele: `*admin*`, `sysop*`, `*@mailinator.com`.
Die Dateien werden bei Änderung neu gelesen.
"""
from __future__ import annotations

import fnmatch
import re
import time
from pathlib import Path
from typing import Dict, List, Tuple

NAMES = {"names": "banned_names.txt", "emails": "banned_emails.txt"}
MAX_PATTERNS = 5000
MAX_FILE = 1 << 20
MAX_PATTERN = 100
CHECK_EVERY = 5.0


def parse_pattern(text: str) -> str:
    """Prüft ein Muster und liefert es in Kleinbuchstaben; ValueError bei Unbrauchbarem."""
    pat = text.strip().casefold()
    if not pat:
        raise ValueError("leer")
    if len(pat) > MAX_PATTERN or not pat.isprintable():
        raise ValueError("ungültig")
    if pat.replace("*", "") == "":
        raise ValueError("würde alles sperren")
    return pat


def parse_text(text: str) -> Tuple[List[str], int]:
    pats: List[str] = []
    errors = 0
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        try:
            pats.append(parse_pattern(body))
        except ValueError:
            errors += 1
        if len(pats) >= MAX_PATTERNS:
            break
    return pats, errors


class BanLists:
    def __init__(self, config_dir: Path):
        self.dir = Path(config_dir)
        self._pats: Dict[str, List[str]] = {"names": [], "emails": []}
        self._stamp: Dict[str, Tuple[float, int]] = {}
        self._checked = float("-inf")

    def _refresh(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._checked < CHECK_EVERY:
            return
        self._checked = now
        for which, fn in NAMES.items():
            p = self.dir / fn
            try:
                st = p.stat()
                stamp = (st.st_mtime, st.st_size)
            except OSError:
                stamp = (0.0, -1)
            if self._stamp.get(which) == stamp:
                continue
            self._stamp[which] = stamp
            if stamp[1] < 0 or stamp[1] > MAX_FILE:
                self._pats[which] = []
                continue
            try:
                self._pats[which], _ = parse_text(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                self._pats[which] = []

    def banned(self, which: str, value: str) -> bool:
        self._refresh()
        v = (value or "").strip().casefold()
        if not v:
            return False
        return any(fnmatch.fnmatchcase(v, pat) for pat in self._pats.get(which, ()))

    def name_banned(self, handle: str) -> bool:
        return self.banned("names", handle)

    def email_banned(self, email: str) -> bool:
        return self.banned("emails", email)


_EMAIL_RE = re.compile(r"^[^@\s|]{1,64}@[^@\s|]{1,255}\.[A-Za-z]{2,}$")


def valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.match(value))
