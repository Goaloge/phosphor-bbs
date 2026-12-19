"""Lauftexte in Anzeigedateien: `{{TICKER zeile,spalte,breite,tempo,farbe,grund:Text}}`.

Zeile und Spalte ab 1, Tempo in Zeichen je Sekunde, Farben wie die Pipe-Codes (0–15 vorn, 0–7 Grund)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

TOKEN = re.compile(r"\{\{TICKER (\d{1,3}),(\d{1,3}),(\d{1,3}),(\d{1,2}),(\d{1,2}),(\d):([^\r\n\x1b]*?)\}\}")
# Kurzform im Text: |TK[Text] oder |TK[breite,tempo:Text], der Lauftext steht dort, wo der Befehl steht
INLINE = re.compile(r"\|TK\[(?:(\d{1,3})(?:,(\d{1,2}))?:)?([^\[\]\r\n\x1b]*)\]")
MAX_TICKERS, MAX_TEXT, MAX_SPEED = 4, 400, 20
GAP = "   "


def clean(t: Dict[str, Any]) -> Dict[str, Any]:
    """Werte auf die erlaubten Grenzen bringen."""
    def num(key: str, low: int, high: int, default: int) -> int:
        try:
            return max(low, min(high, int(t.get(key, default))))
        except (TypeError, ValueError):
            return default
    text = str(t.get("text", ""))
    text = "".join(c for c in text if c.isprintable()).replace("}}", "} }")[:MAX_TEXT]
    return {"row": num("row", 1, 200, 1), "col": num("col", 1, 160, 1), "width": num("width", 1, 160, 40),
            "speed": num("speed", 1, MAX_SPEED, 6), "fg": num("fg", 0, 15, 15), "bg": num("bg", 0, 7, 0), "text": text}


def extract(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Lauftext-Angaben aus einem Text nehmen: (Rest, Liste)."""
    found: List[Dict[str, Any]] = []

    def take(m: "re.Match[str]") -> str:
        if len(found) < MAX_TICKERS:
            found.append(clean(dict(zip(("row", "col", "width", "speed", "fg", "bg", "text"), m.groups()))))
        return ""

    return (TOKEN.sub(take, text) if "{{TICKER " in text else text), found


def build(tickers: Any) -> str:
    """Die Angaben zum Speichern in einer Datei."""
    if not isinstance(tickers, list):
        return ""
    out = []
    for t in [clean(t) for t in tickers if isinstance(t, dict)][:MAX_TICKERS]:
        if t["text"].strip():
            out.append("{{TICKER %(row)d,%(col)d,%(width)d,%(speed)d,%(fg)d,%(bg)d:%(text)s}}" % t)
    return "".join(out)


def window(text: str, width: int, offset: int) -> str:
    """Der sichtbare Ausschnitt nach `offset` Schritten."""
    loop = text + GAP
    loop *= width // len(loop) + 2
    start = offset % len(text + GAP)
    return loop[start:start + width]
