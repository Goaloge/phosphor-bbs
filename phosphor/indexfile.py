"""Indexdateien (FILES.BBS und Verwandte): eine Liste je Ordner mit Dateiname und Beschreibung.

Formate (`index_format`):
  auto     Name am Zeilenanfang; Größe und Datum dahinter werden übersprungen; eingerückte Zeilen (auch mit „|“) setzen fort
  inline   Beschreibung direkt nach dem Namen, Folgezeilen eingerückt
  pcboard  Beschreibung ab Spalte 34, Folgezeilen mit „|“
  gtpower  keine Beschreibung in der ersten Zeile, Folgezeilen mit „|“
  custom   `index_desc_first` (-1 keine, 0 nach dem Namen, sonst Spalte) und `index_desc_char` (Zeichen der Folgezeilen, leer = Einrückung)

Die Liste ist eine fremde Eingabe: Größe begrenzt, Namen mit Pfadtrennern werden übergangen, Steuerzeichen entfernt.
"""
from __future__ import annotations

import re
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import descriptions

FORMATS = ("auto", "inline", "pcboard", "gtpower", "custom")
MAX_BYTES = 2_000_000
_SIZE_DATE = re.compile(r"^\s*\d[\d.,]*\s*[KkMm]?[Bb]?\s+\d{1,4}[-./]\d{1,2}[-./]\d{1,4}(?=\s|$)")


def _layout(cfg: Any) -> Tuple[int, str]:
    """(Spalte der ersten Beschreibung, Zeichen der Folgezeilen)."""
    fmt = cfg.index_format
    if fmt == "pcboard":
        return 34, "|"
    if fmt == "gtpower":
        return -1, "|"
    if fmt == "custom":
        return cfg.index_desc_first, cfg.index_desc_char[:1]
    return 0, ""


def parse(text: str, cfg: Any) -> Dict[str, str]:
    """{dateiname in Kleinbuchstaben: Beschreibung} (leer, wenn zu einem Namen nichts dabeisteht). Der erste Eintrag gewinnt."""
    auto = cfg.index_format == "auto"
    first, char = _layout(cfg)
    wrap = max(20, min(cfg.index_wrap, descriptions.LINE_LEN))
    entries: Dict[str, List[str]] = {}
    current: Optional[List[str]] = None
    for line in text.replace("\r", "").split("\n"):
        line = line.expandtabs(8).rstrip()
        if not line:
            current = None
            continue
        continuation = line[0].isspace() or line.startswith(char or "|")
        if continuation:
            if current is None:
                continue
            body = line.lstrip()
            if char:
                if not body.startswith(char):
                    continue
                body = body[len(char):]
            elif auto and body.startswith("|"):
                body = body[1:]
            current.append(body.strip())
            continue
        m = re.match(r'"([^"]+)"|(\S+)', line)
        name = m.group(1) or m.group(2)
        current = None
        if "/" in name or "\\" in name or name.lower() in entries:
            continue
        rest = line[m.end():]
        if first > 0:
            body = line[first - 1:] if len(line) >= first else ""
        elif first < 0:
            body = ""
        else:
            body = _SIZE_DATE.sub("", rest) if auto else rest
        current = entries[name.lower()] = [body.strip()]
    out: Dict[str, str] = {}
    for name, lines in entries.items():
        wrapped: List[str] = []
        for part in lines:
            if len(part) > descriptions.LINE_LEN:
                wrapped.extend(textwrap.wrap(part, wrap))
            else:
                wrapped.append(part)
        out[name] = descriptions.clean("\n".join(wrapped))
    return out


def find(folder: Path, cfg: Any) -> Optional[Path]:
    """Die Indexdatei des Ordners (Groß/Klein egal; bei mehreren zählt die Reihenfolge in `index_files`)."""
    try:
        present = {p.name.lower(): p for p in folder.iterdir() if p.is_file() and not p.is_symlink()}
    except OSError:
        return None
    return next((present[n.lower()] for n in cfg.index_files if n.lower() in present), None)


def read(folder: Path, cfg: Any) -> Dict[str, str]:
    path = find(folder, cfg)
    try:
        if path is None or path.stat().st_size > MAX_BYTES:
            return {}
        return parse(descriptions.decode(path.read_bytes()), cfg)
    except OSError:
        return {}
