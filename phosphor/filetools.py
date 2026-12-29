"""Sysop-Werkzeuge für Dateien: Mass-Import aus `import/`, Umbenennen, Beschreibung ändern, Verschieben.

Importiert wird nur aus dem festen Ordner `<instanz>/import/`:
  import/<bereichs-kürzel>/datei.zip   -> in diesen Dateibereich
  import/datei.zip                     -> in den Bereich, den der Sysop beim Aufruf wählt (`--area`)
  import/datei.zip.desc                -> Beschreibung (Text), wird mit der Datei übernommen
Symlinks, versteckte Dateien und Unterordner tieferer Ebene werden ignoriert.
"""
from __future__ import annotations

import fnmatch
import hashlib
import logging
import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import archives, descriptions, indexfile
from .files import _inspect_zip, safe_name

log = logging.getLogger("phosphor.filetools")

MAX_FILES = 500            # Dateien pro Lauf aus import/
MAX_DESC = descriptions.MAX_DESC
MAX_NAME = 80


@dataclass
class Candidate:
    path: Path
    area_tag: Optional[str]            # None = Standardbereich des Aufrufs
    name: str = ""
    size: int = 0
    sha: str = ""
    desc: str = ""
    problem: str = ""                  # leer = in Ordnung, sonst Grund fürs Überspringen (Text-Schlüssel)
    in_place: bool = False             # liegt schon im Bereichsordner (Mass-Upload)
    source: str = ""                   # woher die Beschreibung stammt
    trusted: bool = False              # vom Sysop entpackt: die Upload-Größengrenze gilt nicht


def import_dir(base: Path) -> Path:
    return Path(base) / "import"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _plain(p: Path) -> bool:
    """Normale, nicht versteckte Datei (keine Links)."""
    return not p.name.startswith(".") and p.is_file() and not p.is_symlink()


def ignored(name: str, patterns: Sequence[str]) -> bool:
    low = name.lower()
    return any(fnmatch.fnmatchcase(low, p.lower()) for p in patterns)


def skip_patterns(cfg: Any) -> List[str]:
    return list(cfg.import_ignore) + list(cfg.index_files) + ["*.desc"]


def find_files(base: Path, ignore: Sequence[str] = ("*.desc",)) -> List[Candidate]:
    """Alle importierbaren Dateien aus `import/` (höchstens MAX_FILES), Bereichsordner zuerst. `.desc`-Dateien sind Beiwerk."""
    root = import_dir(base)
    if not root.is_dir() or root.is_symlink():
        return []
    skip = list(ignore) + ["*.desc"]
    found: List[Candidate] = []
    entries = sorted(root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    for entry in entries:
        if entry.name.startswith(".") or entry.is_symlink():
            continue
        if entry.is_dir():
            for f in sorted(entry.iterdir(), key=lambda p: p.name.lower()):
                if _plain(f) and not ignored(f.name, skip):
                    found.append(Candidate(f, entry.name))
        elif _plain(entry) and not ignored(entry.name, skip):
            found.append(Candidate(entry, None))
        if len(found) >= MAX_FILES:
            break
    return found[:MAX_FILES]


def _known(storage: Any) -> Set[Tuple[int, int]]:
    """Geräte-/Inode-Paare aller Dateien, die schon in der Datenbank stehen."""
    out: Set[Tuple[int, int]] = set()
    for f in storage.db.files_for_storage():
        if (f["stored"] or "").startswith("cd:"):
            continue
        try:
            st = storage.path(f).stat()
        except OSError:
            continue
        out.add((st.st_dev, st.st_ino))
    return out


def scan_areas(storage: Any, cfg: Any, area_ids: Optional[Sequence[int]] = None, min_age: int = 0) -> List[Candidate]:
    """Mass-Upload: Dateien in den Bereichsordnern, die noch keinen Datenbankeintrag haben (ohne Obergrenze: alles, was neu ist).
    `min_age` überspringt Dateien, die gerade erst geändert wurden (vielleicht wird noch kopiert)."""
    known = _known(storage)
    found: List[Candidate] = []
    now = time.time()
    for area in storage.db.all_areas("f"):
        if area_ids is not None and area["id"] not in area_ids:
            continue
        folder = storage.area_dir(area)
        if not folder.is_dir() or (area.get("path") and not storage.allowed(folder)):
            continue
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
        except OSError as exc:
            log.warning("Mass-Upload: %s nicht lesbar: %s", folder, exc)
            continue
        for f in entries:
            if not _plain(f) or ignored(f.name, skip_patterns(cfg)):
                continue
            st = f.stat()
            if (st.st_dev, st.st_ino) in known or (min_age and now - st.st_mtime < min_age):
                continue
            found.append(Candidate(f, area["tag"], in_place=True))
    return found


def clean_name(name: str) -> str:
    """Wie `safe_name`, aber zu lange Namen behalten ihre Endung."""
    if len(name) > MAX_NAME:
        stem, dot, ext = name.rpartition(".")
        if dot and len(ext) <= 10:
            name = stem[:MAX_NAME - len(ext) - 1] + "." + ext
    return safe_name(name)


def prepare(cfg: Any, cands: List[Candidate], progress: Any = None, checked: Optional[Dict[str, Any]] = None) -> None:
    """Der langsame Teil (Hash, ZIP-Prüfung, Beschreibung, Virenscan): ohne Datenbank, darf in einem Thread laufen.

    `checked` merkt sich bestandene Dateien: sind Größe, Änderungszeit und Prüfeinstellungen noch gleich (Probelauf, dann
    Übernehmen), wird die Datei nicht noch einmal ganz gelesen. Die Beschreibung wird immer neu ermittelt."""
    limit = cfg.file_max_mb * 1024 * 1024
    ion: Dict[str, Dict[str, str]] = {}
    for done, c in enumerate(cands):
        if progress:
            progress(done, len(cands), c.path.name)
        try:
            c.name = clean_name(c.path.name)
            stat = c.path.stat()
            c.size = stat.st_size
            if c.size == 0:
                c.problem = "empty"
                continue
            if c.size > limit and not (c.in_place or c.trusted):       # vom Sysop selbst in den Ordner gelegte Dateien dürfen größer sein
                c.problem = "toobig"
                continue
            key = (stat.st_size, stat.st_mtime_ns, cfg.import_check_zip, cfg.scan_command)
            known = checked.get(str(c.path)) if checked is not None else None
            sha = known[1] if known and known[0] == key else ""
            c.sha = sha or _sha256(c.path)
            if not sha and c.name.lower().endswith(".zip") and not _inspect_zip(c.path, cfg.import_check_zip)[0]:
                c.problem = "zip"
                continue
            text, c.source = descriptions.describe(c.path, cfg.desc_sources, ion_cache=ion, index_cfg=cfg)
            c.desc = text or descriptions.clean(cfg.import_no_desc)
            cmd = cfg.scan_command.strip()
            if cmd and not sha:
                argv = [a.replace("{file}", str(c.path)) for a in shlex.split(cmd)]
                try:
                    rc = subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180).returncode
                except (OSError, subprocess.TimeoutExpired):
                    log.error("Scan-Befehl nicht ausführbar: %s", cmd)
                    rc = 1
                if rc != 0:
                    c.problem = "scan"
            if checked is not None and not c.problem:
                checked[str(c.path)] = (key, c.sha)
        except OSError as exc:
            log.warning("Import: %s nicht lesbar: %s", c.path, exc)
            c.problem = "read"


def unpack_prepare(cfg: Any, archive: Path, name: str, area_tag: str, tmp: Path) -> List[Candidate]:
    """Archiv nach `tmp` entpacken und die Dateien für `commit` vorbereiten (ohne Datenbank, darf in einem Thread laufen).
    Ordner im Archiv werden nicht übernommen: Dateibereiche sind flach. Wirft archives.ArchiveError."""
    found = archives.extract(archive, name, tmp, cfg)
    skip = skip_patterns(cfg)
    cands = [Candidate(p, area_tag, trusted=True) for p in found if _plain(p) and not ignored(p.name, skip)]
    prepare(cfg, cands)
    return cands


def uploader_for(db: Any, cfg: Any, fallback: int) -> int:
    user = db.get_user_by_handle(cfg.import_uploader) if cfg.import_uploader.strip() else None
    return user["id"] if user else fallback


def commit(db: Any, storage: Any, cands: List[Candidate], uploader_id: int,
           default_area: Optional[Dict[str, Any]] = None, dry_run: bool = False) -> List[Dict[str, Any]]:
    """Übernimmt die geprüften Dateien. Liefert pro Datei {name, file, area, status, id, description}; status ist `ok` oder der Grund
    fürs Überspringen (`empty`, `toobig`, `zip`, `scan`, `read`, `dup`, `noarea`). `dry_run` ändert nichts."""
    areas = {a["tag"].lower(): a for a in db.all_areas("f")}
    report: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    known = _known(storage) if any(c.in_place for c in cands) else set()
    for c in cands:
        area = areas.get(c.area_tag.lower()) if c.area_tag else default_area
        row = {"name": c.name or c.path.name, "file": c.path.name, "area": area["name"] if area else (c.area_tag or "-"),
               "status": "ok", "id": 0, "description": c.desc, "source": c.source}
        report.append(row)
        if c.problem:
            row["status"] = c.problem
            continue
        if area is None:
            row["status"] = "noarea"
            continue
        if c.in_place:
            try:
                st = c.path.stat()
            except OSError:
                row["status"] = "read"
                continue
            if (st.st_dev, st.st_ino) in known:                      # inzwischen von jemand anderem eingetragen
                row["status"] = "dup"
                continue
        if c.sha in seen or db.find_file_by_hash(c.sha):
            row["status"] = "dup"
            continue
        seen.add(c.sha)
        if dry_run:
            continue
        fid = db.add_file(area["id"], c.name, c.desc, c.size, c.sha, uploader_id, "ok")
        side = c.path.with_name(c.path.name + ".desc")
        try:
            if c.in_place:
                row["name"] = storage.adopt(fid, c.path, c.name).name
                db.update_file(fid, name=row["name"])
            else:
                storage.place(fid, c.path, area["id"], c.name)
        except (OSError, ValueError) as exc:
            db.delete_file(fid)
            log.error("Import: %s konnte nicht übernommen werden: %s", c.path, exc)
            row["status"] = "read"
            continue
        if _plain(side):
            side.unlink(missing_ok=True)
        row["id"] = fid
    return report


def mass_upload(db: Any, storage: Any, cfg: Any, uploader_id: int, area_ids: Optional[Sequence[int]] = None,
                dry_run: bool = False, min_age: int = 0, progress: Any = None,
                checked: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Alles in einem Aufruf (GUI, Kommandozeile, Zeitplan)."""
    cands = scan_areas(storage, cfg, area_ids, min_age)
    prepare(cfg, cands, progress, checked)
    report = commit(db, storage, cands, uploader_for(db, cfg, uploader_id), dry_run=dry_run)
    return report + apply_index(db, storage, cfg, area_ids, dry_run, report)


def apply_index(db: Any, storage: Any, cfg: Any, area_ids: Optional[Sequence[int]] = None, dry_run: bool = False,
                skip: Sequence[Dict[str, Any]] = ()) -> List[Dict[str, Any]]:
    """Nacharbeit zum Mass-Upload je Bereichsordner mit Indexdatei: Beschreibungen vorhandener Dateien aktualisieren (`index_update`)
    und eine vollständig eingelesene Liste wegräumen (`index_delete`). Liefert Berichtszeilen mit Status `update`."""
    report: List[Dict[str, Any]] = []
    if not (cfg.index_update or cfg.index_delete):
        return report
    fresh = {r["id"] for r in skip if r.get("id")}                    # gerade erst eingetragen: nicht gleich wieder ändern
    for area in db.all_areas("f"):
        if area_ids is not None and area["id"] not in area_ids:
            continue
        folder = storage.area_dir(area)
        if not folder.is_dir() or (area.get("path") and not storage.allowed(folder)):
            continue
        listed = indexfile.read(folder, cfg)
        if not listed:
            continue
        here: Dict[str, int] = {}
        for f in db.files_for_storage():
            if f["area_id"] == area["id"] and f["stored"]:
                path = storage.path(f)
                if path.parent == folder:
                    here[path.name.lower()] = f["id"]
        if cfg.index_update:
            for name, fid in sorted(here.items()):
                row = db.get_file(fid)
                if fid in fresh or not listed.get(name) or listed[name] == row["description"]:
                    continue
                report.append({"name": row["name"], "file": row["name"], "area": area["name"], "status": "update", "id": fid,
                               "description": listed[name], "source": "index"})
                if not dry_run:
                    db.update_file(fid, description=listed[name])
        if cfg.index_delete and not dry_run:
            present = [p for p in folder.iterdir() if _plain(p) and not ignored(p.name, skip_patterns(cfg))]
            on_disk = {p.name.lower() for p in present}
            waiting = [n for n in listed if "." in n and n not in on_disk]           # gelistet, aber noch nicht kopiert
            if all(p.name.lower() in here for p in present) and not waiting:
                _retire(storage, area, indexfile.find(folder, cfg))
    return report


def _retire(storage: Any, area: Dict[str, Any], path: Optional[Path]) -> None:
    """Die Liste nicht löschen, sondern nach data/backups verschieben."""
    if path is None:
        return
    target = storage.base / "data" / "backups"
    try:
        target.mkdir(parents=True, exist_ok=True)
        dest = storage.free_name(target, "index-%s-%s-%s" % (area["tag"], time.strftime("%Y%m%d-%H%M%S"), path.name))
        storage._move(path, dest)
    except (OSError, ValueError) as exc:
        log.warning("Indexdatei %s nicht weggeräumt: %s", path, exc)


def import_all(server: Any, uploader_id: int, default_area: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Alles in einem Aufruf (für die Kommandozeile und Tests)."""
    cands = find_files(server.base_dir, skip_patterns(server.config))
    prepare(server.config, cands)
    report = commit(server.db, server.storage, cands, uploader_for(server.db, server.config, uploader_id), default_area)
    done = sum(1 for r in report if r["status"] == "ok")
    server.audit("file import: %d imported, %d skipped" % (done, len(report) - done))
    return report


def rename_file(db: Any, file_id: int, name: Optional[str] = None, description: Optional[str] = None, storage: Any = None) -> Dict[str, Any]:
    """Name und/oder Beschreibung ändern (None = unverändert). Der Name wird wie bei Uploads bereinigt."""
    f = db.get_file(file_id)
    if f is None:
        raise ValueError("unknown file")
    fields: Dict[str, Any] = {}
    if name is not None:
        fields["name"] = safe_name(name)
    if description is not None:
        lines = ["".join(c for c in l if c.isprintable()).strip()[:60] for l in description.splitlines()]
        fields["description"] = "\n".join([l for l in lines if l][:4])[:MAX_DESC]
    if fields:
        db.update_file(file_id, **fields)
        if storage is not None and "name" in fields:
            try:
                storage.refile(file_id)                              # auch auf der Platte umbenennen
            except (OSError, ValueError):
                db.update_file(file_id, name=f["name"])
                raise ValueError("die Datei ließ sich nicht umbenennen")
    return db.get_file(file_id)


def move_file(db: Any, file_id: int, area_id: int, storage: Any = None) -> Dict[str, Any]:
    f = db.get_file(file_id)
    if f is None or not any(a["id"] == area_id for a in db.all_areas("f")):
        raise ValueError("unknown file or area")
    db.update_file(file_id, area_id=area_id)
    if storage is not None:
        try:
            storage.refile(file_id)                                  # in den Ordner des neuen Bereichs
        except (OSError, ValueError):
            db.update_file(file_id, area_id=f["area_id"])
            raise ValueError("die Datei ließ sich nicht verschieben")
    return db.get_file(file_id)
