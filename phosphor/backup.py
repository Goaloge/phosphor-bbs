"""Sicherung und Wiederherstellung: Datenbank (konsistent), Konfiguration, Themes, Dateien, Doors."""
from __future__ import annotations

import io
import os
import re
import shutil
import tarfile
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import List

PREFIX = "phosphor-"


class BackupError(Exception):
    pass


def backup_dir(base_dir: Path) -> Path:
    return Path(base_dir) / "data" / "backups"


def _order(p: Path):
    """Sortierung nach Zeitstempel, bei gleicher Sekunde nach laufender Nummer (…-2, …-3)."""
    m = re.match(r"^%s(\d{8}-\d{6})(?:-(\d+))?\.tar\.gz$" % PREFIX, p.name)
    return (m.group(1), int(m.group(2) or 1)) if m else (p.name, 0)


def list_backups(base_dir: Path) -> List[Path]:
    d = backup_dir(base_dir)
    return sorted(d.glob(PREFIX + "*.tar.gz"), key=_order) if d.exists() else []


def _add_doors(tar: tarfile.TarFile, root: Path) -> None:
    """Ganze Door-Ordner (Programm, Einstellungen, Spielstände). Links bleiben draußen,
    Dateien werden erst ganz gelesen: ein laufendes Spiel darf sie währenddessen ändern oder löschen."""
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        here = Path(folder)
        rel = PurePosixPath("doors", *here.relative_to(root).parts)
        tar.add(here, arcname=str(rel), recursive=False)
        for name in sorted(names):
            p = here / name
            if p.is_symlink() or not p.is_file():
                continue
            try:
                data = p.read_bytes()
                info = tarfile.TarInfo(str(rel / name))
                st = p.stat()
            except FileNotFoundError:
                continue
            info.size, info.mtime, info.mode = len(data), int(st.st_mtime), st.st_mode & 0o777
            tar.addfile(info, io.BytesIO(data))


def pack(base_dir: Path, db_snapshot: Path, include_files: bool = True, keep: int = 7) -> Path:
    """Packt einen DB-Schnappschuss plus config/, themes/, doors/ und optional data/files/ in ein tar.gz."""
    base = Path(base_dir)
    out = backup_dir(base)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest, n = out / ("%s%s.tar.gz" % (PREFIX, stamp)), 1
    while dest.exists():
        n += 1
        dest = out / ("%s%s-%d.tar.gz" % (PREFIX, stamp, n))
    with tarfile.open(dest, "w:gz") as tar:
        tar.add(db_snapshot, arcname="data/bbs.db")
        for sub in ("config", "themes", "lang", "plugins", "data/plugins"):
            if (base / sub).exists():
                tar.add(base / sub, arcname=sub)
        if (base / "gallery").is_dir():
            tar.add(base / "gallery", arcname="gallery")
        if (base / "doors").is_dir():
            _add_doors(tar, base / "doors")
        if include_files and (base / "data" / "files").exists():
            tar.add(base / "data" / "files", arcname="data/files")
    if keep > 0:
        for old in list_backups(base)[:-keep]:
            old.unlink()
    return dest


def create_backup(base_dir: Path, db, include_files: bool = True, keep: int = 7) -> Path:
    """Synchrone Komplettsicherung (für Kommandozeile und Tests)."""
    base = Path(base_dir)
    (base / "data").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(base / "data")) as tmp:
        snap = Path(tmp) / "bbs.db"
        db.vacuum_into(str(snap))
        return pack(base, snap, include_files, keep)


def _check_member(m: tarfile.TarInfo) -> None:
    parts = PurePosixPath(m.name).parts
    if m.name.startswith("/") or ".." in parts or not (m.isfile() or m.isdir()):
        raise BackupError("unsafe entry in archive: %s" % m.name)
    allowed = parts and (parts[0] in ("config", "themes", "lang", "plugins", "doors", "gallery") or parts[:2] in (("data", "bbs.db"), ("data", "files"), ("data", "plugins")))
    if not allowed:
        raise BackupError("unexpected entry in archive: %s" % m.name)


def restore_backup(archive: Path, base_dir: Path) -> None:
    """Stellt eine Sicherung wieder her. Die BBS darf dabei NICHT laufen."""
    base = Path(base_dir)
    try:
        tar = tarfile.open(archive, "r:*")
    except (tarfile.TarError, OSError) as exc:
        raise BackupError("cannot read archive: %s" % exc)
    with tar, tempfile.TemporaryDirectory(dir=str(base)) as tmp:
        members = tar.getmembers()
        for m in members:
            _check_member(m)
        if not any(m.name == "data/bbs.db" for m in members):
            raise BackupError("archive contains no database")
        tar.extractall(tmp, members=members)
        db_path = base / "data" / "bbs.db"
        if db_path.exists():
            shutil.copy2(db_path, str(db_path) + ".before-restore")
        for suffix in ("-wal", "-shm"):
            Path(str(db_path) + suffix).unlink(missing_ok=True)
        for rel in ("config", "themes", "lang", "plugins", "gallery", "data/files", "data/plugins"):
            src = Path(tmp) / rel
            if src.exists():
                dst = base / rel
                if dst.exists():
                    shutil.rmtree(dst)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
        # Doors einzeln ersetzen: später installierte Spiele bleiben erhalten
        doors = Path(tmp) / "doors"
        if doors.is_dir():
            (base / "doors").mkdir(exist_ok=True)
            for src in doors.iterdir():
                dst = base / "doors" / src.name
                if dst.is_dir() and not dst.is_symlink():
                    shutil.rmtree(dst)
                elif dst.exists() or dst.is_symlink():
                    dst.unlink()
                shutil.move(str(src), str(dst))
        (base / "data").mkdir(parents=True, exist_ok=True)
        shutil.move(str(Path(tmp) / "data" / "bbs.db"), str(db_path))
