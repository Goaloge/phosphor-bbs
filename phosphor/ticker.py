"""Lauftexte und Bildfolgen in Anzeigedateien: `{{TICKER zeile,spalte,breite,tempo,farbe,grund:Text}}` und
`{{ANIM zeile,spalte,tempo,farbe,grund:Bild1,Bild2,…}}` (Tempo in Bildern je Sekunde).

Zeile und Spalte ab 1, Tempo in Zeichen je Sekunde, Farben wie die Pipe-Codes (0–15 vorn, 0–7 Grund)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

TOKEN = re.compile(r"\{\{TICKER (\d{1,3}),(\d{1,3}),(\d{1,3}),(\d{1,2}),(\d{1,2}),(\d):([^\r\n\x1b]*?)\}\}")
ANIM = re.compile(r"\{\{ANIM (\d{1,3}),(\d{1,3}),(\d{1,2}),(\d{1,2}),(\d):([^\r\n\x1b]*?)\}\}")
ALL = re.compile("%s|%s" % (TOKEN.pattern, ANIM.pattern))
# Kurzformen im Text, sie stehen dort, wo der Befehl steht: |TK[Text] oder |TK[breite,tempo:Text], |AN[tempo:Bild1,Bild2], |BL[Text]
INLINE = re.compile(r"\|(TK|AN|BL)\[(?:(\d{1,3})(?:,(\d{1,2}))?:)?([^\[\]\r\n\x1b]*)\]")
MAX_TICKERS, MAX_TEXT, MAX_SPEED = 8, 400, 20
MAX_FRAMES, MAX_FRAME = 16, 80
BLINK_SPEED = 2
GAP = "   "


def clean(t: Dict[str, Any]) -> Dict[str, Any]:
    """Werte auf die erlaubten Grenzen bringen."""
    def num(key: str, low: int, high: int, default: int) -> int:
        try:
            return max(low, min(high, int(t.get(key, default))))
        except (TypeError, ValueError):
            return default
    base = {"row": num("row", 1, 200, 1), "col": num("col", 1, 160, 1),
            "speed": num("speed", 1, MAX_SPEED, 6), "fg": num("fg", 0, 15, 15), "bg": num("bg", 0, 7, 0)}
    if "frames" in t:
        base["frames"] = frames(t["frames"])
        base["width"] = max([len(f) for f in base["frames"]] or [1]) or 1
        return base
    text = str(t.get("text", ""))
    base["text"] = "".join(c for c in text if c.isprintable()).replace("}}", "} }")[:MAX_TEXT]
    base["width"] = num("width", 1, 160, 40)
    return base


def frames(value: Any) -> List[str]:
    """Die Einzelbilder einer Folge (Liste oder durch Komma getrennt), alle gleich breit."""
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else []
    out = ["".join(c for c in str(f) if c.isprintable() and c != ",").replace("}}", "} }")[:MAX_FRAME]
           for f in items[:MAX_FRAMES]]
    width = max([len(f) for f in out] or [0])
    return [f.ljust(width) for f in out]


def extract(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Lauftext-Angaben aus einem Text nehmen: (Rest, Liste)."""
    found: List[Dict[str, Any]] = []

    def take(m: "re.Match[str]") -> str:
        if len(found) < MAX_TICKERS:
            g = m.groups()
            if g[0] is not None:
                found.append(clean(dict(zip(("row", "col", "width", "speed", "fg", "bg", "text"), g[:7]))))
            else:
                found.append(clean(dict(zip(("row", "col", "speed", "fg", "bg", "frames"), g[7:]))))
        return ""

    return (ALL.sub(take, text) if "{{TICKER " in text or "{{ANIM " in text else text), found


def build(tickers: Any) -> str:
    """Die Angaben zum Speichern in einer Datei."""
    if not isinstance(tickers, list):
        return ""
    out = []
    for t in [clean(t) for t in tickers if isinstance(t, dict)][:MAX_TICKERS]:
        if "frames" in t:
            if any(f.strip() for f in t["frames"]):
                out.append("{{ANIM %d,%d,%d,%d,%d:%s}}" % (t["row"], t["col"], t["speed"], t["fg"], t["bg"], ",".join(t["frames"])))
        elif t["text"].strip():
            out.append("{{TICKER %(row)d,%(col)d,%(width)d,%(speed)d,%(fg)d,%(bg)d:%(text)s}}" % t)
    return "".join(out)


def at_time(text: str, seconds: float) -> str:
    """Die Kurzformen im Text durch das ersetzen, was nach `seconds` Sekunden zu sehen ist (Vorschau im Backend)."""
    def piece(m: "re.Match[str]") -> str:
        kind, first, second, body = m.groups()
        if kind == "TK":
            width = int(first or max(1, min(len(body), 60)))
            return window(body, width, int(seconds * int(second or 6))) if body else ""
        pictures = frames([body, ""] if kind == "BL" else body)
        speed = max(1, min(MAX_SPEED, int(first or (BLINK_SPEED if kind == "BL" else 4))))
        return pictures[int(seconds * speed) % len(pictures)] if pictures else ""

    return INLINE.sub(piece, text)


def window(text: str, width: int, offset: int) -> str:
    """Der sichtbare Ausschnitt nach `offset` Schritten."""
    loop = text + GAP
    loop *= width // len(loop) + 2
    start = offset % len(text + GAP)
    return loop[start:start + width]
