"""Sicherung und Wiederherstellung: Datenbank (konsistent), Konfiguration, Themes, Dateien, Doors."""
from __future__ import annotations

import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Tuple

PREFIX = "phosphor-"
MARKER = ".phosphor-backup"          # liegt im zweiten Ziel; fehlt er, ist Stick oder Netzlaufwerk nicht eingehängt


class BackupError(Exception):
    pass


def backup_dir(base_dir: Path) -> Path:
    return Path(base_dir) / "data" / "backups"


def _order(p: Path):
    """Sortierung nach Zeitstempel, bei gleicher Sekunde nach laufender Nummer (…-2, …-3)."""
    m = re.match(r"^%s(\d{8}-\d{6})(?:-(\d+))?\.tar\.gz$" % PREFIX, p.name)
    return (m.group(1), int(m.group(2) or 1)) if m else (p.name, 0)


def _private(path: Path, mode: int) -> None:
    try:
        os.chmod(str(path), mode)
    except OSError:                                                   # z. B. FAT/SMB: keine Unix-Rechte
        pass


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
    _private(out, 0o700)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest, n = out / ("%s%s.tar.gz" % (PREFIX, stamp)), 1
    while dest.exists():
        n += 1
        dest = out / ("%s%s-%d.tar.gz" % (PREFIX, stamp, n))
    os.close(os.open(str(dest), os.O_WRONLY | os.O_CREAT, 0o600))       # Sicherungen enthalten Passwörter und die Datenbank
    _private(dest, 0o600)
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


# --- Zweites Ziel (USB-Stick, Netzlaufwerk, Cloud-Ordner) und eigener Befehl ----------------------------------

def set_target(base_dir: Path, path: str) -> str:
    """Prüft einen Ordner als zweites Ziel und legt die Kennzeichen-Datei hinein. Leer = kein zweites Ziel."""
    text = str(path or "").strip()
    if not text:
        return ""
    target = Path(os.path.expanduser(text))
    if not target.is_absolute():
        raise BackupError("Bitte einen vollständigen Pfad angeben.")
    if not target.is_dir():
        raise BackupError("Diesen Ordner gibt es nicht: %s" % target)
    real, base = target.resolve(), Path(base_dir).resolve()
    if real == base or base in real.parents or real in base.parents:
        raise BackupError("Das Ziel darf weder im Ordner der BBS liegen noch ihn enthalten.")
    try:
        (real / MARKER).write_text("Phosphor BBS backup target\n", encoding="utf-8")
    except OSError as exc:
        raise BackupError("In diesen Ordner kann nicht geschrieben werden: %s" % exc)
    return str(real)


def mirror_sources(base_dir: Path, areas: List[Tuple[str, Path]]) -> List[Tuple[str, Path]]:
    """(Unterordner im Ziel, Quelle) für den Dateiabgleich: data/files und Bereichsordner außerhalb davon."""
    main = Path(base_dir) / "data" / "files"
    out = [("files", main)]
    top = main.resolve()
    for tag, folder in areas:
        real = Path(folder).resolve()
        if real != top and top not in real.parents:
            out.append(("files-extern/%s" % re.sub(r"[^A-Za-z0-9_\-]", "_", tag), Path(folder)))
    return out


def _copy(src: Path, dest: Path) -> None:
    part = dest.with_name(dest.name + ".part")
    shutil.copyfile(str(src), str(part))
    try:
        shutil.copystat(str(src), str(part))
    except OSError:
        pass
    os.replace(str(part), str(dest))


def _mirror(source: Path, dest: Path, result: Dict[str, Any]) -> None:
    """Kopiert neue und geänderte Dateien. Im Ziel wird nie etwas gelöscht."""
    for folder, dirs, names in os.walk(str(source)):
        dirs.sort()
        here = dest / Path(folder).relative_to(source)
        here.mkdir(parents=True, exist_ok=True)
        for name in sorted(names):
            p = Path(folder) / name
            if p.is_symlink() or not p.is_file():
                continue
            out = here / name
            try:
                st = p.stat()
                if out.exists():
                    old = out.stat()
                    if old.st_size == st.st_size and abs(old.st_mtime - st.st_mtime) < 3:     # FAT: 2 s genau
                        result["unchanged"] += 1
                        continue
                _copy(p, out)
                result["copied"] += 1
            except OSError as exc:
                result["failed"] += 1
                result["error"] = "%s: %s" % (p.name, exc)


def sync_target(target: str, archive: Path, sources: List[Tuple[str, Path]], keep: int) -> Dict[str, Any]:
    result: Dict[str, Any] = {"ok": False, "error": "", "copied": 0, "unchanged": 0, "failed": 0}
    dest = Path(target)
    if not (dest / MARKER).is_file():
        result["error"] = "Ziel nicht erreichbar oder nicht eingerichtet: %s" % target
        return result
    try:
        _copy(archive, dest / archive.name)
        _private(dest / archive.name, 0o600)
        if keep > 0:
            for old in sorted(dest.glob(PREFIX + "*.tar.gz"), key=_order)[:-keep]:
                old.unlink()
        for sub, source in sources:
            if source.is_dir():
                _mirror(source, dest / sub, result)
    except OSError as exc:
        result["error"] = str(exc)
        return result
    result["ok"] = not result["failed"]
    return result


def run_command(command: str, archive: Path) -> Dict[str, Any]:
    """Eigener Befehl nach der Sicherung, ohne Shell; {file} wird durch das Archiv ersetzt."""
    try:
        argv = [a.replace("{file}", str(archive)) for a in shlex.split(command)]
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    text = done.stdout.decode("utf-8", "replace").strip()[-300:]
    return {"ok": done.returncode == 0, "error": "" if done.returncode == 0 else "Code %d: %s" % (done.returncode, text)}


def finish(base_dir: Path, archive: Path, cfg, sources: List[Tuple[str, Path]]) -> Dict[str, Any]:
    """Nach dem Packen: zweites Ziel und Befehl bedienen und den Stand für die Oberfläche merken."""
    status: Dict[str, Any] = {"time": int(time.time()), "archive": archive.name, "target": None, "command": None}
    if cfg.backup_target:
        status["target"] = sync_target(cfg.backup_target, archive, sources if cfg.backup_mirror else [], cfg.backup_keep)
    if cfg.backup_command:
        status["command"] = run_command(cfg.backup_command, archive)
    try:
        (backup_dir(base_dir) / "status.json").write_text(json.dumps(status), encoding="utf-8")
    except OSError:
        pass
    return status


def read_status(base_dir: Path) -> Dict[str, Any]:
    try:
        data = json.loads((backup_dir(base_dir) / "status.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def problems(status: Dict[str, Any]) -> List[str]:
    return [status[k]["error"] or "?" for k in ("target", "command") if status.get(k) and not status[k]["ok"]]
