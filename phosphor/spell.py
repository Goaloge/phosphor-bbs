"""Einfache Rechtschreibprüfung im Editor gegen eine Wortliste (ein Wort je Zeile).

Gesucht wird `<instanz>/config/words.<sprache>.txt`, für Englisch ersatzweise `/usr/share/dict/words`."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SYSTEM_WORDS = Path("/usr/share/dict/words")
MAX_SIZE = 20 * 1024 * 1024
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
SUFFIXES = ("'s", "’s", "es", "s", "ed", "d", "ing", "ly")
_cache: Dict[Path, Tuple[float, Set[str]]] = {}


def dictionary(base: Path, lang: str) -> Optional[Set[str]]:
    path = Path(base) / "config" / ("words.%s.txt" % lang)
    if not path.is_file() and lang == "en":
        path = SYSTEM_WORDS
    try:
        stat = path.stat()
        if stat.st_size > MAX_SIZE:
            return None
        cached = _cache.get(path)
        if not cached or cached[0] != stat.st_mtime:
            words = {w.strip().lower() for w in path.read_text(encoding="utf-8", errors="replace").splitlines()}
            cached = _cache[path] = (stat.st_mtime, words)
    except OSError:
        return None
    return cached[1]


def known(word: str, words: Set[str], lang: str) -> bool:
    w = word.lower()
    if len(w) < 2 or w in words:
        return True
    if lang == "en":
        return any(w.endswith(x) and w[:-len(x)] in words for x in SUFFIXES)
    return False


def next_unknown(lines: List[str], row: int, col: int, words: Set[str], lang: str) -> Optional[Tuple[int, int, str]]:
    """Nächstes unbekanntes Wort ab der Cursorstelle, am Ende geht es oben weiter. Zitatzeilen zählen nicht."""
    order = [(row, col)] + [(i, 0) for i in range(row + 1, len(lines))] + [(i, 0) for i in range(row + 1)]
    for i, start in order:
        if lines[i].startswith(">"):
            continue
        for m in WORD.finditer(lines[i]):
            if m.start() >= start and not known(m.group(0), words, lang):
                return i, m.start(), m.group(0)
    return None
