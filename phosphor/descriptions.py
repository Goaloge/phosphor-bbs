"""Dateibeschreibungen aus verschiedenen Quellen. Die erste Quelle, die etwas liefert, gewinnt (Reihenfolge: `desc_sources`).

  desc          Beiwerk-Datei `<name>.desc` neben der Datei
  file_id       FILE_ID.DIZ im ZIP
  desc_sdi      DESC.SDI im ZIP (eine Zeile)
  descript_ion  DESCRIPT.ION im selben Ordner (4DOS/JPSoft: je Zeile Dateiname und Beschreibung)
  index         Indexdatei des Ordners (FILES.BBS u. a., siehe indexfile.py)
  comment       Kommentar des ZIP-Archivs
Liefert keine etwas, folgen die Metadaten von Audiodateien (`desc_audio`, siehe audiometa.py).

Alles hier sind fremde Eingaben: Größen sind begrenzt, von ANSI bleiben nur die Farben (siehe colordesc.py), Steuerzeichen werden entfernt, es wird nichts entpackt oder ausgeführt.
"""
from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from . import colordesc

SOURCES = ("desc", "file_id", "desc_sdi", "descript_ion", "index", "comment")
MAX_DESC = 300
MAX_LINES = 4
LINE_LEN = 60
FULL_DESC, FULL_LINES, FULL_LEN = 2000, 25, 78     # eine FILE_ID.DIZ soll ganz hineinpassen
_LATIN1_LETTERS = set(b"\xc4\xd6\xdc\xe4\xf6\xfc\xdf\xe9\xe8\xe0\xe1")


def decode(raw: bytes) -> str:
    """UTF-8, sonst Latin-1 oder CP437 (der BBS-Klassiker) nach Augenschein."""
    raw = raw.split(b"\x1a", 1)[0]                                   # DOS-Dateiende, dahinter z. B. SAUCE
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    high = [i for i, b in enumerate(raw) if b >= 0x80]
    def letter(i: int) -> bool:
        return 0 <= i < len(raw) and chr(raw[i]).isascii() and chr(raw[i]).isalpha()
    latin = all(raw[i] in _LATIN1_LETTERS and (letter(i - 1) or letter(i + 1)) for i in high)
    return raw.decode("latin-1" if latin else "cp437", "replace")


def clean(text: str, full: bool = False) -> str:
    """Kurze Beschreibung: höchstens 4 Zeilen. `full` (FILE_ID.DIZ): ganz, mit Einrückungen und Leerzeilen."""
    text = colordesc.from_any(text)
    lines = ["".join(c for c in l.replace("\t", " ") if c.isprintable()) for l in text.splitlines()]
    if not full:
        lines = [l.strip() for l in lines]
        lines = [colordesc.cut(l, LINE_LEN) for l in lines if colordesc.strip(l).strip()][:MAX_LINES]
        return _fit(colordesc.carry(lines), MAX_DESC)
    lines = [colordesc.cut(l, FULL_LEN).rstrip() for l in lines]
    while lines and not colordesc.strip(lines[0]).strip():
        lines.pop(0)
    lines = lines[:FULL_LINES]
    while lines and not colordesc.strip(lines[-1]).strip():
        lines.pop()
    return _fit(colordesc.carry(lines), FULL_DESC)


def _fit(lines: list, visible: int) -> str:
    """Höchstens `visible` sichtbare Zeichen; die Farbcodes kommen obendrauf."""
    out, left = [], visible
    for line in lines:
        if left <= 0:
            break
        out.append(colordesc.cut(line, left))
        left -= len(colordesc.strip(out[-1])) + 1
    return "\n".join(out)


def _plain(p: Path) -> bool:
    return p.is_file() and not p.is_symlink()


def _sidecar(path: Path) -> str:
    side = path.with_name(path.name + ".desc")
    if not _plain(side) or side.stat().st_size > 20000:
        return ""
    return clean(decode(side.read_bytes()[:4000]))


def read_descript_ion(folder: Path) -> Dict[str, str]:
    """{dateiname in Kleinbuchstaben: Beschreibung}. Namen mit Leerzeichen stehen in Anführungszeichen."""
    out: Dict[str, str] = {}
    try:
        found = next((p for p in folder.iterdir() if p.name.lower() == "descript.ion" and _plain(p)), None)
        if found is None or found.stat().st_size > 1_000_000:
            return out
        raw = found.read_bytes()
    except OSError:
        return out
    for line in raw.split(b"\n"):
        line = line.split(b"\x04", 1)[0].strip()                     # nach ^D folgen programmeigene Zusätze
        if not line:
            continue
        text = decode(line)
        m = re.match(r'"([^"]+)"\s+(.*)|(\S+)\s+(.*)', text)
        if m:
            name, desc = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            desc = clean(desc)
            if desc:
                out[name.lower()] = desc
    return out


def _member(zf: zipfile.ZipFile, wanted: str, full: bool = False) -> str:
    hits = [i for i in zf.infolist() if os.path.basename(i.filename).lower() == wanted]
    if not hits:
        return ""
    info = min(hits, key=lambda i: i.filename.count("/"))           # die oberste gewinnt
    with zf.open(info) as f:
        return clean(decode(f.read(4000)), full)


def _from_zip(path: Path, source: str) -> str:
    try:
        if not zipfile.is_zipfile(path):
            return ""
        with zipfile.ZipFile(path) as zf:
            if source == "file_id":
                return _member(zf, "file_id.diz", True)
            if source == "desc_sdi":
                return _member(zf, "desc.sdi").split("\n")[0]
            return clean(decode(zf.comment[:2000]))
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, ValueError):
        return ""


def describe(path: Path, sources: Sequence[str] = SOURCES, name: Optional[str] = None,
             ion_cache: Optional[Dict[str, Dict[str, str]]] = None, index_cfg: Any = None) -> Tuple[str, str]:
    """(Beschreibung, Quelle). `name` ist der Dateiname, falls die Datei gerade anders heißt (Upload); dann zählt nur ihr Inhalt."""
    upload = name is not None
    name = name or path.name
    for source in sources:
        text = ""
        try:
            if source == "desc" and not upload:
                text = _sidecar(path)
            elif source == "descript_ion" and not upload:
                key = str(path.parent)
                cache = ion_cache if ion_cache is not None else {}
                if key not in cache:
                    cache[key] = read_descript_ion(path.parent)
                text = cache[key].get(name.lower(), "")
            elif source == "index" and not upload and index_cfg is not None:
                from . import indexfile
                key = "index:" + str(path.parent)
                cache = ion_cache if ion_cache is not None else {}
                if key not in cache:
                    cache[key] = indexfile.read(path.parent, index_cfg)
                text = cache[key].get(name.lower(), "")
            elif source in ("file_id", "desc_sdi", "comment") and name.lower().endswith(".zip"):
                text = _from_zip(path, source)
            elif source in ("file_id", "desc_sdi") and index_cfg is not None:        # TAR, RAR, ARJ, LZH …
                from . import archives
                wanted = "file_id.diz" if source == "file_id" else "desc.sdi"
                text = clean(decode(archives.member_text(path, name, wanted, index_cfg)), source == "file_id")
                if source == "desc_sdi":
                    text = text.split("\n")[0]
        except OSError:
            text = ""
        if text:
            return text, source
    if index_cfg is not None and getattr(index_cfg, "desc_audio", False):      # zuletzt: Metadaten aus Audiodateien
        from . import audiometa
        text = clean(audiometa.describe(path, name), name.lower().endswith(".zip"))
        if text:
            return text, "audio"
    return "", ""
