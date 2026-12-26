"""Feiertage: welcher Tag ist heute, und welches Bild (`holiday_<name>`) gehört dazu.

Feste Tage und die vom Ostersonntag bzw. vom Advent abhängigen werden berechnet. Der Sysop ergänzt mit der Einstellung
`holiday_days` eigene Tage (`23.05 = bbsgeburtstag`) oder Zeiträume (`24.12-26.12 = festtage`, auch über den Jahreswechsel)."""
from __future__ import annotations

import datetime as _dt
import re
from typing import List, Optional, Sequence, Tuple

FIXED = {(1, 1): "newyear", (14, 2): "valentine", (1, 5): "mayday", (3, 10): "unity", (31, 10): "halloween",
         (6, 12): "nicholas", (24, 12): "xmaseve", (25, 12): "xmas", (26, 12): "xmas", (31, 12): "silvester"}   # (Tag, Monat)
NAMES = ("newyear", "valentine", "easter", "mayday", "ascension", "whitsun", "unity", "halloween", "advent1", "advent2",
         "advent3", "advent4", "nicholas", "xmaseve", "xmas", "silvester")
_RULE = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\.?(?:\s*-\s*(\d{1,2})\.(\d{1,2})\.?)?\s*=\s*([a-z0-9_]{1,30})\s*$", re.I)


def easter(year: int) -> _dt.date:
    """Ostersonntag (Gaußsche Osterformel, gregorianisch)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return _dt.date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def advent(year: int, number: int) -> _dt.date:
    """Der `number`-te Adventssonntag: der vierte ist der letzte Sonntag bis einschließlich 24.12."""
    eve = _dt.date(year, 12, 24)
    fourth = eve - _dt.timedelta(days=(eve.weekday() + 1) % 7)
    return fourth - _dt.timedelta(weeks=4 - number)


def parse_rule(text: str) -> Optional[Tuple[Tuple[int, int], Tuple[int, int], str]]:
    """`TT.MM = name` oder `TT.MM-TT.MM = name` -> ((Monat, Tag), (Monat, Tag), name); sonst None."""
    m = _RULE.match(text or "")
    if not m:
        return None
    start = (int(m.group(2)), int(m.group(1)))
    end = (int(m.group(4)), int(m.group(3))) if m.group(3) else start
    try:
        for month, day in (start, end):
            _dt.date(2000, month, day)                              # Schaltjahr: auch der 29.2. gilt
    except ValueError:
        return None
    return start, end, m.group(5).lower()


def for_login(date: _dt.date, extra: Sequence[str] = ()) -> List[str]:
    """Wie `today_names`; eigene Funktion, damit die Tests die Anzeige vom Kalender trennen können."""
    return today_names(date, extra)


def today_names(date: _dt.date, extra: Sequence[str] = ()) -> List[str]:
    """Die Namen aller Feiertage an `date`, eigene zuerst, ohne Doppelte."""
    found: List[str] = []
    here = (date.month, date.day)
    for text in extra:
        rule = parse_rule(text)
        if rule:
            start, end, name = rule
            inside = start <= here <= end if start <= end else here >= start or here <= end
            if inside:
                found.append(name)
    year = date.year
    sunday = easter(year)
    moving = {sunday: "easter", sunday + _dt.timedelta(days=1): "easter", sunday + _dt.timedelta(days=39): "ascension",
              sunday + _dt.timedelta(days=49): "whitsun", sunday + _dt.timedelta(days=50): "whitsun"}
    moving.update({advent(year, n): "advent%d" % n for n in range(1, 5)})
    for name in (moving.get(date), FIXED.get((date.day, date.month))):
        if name:
            found.append(name)
    return list(dict.fromkeys(found))
