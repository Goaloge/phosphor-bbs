"""BBS-CDs einbinden: eine ISO-Datei oder ein kopierter CD-Ordner wird zu einem Ordner mit Dateibereichen (nur zum Herunterladen).

- Die CD selbst wird nie verändert. In `files.stored` steht `cd:<Nummer>:<Pfad auf der CD>`, die Liste der eingelegten CDs in `data/cds.json`.
- Aus einer ISO wird eine Datei erst beim Gebrauch in den Zwischenspeicher `data/cdcache` geholt (begrenzt auf `CACHE_LIMIT`).
- Als Upload-Datum gilt das Datum auf der CD, höchstens „gut ein Jahr alt“: CDs tauchen nicht als neue Dateien auf.
"""
from __future__ import annotations

import io
import json
import logging
import os
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import descriptions, indexfile, iso9660

log = logging.getLogger("phosphor.cdrom")

PREFIX = "cd:"
MAX_FILES = 40_000
MAX_AREAS = 1000
CACHE_LIMIT = 500 * 1024 * 1024
OLD = 400 * 86400
ROOT_NAME = "Hauptverzeichnis"

_index: Dict[str, Tuple[float, Dict[str, iso9660.Entry]]] = {}


class CdError(ValueError):
    pass


def drive_dir(base: Path) -> Path:
    """Der übliche Ablageort für ISO-Dateien und CD-Ordner (immer erlaubt)."""
    return Path(base) / "data" / "files" / "cd"


# --- Liste der eingelegten CDs --------------------------------------------------------------------------------------
def discs(base: Path) -> Dict[str, Dict[str, Any]]:
    try:
        data = json.loads((Path(base) / "data" / "cds.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(base: Path, data: Dict[str, Any]) -> None:
    path = Path(base) / "data" / "cds.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("cds.json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(str(tmp), str(path))


# --- Inhalt lesen ---------------------------------------------------------------------------------------------------
def _walk(folder: Path) -> Dict[str, iso9660.Entry]:
    out: Dict[str, iso9660.Entry] = {}
    for root, dirs, files in os.walk(str(folder)):              # folgt keinen Symlinks
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in files:
            path = Path(root) / name
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            st = path.stat()
            rel = path.relative_to(folder).as_posix()
            out[rel] = iso9660.Entry(rel, st.st_size, (), int(st.st_mtime))
            if len(out) > MAX_FILES:
                raise CdError("Mehr als %d Dateien: bitte einen Unterordner wählen." % MAX_FILES)
    return out


def contents(source: Path) -> Dict[str, iso9660.Entry]:
    """Alle Dateien einer CD (ISO-Datei oder Ordner), Schlüssel ist der Pfad auf der CD."""
    if source.is_dir():
        return _walk(source)
    key, mtime = str(source), source.stat().st_mtime
    hit = _index.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    found = {e.path: e for e in iso9660.entries(source)}
    if len(found) > MAX_FILES:
        raise CdError("Mehr als %d Dateien auf der CD." % MAX_FILES)
    _index[key] = (mtime, found)
    return found


def check_source(storage: Any, text: str) -> Path:
    text = (text or "").strip()
    if not text:
        raise CdError("Bitte eine ISO-Datei oder einen Ordner angeben.")
    path = storage._abs(text)
    if not (path.is_dir() or path.is_file()):
        raise CdError("Das gibt es nicht: %s" % path)
    if not storage.allowed(path):
        raise CdError("Die CD muss in %s liegen oder in einem freigegebenen Ordner (file_roots)." % drive_dir(storage.base))
    return path


def _groups(found: Dict[str, iso9660.Entry]) -> Dict[str, List[iso9660.Entry]]:
    out: Dict[str, List[iso9660.Entry]] = {}
    for rel, entry in found.items():
        out.setdefault(rel.rpartition("/")[0], []).append(entry)
    return dict(sorted(out.items(), key=lambda kv: kv[0].lower()))


def preview(storage: Any, text: str) -> Dict[str, Any]:
    source = check_source(storage, text)
    found = contents(source)
    groups = _groups(found)
    return {"source": str(source), "title": (source.name if source.is_dir() else source.stem)[:26],
            "files": len(found), "size": sum(e.size for e in found.values()),
            "folders": [{"path": k or ROOT_NAME, "count": len(v)} for k, v in list(groups.items())[:200]],
            "areas": len(groups)}


# --- Zugriff auf einzelne Dateien -----------------------------------------------------------------------------------
def _locate(base: Path, stored: str) -> Tuple[str, Optional[Path], str]:
    _, cid, inner = stored.split(":", 2)
    disc = discs(base).get(cid)
    if not disc or ".." in inner.split("/"):
        return cid, None, inner
    return cid, Path(disc["source"]), inner


def available(storage: Any, stored: str) -> bool:
    _, source, inner = _locate(storage.base, stored)
    if source is None or not storage.allowed(source):
        return False
    if source.is_dir():
        path = source / inner
        return path.is_file() and not path.is_symlink() and storage.allowed(path)
    return source.is_file()


def path_for(base: Path, stored: str) -> Path:
    """Der Ort, an dem die Datei gelesen werden kann. Aus einer ISO wird sie dafür in den Zwischenspeicher geholt."""
    cid, source, inner = _locate(base, stored)
    missing = Path(base) / "data" / "cdcache" / "fehlt"
    if source is None:
        return missing
    if source.is_dir():
        return source / inner
    try:
        entry = contents(source)[inner]
        folder = Path(base) / "data" / "cdcache" / cid / ("%x" % entry.extents[0][0])
        target = folder / inner.rpartition("/")[2]
        if target.is_file() and target.stat().st_size == entry.size:
            os.utime(str(target))
            return target
        _trim(Path(base) / "data" / "cdcache", entry.size)
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / "teil.tmp"
        with iso9660.Window(source, entry) as src, part.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        os.replace(str(part), str(target))
        return target
    except (OSError, KeyError, IndexError, ValueError) as exc:
        log.warning("CD-Datei nicht lesbar: %s (%s)", stored, exc)
        return missing


def _trim(cache: Path, incoming: int) -> None:
    """Die am längsten nicht benutzten Dateien entfernen, bis die neue Platz hat."""
    files = sorted((p for p in cache.rglob("*") if p.is_file()), key=lambda p: p.stat().st_mtime) if cache.is_dir() else []
    used = sum(p.stat().st_size for p in files)
    for path in files:
        if used + incoming <= CACHE_LIMIT:
            break
        used -= path.stat().st_size
        path.unlink()


# --- Einlegen und Auswerfen -----------------------------------------------------------------------------------------
def _read(source: Path, entry: iso9660.Entry) -> Any:
    if source.is_dir():
        return (source / entry.path).open("rb")
    return io.BufferedReader(iso9660.Window(source, entry))


def _listing(source: Path, entries: List[iso9660.Entry], cfg: Any) -> Dict[str, str]:
    """Die Indexdatei eines CD-Ordners (FILES.BBS, 00_INDEX.TXT …)."""
    by_name = {e.path.rpartition("/")[2].lower(): e for e in entries}
    for wanted in cfg.index_files:
        entry = by_name.get(wanted.lower())
        if entry and entry.size <= indexfile.MAX_BYTES:
            with _read(source, entry) as fh:
                return indexfile.parse(descriptions.decode(fh.read()), cfg)
    return {}


def _diz(source: Path, entry: iso9660.Entry) -> str:
    """FILE_ID.DIZ aus einem ZIP, ohne das ZIP auszupacken."""
    if not entry.path.lower().endswith(".zip") or not entry.size:
        return ""
    try:
        with _read(source, entry) as fh, zipfile.ZipFile(fh) as zf:
            for info in zf.infolist():
                if info.filename.lower() == "file_id.diz" and info.file_size <= 8192:
                    return descriptions.clean(descriptions.decode(zf.read(info)), True)
    except Exception as exc:                                    # kaputte oder fremde Archive auf alten CDs
        log.debug("keine Beschreibung in %s: %s", entry.path, exc)
    return ""


def _text(record: bytes, at: int) -> str:
    return record[at:at + 200].split(b"\0")[0].decode("cp437", "replace").strip() if len(record) > at else ""


def parse_catalog(data: bytes) -> Dict[Tuple[str, str], str]:
    """Die Dateidatenbank mancher Sammlungen (`FILES.DAT`, u. a. auf den Night-Owl-CDs): Sätze mit Kennung FA FA,
    doppelt angegebener Länge, Dateiname, Ordner, Kurz- und Langbeschreibung. Schlüssel: (Ordner, Dateiname)."""
    out: Dict[Tuple[str, str], str] = {}
    at = data.find(b"\xfa\xfa")
    while at >= 0:
        size = data[at + 2:at + 4]
        if size == data[at + 4:at + 6] and len(size) == 2:
            record = data[at:at + 6 + int.from_bytes(size, "little")]
            name = _text(record, 6).lower()
            desc = _text(record, 162) or _text(record, 102)
            where = record.find(b":\\")
            folder = _text(record, where + 2).upper() if where > 0 else ""
            if name and desc:
                out[(folder, name)] = descriptions.clean(desc, False)
        at = data.find(b"\xfa\xfa", at + 2)
    return out


def _catalog(source: Path, found: Dict[str, iso9660.Entry]) -> Dict[Tuple[str, str], str]:
    for rel, entry in found.items():
        if rel.rpartition("/")[2].lower() == "files.dat" and 0 < entry.size <= 20 * 1024 * 1024:
            with _read(source, entry) as fh:
                out = parse_catalog(fh.read())
            if out:
                return out
    return {}


def _describe(source: Path, entry: iso9660.Entry, listed: Dict[str, str], catalog: Dict[Tuple[str, str], str]) -> str:
    folder, _, short = entry.path.rpartition("/")
    return (listed.get(short.lower()) or catalog.get((folder.upper(), short.lower())) or _diz(source, entry)
            )[:descriptions.FULL_DESC]


def redescribe(db: Any, storage: Any, cfg: Any, cid: str) -> Dict[str, Any]:
    """Die Beschreibungen einer eingelegten CD neu lesen; Bereiche, Trennzeilen und Zähler bleiben."""
    disc = discs(storage.base).get(str(cid))
    if disc is None:
        raise CdError("Diese CD ist nicht eingelegt.")
    source = check_source(storage, disc["source"])
    found = contents(source)
    catalog = _catalog(source, found)
    rows = {r["stored"].split(":", 2)[2]: (r["id"], r["description"]) for r in map(dict, db.conn.execute(
        "SELECT id, stored, description FROM files WHERE stored LIKE ?", ("%s%d:%%" % (PREFIX, int(cid)),)))}
    changed = described = 0
    db.conn.execute("BEGIN")
    try:
        for entries in _groups(found).values():
            listed = _listing(source, entries, cfg)
            for entry in entries:
                if entry.path not in rows:
                    continue
                desc = _describe(source, entry, listed, catalog)
                described += bool(desc)
                if desc and desc != rows[entry.path][1]:
                    db.conn.execute("UPDATE files SET description=? WHERE id=?", (desc, rows[entry.path][0]))
                    changed += 1
        db.conn.execute("COMMIT")
    except BaseException:
        db.conn.execute("ROLLBACK")
        raise
    return {"files": len(rows), "described": described, "changed": changed}


def insert(db: Any, storage: Any, cfg: Any, uploader_id: int, text: str, title: str = "",
           read_level: int = 0, download_level: int = 10) -> Dict[str, Any]:
    """Die CD als Ordner „CD: Titel“ mit einem Dateibereich je Verzeichnis anlegen."""
    source = check_source(storage, text)
    known = discs(storage.base)
    real = os.path.realpath(str(source))
    if any(os.path.realpath(d["source"]) == real for d in known.values()):
        raise CdError("Diese CD ist schon eingelegt.")
    found = contents(source)
    if not found:
        raise CdError("Auf dieser CD sind keine Dateien.")
    groups = _groups(found)
    if len(groups) > MAX_AREAS:
        raise CdError("Mehr als %d Verzeichnisse: bitte einen Unterordner wählen." % MAX_AREAS)
    title = (title or source.stem).strip()[:26] or "CD"
    cid = str(max([int(k) for k in known] + [0]) + 1)
    while any(a["tag"].lower().startswith("cd%s-" % cid) for a in db.all_areas("f")):
        cid = str(int(cid) + 1)
    newest = int(time.time()) - OLD
    described = 0
    catalog = _catalog(source, found)
    db.conn.execute("BEGIN")
    try:
        folder = db.create_folder("f", None, "CD: " + title, "Nur zum Herunterladen")
        for n, (directory, entries) in enumerate(groups.items(), 1):
            name = directory if len(directory) <= 30 else "…" + directory[-29:]
            area = db.conn.execute(
                "INSERT INTO file_areas (tag,name,description,read_level,download_level,upload_level,sort,folder_id) "
                "VALUES (?,?,?,?,?,255,?,?)",
                ("cd%s-%d" % (cid, n), name or ROOT_NAME, directory[:60], read_level, download_level, n * 10, folder)).lastrowid
            listed = _listing(source, entries, cfg)
            for entry in entries:
                short = entry.path.rpartition("/")[2]
                desc = _describe(source, entry, listed, catalog)
                described += bool(desc)
                fid = db.add_file(area, short, desc, entry.size, "", uploader_id)
                db.conn.execute("UPDATE files SET stored=?, uploaded=? WHERE id=?",
                                ("%s%s:%s" % (PREFIX, cid, entry.path), min(entry.date or newest, newest), fid))
        known[cid] = {"source": str(source), "title": title, "folder": folder, "inserted": int(time.time()),
                      "files": len(found), "size": sum(e.size for e in found.values())}
        _save(storage.base, known)
        db.conn.execute("COMMIT")
    except BaseException:
        db.conn.execute("ROLLBACK")
        raise
    return {"id": cid, "title": title, "files": len(found), "areas": len(groups), "described": described}


def eject(db: Any, base: Path, cid: str) -> Dict[str, Any]:
    """Bereiche und Einträge einer CD entfernen. Die ISO-Datei bzw. der Ordner bleibt liegen."""
    known = discs(base)
    disc = known.pop(str(cid), None)
    if disc is None:
        raise CdError("Diese CD ist nicht eingelegt.")
    mask = "%s%s:%%" % (PREFIX, int(cid))
    db.conn.execute("BEGIN")
    try:
        areas = [r[0] for r in db.conn.execute("SELECT DISTINCT area_id FROM files WHERE stored LIKE ?", (mask,))]
        removed = db.conn.execute("DELETE FROM files WHERE stored LIKE ?", (mask,)).rowcount
        for area in areas:
            db.delete_area("f", area)                           # bleibt, wenn dort inzwischen andere Dateien liegen
        if not db.conn.execute("SELECT 1 FROM file_areas WHERE folder_id=?", (disc["folder"],)).fetchone():
            db.delete_folder("f", disc["folder"])
        _save(base, known)
        db.conn.execute("COMMIT")
    except BaseException:
        db.conn.execute("ROLLBACK")
        raise
    shutil.rmtree(str(Path(base) / "data" / "cdcache" / str(int(cid))), ignore_errors=True)
    return {"removed": removed, "title": disc["title"]}
