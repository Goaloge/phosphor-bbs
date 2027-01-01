"""ANSI-Bild in eine eigene Nachricht einsetzen.

Wer schreiben darf, setzt eine Zeile `[ANSI]` in den Text. Nach dem Speichern wählt er das Bild; an der Stelle der Zeile steht
es dann als ANSI in der Nachricht (nur Farbfolgen, höchstens 79 Spalten, damit kein Empfänger doppelt umbricht).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import ansiart, gallery, listview
from .terminal import esc
from .theme import read_art

MARK = "[ANSI]"
MAX_ROWS = 100
MAX_CHARS = 16000
WIDTH = 79
_MARK_LINE = re.compile(r"^[ \t]*\[ANSI\][ \t]*$", re.I | re.M)
_PLACEHOLDER = re.compile(r"\{\{|\|X[A-Z]|\|(?!CL|RS|CR|PI)[A-Z]{2}")     # Bilder mit Platzhaltern taugen nicht zum Verschicken
_LANG = re.compile(r"\.([a-z]{2})(?=(?:\.[wv]\d+)*\.ans$)")
_SGR = [0, 4, 2, 6, 1, 5, 3, 7]                                            # Pipe-Farbe -> ANSI-Farbe


def allowed(s) -> bool:
    return s.term.ansi and (s.user["level"] >= 200 or s.server.config.ansi_post_users)


def wanted(body: str) -> bool:
    return bool(_MARK_LINE.search(body))


def to_ansi(raw: str, width: int = 0) -> str:
    """Bild (ANSI oder Pipe-Farben) als eigenständige ANSI-Zeilen: jede beginnt mit einer Farbfolge und endet zurückgesetzt."""
    out: List[str] = []
    for row in ansiart.parse(raw, width or 80)["rows"]:
        cells = list(zip(row["c"], row["f"], row["b"]))[:WIDTH]
        while cells and cells[-1][0] == " " and cells[-1][2] == "0":
            cells.pop()
        text, last = "\x1b[0m", None
        for ch, f, b in cells:
            fg, bg = int(f, 16), int(b)
            if (fg, bg) != last:
                text += "\x1b[0;%s3%d;4%dm" % ("1;" if fg > 7 else "", _SGR[fg % 8], _SGR[bg % 8])
                last = (fg, bg)
            text += ch if ch.isprintable() else " "
        out.append(text + "\x1b[0m")
    while out and out[-1] == "\x1b[0m\x1b[0m":
        out.pop()
    while out and out[0] == "\x1b[0m\x1b[0m":
        out.pop(0)
    return "\n".join(out)


def insert(body: str, art: str) -> str:
    """Das Bild an die erste Marke setzen; weitere Marken fallen weg. `art` leer = alle Marken entfernen."""
    body = _MARK_LINE.sub(lambda m: "\0", body)
    return body.replace("\0", art, 1).replace("\0", "").strip("\n")


def sources(s) -> List[Dict[str, Any]]:
    """Bilder der Gemäldesammlung und die Theme-Bilder ohne Platzhalter."""
    found = gallery.pictures(Path(s.server.base_dir) / "gallery")
    seen = set()
    for folder in [d / "screens" for d in s.theme.dirs]:
        for p in gallery.pictures(folder):
            name = p["path"].name
            if name in seen or name == "advert.ans":         # Werbebild: enthält {bbs}, nur für den Werbetext
                continue
            seen.add(name)
            tag = _LANG.search(name)
            if tag and tag.group(1) != s.lang:             # nur die Fassung in der Sprache des Schreibers
                continue
            try:
                if _PLACEHOLDER.search(read_art(p["path"].read_bytes())):
                    continue
            except (OSError, UnicodeError):
                continue
            p["title"] = _LANG.sub("", name[:-4] + ".ans").replace(".ans", "")
            found.append(p)
    return found


async def choose(s) -> Optional[str]:
    """Bild wählen und ansehen. None = ohne Bild weiter."""
    found = sources(s)
    if not found:
        await s.say("gallery.none")
        return None
    at = 0
    title = listview.plain_title(s.t("msg.art.title"))

    def row(i: int) -> List[str]:
        return ["|11%3d |15%s|07" % (i + 1, esc(found[i]["title"][:60]))]

    while True:
        if listview.enabled(s):
            ev, at = await listview.pick(s, len(found), row, header="|09══[ |15%s|09 ]══|07\n" % esc(title),
                                         hint=s.t("msg.art.pickhint"), start=at)
            if ev == "back":
                return None
        else:
            await s.term.send("|15%s|07\n" % esc(title))
            for i in range(len(found)):
                await s.term.send(row(i)[0] + "\n")
            raw = (await s.prompt("msg.art.number", 4)).strip()
            if not (raw.isdigit() and 1 <= int(raw) <= len(found)):
                return None
            at = int(raw) - 1
        try:
            art = to_ansi(read_art(found[at]["path"].read_bytes()), found[at].get("width", 0))
        except (OSError, UnicodeError):
            art = ""
        if not art:
            await s.say("gallery.broken")
        elif art.count("\n") >= MAX_ROWS or len(art) > MAX_CHARS:
            await s.say("msg.art.big")
        else:
            await s.term.send("|CL")
            await preview(s, art)
            if await s.confirm("msg.art.use"):
                return art


async def preview(s, body: str) -> None:
    from .messages import _body
    await _body(s, body, max(5, s.term.height - 2))


async def apply(s, body: str, networked: bool) -> Optional[str]:
    """Nach dem Editor: Bild wählen, Ergebnis zeigen. None = Nachricht verwerfen."""
    art = await choose(s)
    result = insert(body, art or "")
    if not result:
        return None
    await s.term.send("|CL")
    await preview(s, result)
    if networked and art:
        await s.say("msg.art.netnote")
    return result if await s.confirm("msg.art.save") else None
