"""Info-Texte: beliebig viele Mitteilungen (eingetippter Text oder eine Anzeigedatei), die beim Login erscheinen.

Gespeichert in config/infotexts.json; die Reihenfolge der Liste ist die Reihenfolge der Anzeige. Je Text: an/aus,
Mindeststufe, Zeitraum und wie oft (jeder Anruf, einmal am Tag, einmal bis er geändert wird)."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List

from .menus import action

log = logging.getLogger("phosphor")

WHEN = ("always", "daily", "once")
MAX_ITEMS = 50
MAX_TEXT = 8000
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ART_RE = re.compile(r"^[A-Za-z0-9_\-]{1,60}(\.[a-z]{2})?(\.w\d{1,4})?(\.v\d{1,3})?\.ans$")


def path_of(base: Path) -> Path:
    return Path(base) / "config" / "infotexts.json"


def art_screen(filename: str) -> str:
    """Aus `news.de.w132.ans` wird `news`: So wählt die BBS selbst die passende Sprache und Breite."""
    return filename.split(".")[0]


def clean(items: Any) -> List[Dict[str, Any]]:
    """Eingaben prüfen und vereinheitlichen; vergibt fehlende Nummern."""
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ValueError("Höchstens %d Info-Texte." % MAX_ITEMS)
    out: List[Dict[str, Any]] = []
    used = set()
    top = max([int(i.get("id") or 0) for i in items if isinstance(i, dict)] + [0])
    for raw in items:
        if not isinstance(raw, dict):
            raise ValueError("Ungültiger Eintrag.")
        title = "".join(c for c in str(raw.get("title", "")) if c.isprintable()).strip()[:60]
        if not title:
            raise ValueError("Jeder Info-Text braucht einen Titel.")
        text = str(raw.get("text", "")).replace("\r\n", "\n").replace("\r", "\n")
        text = "".join(c for c in text if c.isprintable() or c == "\n").rstrip()
        if len(text) > MAX_TEXT:
            raise ValueError("„%s“ ist zu lang (höchstens %d Zeichen)." % (title, MAX_TEXT))
        art = str(raw.get("art", "") or "")
        if art and not ART_RE.match(art):
            raise ValueError("„%s“: Diese Anzeigedatei ist nicht erlaubt." % title)
        if not art and not text:
            raise ValueError("„%s“ braucht einen Text oder eine ANSI-Datei." % title)
        when = str(raw.get("when", "always"))
        if when not in WHEN:
            raise ValueError("„%s“: unbekannte Häufigkeit." % title)
        span = {}
        for key in ("from", "to"):
            value = str(raw.get(key, "") or "").strip()
            if value and not DATE_RE.match(value):
                raise ValueError("„%s“: Datum bitte als JJJJ-MM-TT." % title)
            span[key] = value
        number = int(raw.get("id") or 0)
        if number <= 0 or number in used:
            top += 1
            number = top
        used.add(number)
        out.append({"id": number, "title": title, "text": text, "art": art, "active": bool(raw.get("active")),
                    "when": when, "min_level": max(0, min(255, int(raw.get("min_level") or 0))),
                    "from": span["from"], "to": span["to"]})
    return out


def load(base: Path) -> List[Dict[str, Any]]:
    path = path_of(base)
    if not path.exists():
        return []
    try:
        return clean(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as exc:
        log.error("infotexts.json ist fehlerhaft: %s", exc)
        return []


def visible(item: Dict[str, Any], level: int, today: str) -> bool:
    return (item["active"] and level >= item["min_level"]
            and (not item["from"] or today >= item["from"]) and (not item["to"] or today <= item["to"]))


def stamp(item: Dict[str, Any]) -> str:
    return hashlib.sha256(("%s\0%s\0%s" % (item["title"], item["text"], item["art"])).encode("utf-8")).hexdigest()[:16]


def due(item: Dict[str, Any], seen: Dict[int, tuple], today: str) -> bool:
    last = seen.get(item["id"])                  # (Stempel, Tag)
    if item["when"] == "always" or last is None or last[0] != stamp(item):
        return True
    return item["when"] == "daily" and last[1] != today


async def show_item(s, item: Dict[str, Any]) -> None:
    await s.say("info.title", title=item["title"].replace("|", "||"))
    if item["art"] and await s.show(art_screen(item["art"])):
        await s.pause()
        if not item["text"]:
            return
    if not item["text"]:
        return
    lines = item["text"].split("\n")
    room = max(5, s.term.height - 3)
    for start in range(0, len(lines), room):                     # lange Texte seitenweise
        await s.term.send("|07" + "\n".join(lines[start:start + room]) + "|07\n", s.ctx())
        await s.pause()


async def show_due(s) -> None:
    """Nach der Anmeldung: alles Fällige nacheinander."""
    db, today = s.server.db, time.strftime("%Y-%m-%d")
    items = [i for i in load(s.server.base_dir) if visible(i, s.level, today)]
    if not items:
        return
    seen = db.info_seen(s.user["id"])
    for item in items:
        if due(item, seen, today):
            await show_item(s, item)
            db.mark_info(s.user["id"], item["id"], stamp(item), today)


@action("infotexts")
async def infotexts(s, arg: str) -> None:
    """Die Info-Texte noch einmal lesen: Liste, Auswahl per Nummer."""
    today = time.strftime("%Y-%m-%d")
    while True:
        items = [i for i in load(s.server.base_dir) if visible(i, s.level, today)]
        if not items:
            await s.say("info.none")
            return await s.pause()
        for n, item in enumerate(items, 1):
            await s.term.send("  |15%2d|07) %s\n" % (n, item["title"].replace("|", "||")))
        pick = (await s.prompt("info.which", 3)).strip()
        if not pick.isdigit() or not 1 <= int(pick) <= len(items):
            return
        await show_item(s, items[int(pick) - 1])
