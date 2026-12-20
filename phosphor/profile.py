"""Profilfelder: welche Fragen bei der Registrierung und im Profil gestellt werden und wie Eingaben geprüft werden."""
from __future__ import annotations

import contextvars
import re
import time
from typing import Dict, List, Optional, Set, Tuple

from .banlist import valid_email
from .terminal import clean_text

# Feld: (Frage-Text, Beschriftung, größte Länge)
FIELDS: Dict[str, Tuple[str, str, int]] = {
    "real_name": ("reg.realname", "profile.realname", 40),
    "email": ("reg.email", "profile.email", 60),
    "location": ("reg.location", "profile.location", 40),
    "address": ("reg.address", "profile.address", 60),
    "phone": ("reg.phone", "profile.phone", 20),
    "birthdate": ("reg.birthdate", "profile.birthdate", 10),
    "gender": ("reg.gender", "profile.gender", 10),
    "zipcode": ("reg.zipcode", "profile.zipcode", 10),
    "mobile": ("reg.mobile", "profile.mobile", 20),
    "user_note": ("reg.usernote", "profile.usernote", 60),
}
# Einstellungen, die bei der Registrierung mitgefragt werden können (stehen mit in `reg_fields`, nie Pflicht)
PREFS = ("theme", "screen", "protocol", "hotkeys", "editor", "msg_index", "date_format", "tagline")
PROFILE_PREFS = ("editor", "msg_index", "date_format")      # ohne eigenen Menüpunkt: auch beim Bearbeiten des Profils
DATE_FORMATS = {"": "%Y-%m-%d", "dmy": "%d.%m.%Y", "mdy": "%m/%d/%Y"}
EDITOR_MODES = ("", "line")
INDEX_MODES = ("", "off")
DATE_FORMAT: "contextvars.ContextVar[str]" = contextvars.ContextVar("date_format", default="")   # je Anruf


def format_time(ts, clock: bool = True) -> str:
    """Zeitpunkt in der Schreibweise, die der Anrufer gewählt hat."""
    fmt = DATE_FORMATS.get(DATE_FORMAT.get(), DATE_FORMATS[""])
    return time.strftime(fmt + (" %H:%M" if clock else ""), time.localtime(ts))


def active_prefs(cfg) -> List[str]:
    return [p for p in dict.fromkeys(cfg.reg_fields) if p in PREFS]


def full_name(first: str, last: str) -> str:
    return " ".join((first + " " + last).split())

_PHONE = re.compile(r"^[0-9+()\-./ ]{3,20}$")
_GENDER = {"m": "m", "male": "m", "mann": "m", "männlich": "m", "f": "f", "w": "f", "female": "f", "weiblich": "f",
           "frau": "f", "x": "x", "d": "x", "divers": "x", "other": "x", "andere": "x"}


def active_fields(cfg) -> List[str]:
    """Die in den Einstellungen gewählten Felder in dieser Reihenfolge; bei Mindestalter gehört das Geburtsdatum dazu."""
    out = [f for f in dict.fromkeys(cfg.reg_fields) if f in FIELDS]
    if cfg.min_age > 0 and "birthdate" not in out:
        out.append("birthdate")
    if _verify_on(cfg) and "email" not in out:                # ohne Adresse kein Code
        out.insert(0, "email")
    return out


def _verify_on(cfg) -> bool:
    return bool(cfg.email_verify and cfg.relay_host and cfg.relay_from)


def required_fields(cfg) -> Set[str]:
    req = {f for f in cfg.reg_required if f in FIELDS}
    if cfg.min_age > 0:
        req.add("birthdate")
    if _verify_on(cfg):
        req.add("email")
    return req


def parse_birthdate(raw: str) -> Optional[str]:
    """`JJJJ-MM-TT` oder `TT.MM.JJJJ` zu `JJJJ-MM-TT`; None, wenn kein gültiges Datum in der Vergangenheit."""
    raw = raw.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", raw) or None
    if m:
        y, mo, d = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", raw)
        if not m:
            return None
        d, mo, y = (int(x) for x in m.groups())
    try:
        when = time.strptime("%04d-%02d-%02d" % (y, mo, d), "%Y-%m-%d")
    except ValueError:
        return None
    now = time.localtime()
    if y < 1900 or (when.tm_year, when.tm_mon, when.tm_mday) > (now.tm_year, now.tm_mon, now.tm_mday):
        return None
    return "%04d-%02d-%02d" % (y, mo, d)


def age_years(birthdate: str, today: Optional[time.struct_time] = None) -> int:
    today = today or time.localtime()
    y, mo, d = (int(x) for x in birthdate.split("-"))
    return today.tm_year - y - ((today.tm_mon, today.tm_mday) < (mo, d))


def normalize(field: str, raw: str) -> Tuple[str, Optional[str]]:
    """Bereinigt eine Eingabe. Rückgabe: (Wert, Fehler-Textschlüssel oder None). Leere Eingabe ist kein Fehler."""
    value = clean_text(raw)[:FIELDS[field][2]] if field != "birthdate" else clean_text(raw)[:20]
    if not value:
        return "", None
    if field == "email":
        return (value, None) if valid_email(value) else ("", "reg.email.bad")
    if field in ("phone", "mobile"):
        return (value, None) if _PHONE.match(value) else ("", "reg.phone.bad")
    if field == "birthdate":
        iso = parse_birthdate(value)
        return (iso, None) if iso else ("", "reg.birthdate.bad")
    if field == "gender":
        g = _GENDER.get(value.casefold())
        return (g, None) if g else ("", "reg.gender.bad")
    return value, None


# --- Persönliche Einstellungen ------------------------------------------------------
MENU_MODES = ("", "hotkeys", "line")             # "" = Lightbar und Hotkeys, "hotkeys" = nur Hotkeys, "line" = Taste und Enter
PROTOCOLS = ("", "Z", "Y", "1", "X")            # "" = bei jeder Übertragung fragen
WIDTH_RANGE = (40, 200)                          # gleiche Grenzen wie bei der Fenstergröße des Terminals
HEIGHT_RANGE = (10, 100)


def valid_size(width: int, height: int) -> bool:
    """Bildschirmgröße 0 = automatisch (vom Terminal), sonst innerhalb der Grenzen."""
    return ((width == 0 or WIDTH_RANGE[0] <= width <= WIDTH_RANGE[1])
            and (height == 0 or HEIGHT_RANGE[0] <= height <= HEIGHT_RANGE[1]))
