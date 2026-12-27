"""Ablage der Dateibereiche auf der Festplatte: jeder Dateibereich hat einen Ordner, die Dateien liegen dort unter ihrem Originalnamen.

- Ohne eigenen Pfad ist der Ordner eines Bereichs `data/files/areas/<kürzel>/`. Ein eigener Pfad (`file_areas.path`, relativ zur Instanz oder
  absolut) muss unterhalb einer erlaubten Wurzel liegen: `data/files` oder ein Eintrag in `file_roots` der Konfiguration.
- In `files.stored` steht der vollständige Speicherort einer Datei (relativ zur Instanz, wenn er darin liegt). Ist das Feld leer, ist es eine
  Datei aus der Zeit davor: sie liegt als `data/files/<Nummer>` und bleibt dort, bis sie ausdrücklich umgezogen wird (`relocate`).
- Symlinks werden weder gelesen noch überschrieben. Vorhandene Dateien werden nie überschrieben: bei gleichem Namen bekommt die neue einen
  Zusatz „name (2).ext“.
"""
from __future__ import annotations

import errno
import json
import logging
import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import cdrom

log = logging.getLogger("phosphor.storage")

MAX_PATH = 400
MAX_SUFFIX = 1000


class StorageError(ValueError):
    pass


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


class Storage:
    def __init__(self, base: Path, db: Any, file_roots: Optional[List[str]] = None, files_dir: str = ""):
        self.base = Path(os.path.abspath(str(base)))
        self.db = db
        self.legacy = self.base / "data" / "files"
        self.file_roots = list(file_roots or [])
        self.files_dir = (files_dir or "").strip()           # zentraler Ordner für die Bereiche ("" = data/files/areas)

    # --- Pfade -------------------------------------------------------------------------------------------------
    def _abs(self, text: str) -> Path:
        p = Path(os.path.expanduser(text))
        return p if p.is_absolute() else self.base / p

    def roots(self) -> List[Path]:
        """Erlaubte Wurzeln (aufgelöst). Wurzeln, die die Instanz selbst enthalten, werden nicht akzeptiert."""
        out = [Path(os.path.realpath(str(self.legacy)))]
        inst = Path(os.path.realpath(str(self.base)))
        for entry in self.file_roots + ([self.files_dir] if self.files_dir else []):
            root = Path(os.path.realpath(str(self._abs(str(entry)))))
            if _inside(inst, root):                             # z. B. „/“ oder der Instanzordner selbst: zu weit
                log.warning("file_roots: %s wird ignoriert (enthält die Instanz)", entry)
                continue
            out.append(root)
        return out

    def allowed(self, path: Path) -> bool:
        real = Path(os.path.realpath(str(path)))
        legacy = Path(os.path.realpath(str(self.legacy)))        # data/files selbst bleibt den alten Nummern-Dateien vorbehalten
        return real != legacy and any(_inside(real, r) for r in self.roots())

    def _store_form(self, path: Path) -> str:
        """So wird ein Ort in der Datenbank gespeichert: relativ, wenn er in der Instanz liegt (dann darf die Instanz umziehen)."""
        p = Path(os.path.abspath(str(path)))
        return p.relative_to(self.base).as_posix() if _inside(p, self.base) else str(p)

    def central_dir(self) -> Path:
        """Ordner, unter dem Bereiche ohne eigenen Pfad liegen."""
        if self.files_dir:
            path = self._abs(self.files_dir)
            if not _inside(Path(os.path.realpath(str(self.base))), Path(os.path.realpath(str(path)))):
                return Path(os.path.abspath(str(path)))
            log.warning("files_dir: %s wird ignoriert (enthält die Instanz)", self.files_dir)
        return self.legacy / "areas"

    def default_dir(self, tag: str) -> Path:
        return self.central_dir() / "".join(c if c.isalnum() or c in "-_" else "_" for c in tag.lower())

    def area_dir(self, area: Dict[str, Any]) -> Path:
        text = (area.get("path") or "").strip()
        return self._abs(text) if text else self.default_dir(area["tag"])

    def check_area_path(self, text: str, area_id: Optional[int] = None) -> str:
        """Eingegebenen Pfad prüfen. Gibt die zu speichernde Form zurück ('' = Standardordner). Wirft StorageError."""
        text = (text or "").strip()
        if not text:
            return ""
        if len(text) > MAX_PATH or any(ord(c) < 32 for c in text):
            raise StorageError("Pfad zu lang oder mit Steuerzeichen.")
        path = Path(os.path.abspath(str(self._abs(text))))
        if not self.allowed(path):
            raise StorageError("Der Ordner muss unterhalb von data/files oder eines Eintrags in file_roots liegen: %s" % text)
        real = os.path.realpath(str(path))
        if real in (os.path.realpath(str(self.legacy / "areas")), os.path.realpath(str(self.central_dir()))):
            raise StorageError("Der zentrale Dateiordner selbst kann kein Bereichsordner sein.")
        for a in self.db.all_areas("f"):
            if a["id"] != area_id and os.path.realpath(str(self.area_dir(a))) == real:
                raise StorageError("Diesen Ordner benutzt schon der Bereich „%s“." % a["name"])
        if path.exists() and not path.is_dir():
            raise StorageError("Das ist eine Datei, kein Ordner.")
        return self._store_form(path)

    def path(self, file: Dict[str, Any]) -> Path:
        """Wo die Datei liegt. Wird aus der Datenbank neu gelesen, damit eine ältere Liste nach einem Umzug nicht ins Leere zeigt."""
        row = self.db.get_file(file["id"]) or file
        stored = row.get("stored") or ""
        if stored.startswith(cdrom.PREFIX):                  # Datei auf einer eingelegten CD
            return cdrom.path_for(self.base, stored)
        return self._abs(stored) if stored else self.legacy / str(row["id"])

    def _on_cd(self, file: Dict[str, Any]) -> str:
        stored = file.get("stored")
        if stored is None:
            stored = (self.db.get_file(file["id"]) or {}).get("stored")
        return stored if (stored or "").startswith(cdrom.PREFIX) else ""

    def available(self, file: Dict[str, Any]) -> bool:
        if self._on_cd(file):                                # nicht erst aus der ISO holen, nur nachsehen
            return cdrom.available(self, self._on_cd(file))
        p = self.path(file)
        return p.is_file() and not p.is_symlink() and (not (file.get("stored") or "") or self.allowed(p))

    # --- Schreiben ----------------------------------------------------------------------------------------------
    @staticmethod
    def free_name(folder: Path, name: str) -> Path:
        """Ein Ziel in `folder`, das es noch nicht gibt: erst der Originalname, sonst „name (2).ext“ … (Groß/Klein egal)."""
        taken = set()
        if folder.is_dir():
            taken = {n.lower() for n in os.listdir(str(folder))}
        if name.lower() not in taken:
            return folder / name
        stem, dot, ext = name.rpartition(".")
        if not dot:
            stem, ext = name, ""
        for n in range(2, MAX_SUFFIX):
            candidate = "%s (%d)%s%s" % (stem, n, dot, ext)
            if candidate.lower() not in taken:
                return folder / candidate
        raise StorageError("Zu viele Dateien mit diesem Namen.")

    @staticmethod
    def _move(src: Path, dst: Path) -> None:
        try:
            os.rename(str(src), str(dst))
        except OSError as exc:
            if exc.errno != errno.EXDEV:                       # anderes Laufwerk: kopieren, dann erst löschen
                raise
            shutil.copy2(str(src), str(dst))
            os.unlink(str(src))

    def target_for(self, file_id: int, area: Dict[str, Any], name: str) -> Path:
        folder = self.area_dir(area)
        folder.mkdir(parents=True, exist_ok=True)
        if (area.get("path") or "") and not self.allowed(folder):
            raise StorageError("Ordner liegt nicht (mehr) unterhalb einer erlaubten Wurzel: %s" % folder)
        return self.free_name(folder, os.path.basename(name) or str(file_id))

    def place(self, file_id: int, source: Path, area_id: int, name: str) -> Path:
        """Eine neue (oder vorhandene) Datei in den Ordner des Bereichs legen und den Ort merken. Wirft OSError/StorageError."""
        area = self._area(area_id)
        target = self.target_for(file_id, area, name)
        self._move(Path(source), target)
        self.db.set_stored(file_id, self._store_form(target))
        return target

    def adopt(self, file_id: int, path: Path, name: str) -> Path:
        """Eine Datei, die schon im Bereichsordner liegt, dort eintragen; nur bei Bedarf (unerlaubte Zeichen) wird sie umbenannt."""
        path = Path(path)
        if name != path.name:
            target = self.free_name(path.parent, name)
            self._move(path, target)
            side = path.with_name(path.name + ".desc")
            if side.is_file() and not side.is_symlink():
                side.unlink()                                    # ihr Inhalt steht schon in der Datenbank
            path = target
        self.db.set_stored(file_id, self._store_form(path))
        return path

    def _area(self, area_id: int) -> Dict[str, Any]:
        for a in self.db.all_areas("f"):
            if a["id"] == area_id:
                return a
        raise StorageError("Dateibereich nicht gefunden.")

    def refile(self, file_id: int) -> Optional[Path]:
        """Nach Umbenennen oder Verschieben die Datei auf der Platte nachziehen. Alte Nummern-Dateien bleiben, wie sie sind."""
        f = self.db.get_file(file_id)
        if not f or not f.get("stored") or self._on_cd(f):
            return None
        src = self.path(f)
        if not src.is_file() or src.is_symlink():
            return None
        area = self._area(f["area_id"])
        want = self.area_dir(area) / f["name"]
        if os.path.abspath(str(want)) == os.path.abspath(str(src)):
            return src
        same_folder = os.path.abspath(str(src.parent)) == os.path.abspath(str(want.parent))
        if same_folder and src.name.lower() == want.name.lower():       # nur Groß/Klein geändert
            tmp = src.with_name(src.name + ".rename-tmp")
            self._move(src, tmp)
            self._move(tmp, want)
            self.db.set_stored(file_id, self._store_form(want))
            return want
        return self.place(file_id, src, f["area_id"], f["name"])

    def delete(self, file: Dict[str, Any]) -> None:
        """Datei von der Platte entfernen. Muss vor dem Löschen des Datenbankeintrags aufgerufen werden (oder mit der alten Zeile)."""
        if self._on_cd(file):                                # die CD bleibt, wie sie ist
            return
        p = self.path(file)
        try:
            if p.is_file() and not p.is_symlink() and (p.parent == self.legacy or self.allowed(p)):
                p.unlink()
        except OSError:
            log.exception("Datei konnte nicht gelöscht werden: %s", p)

    def check(self) -> Dict[str, int]:
        """Wie „Pack File Bases“, aber ohne zu löschen: Fehlendes als offline markieren, Größen nachziehen."""
        result = {"checked": 0, "offline": 0, "back": 0, "resized": 0}
        for f in self.db.files_for_storage():
            result["checked"] += 1
            there = self.available(f)
            size = self.path(f).stat().st_size if there and not self._on_cd(f) else f["size"]
            if not there:
                result["offline"] += 1
            elif f["offline"]:
                result["back"] += 1
            if size != f["size"]:
                result["resized"] += 1
            if bool(f["offline"]) == there or size != f["size"]:
                self.db.set_file_state(f["id"], not there, size)
        return result

    def pack(self, apply: bool = False) -> Dict[str, Any]:
        """„Pack File Bases“: Einträge entfernen, deren Datei fehlt. Ohne `apply` nur zählen.

        Fehlt der ganze Bereichsordner (z. B. Laufwerk nicht eingehängt), bleibt der Bereich unangetastet.
        """
        areas = {a["id"]: a for a in self.db.all_areas("f")}
        gone: List[Dict[str, Any]] = []
        skipped: set = set()
        for f in self.db.files_for_storage():
            if self.available(f):
                continue
            area = areas.get(f["area_id"])
            if area is None or not self.area_dir(area).is_dir():
                skipped.add(area["name"] if area else "?")
                continue
            gone.append(f)
        if apply:
            for f in gone:
                self.db.delete_file(f["id"])
        return {"missing": [f["name"] for f in gone], "skipped": sorted(skipped), "removed": len(gone) if apply else 0}

    # --- Umzug alter Dateien --------------------------------------------------------------------------------------
    def plan(self, include_placed: bool = False) -> List[Dict[str, Any]]:
        """Was würde ein Umzug tun? Ohne `include_placed` nur die alten Nummern-Dateien."""
        out: List[Dict[str, Any]] = []
        claimed: Dict[str, set] = {}
        areas = {a["id"]: a for a in self.db.all_areas("f")}
        for f in self.db.files_for_storage():
            if self._on_cd(f):
                continue
            if f["stored"] and not include_placed:
                continue
            area = areas.get(f["area_id"])
            if area is None:
                continue
            src = self.path(f)
            folder = self.area_dir(area)
            if f["stored"] and os.path.abspath(str(src.parent)) == os.path.abspath(str(folder)):
                continue
            item = {"id": f["id"], "name": f["name"], "area": area["tag"], "source": str(src), "target": "", "problem": ""}
            out.append(item)
            if not src.is_file() or src.is_symlink():
                item["problem"] = "fehlt"
                continue
            if (area.get("path") or "") and not self.allowed(folder):
                item["problem"] = "Ordner nicht erlaubt"
                continue
            taken = claimed.setdefault(str(folder), {n.lower() for n in os.listdir(str(folder))} if folder.is_dir() else set())
            name = f["name"]
            stem, dot, ext = name.rpartition(".")
            if not dot:
                stem, ext = name, ""
            n = 2
            while name.lower() in taken:
                name = "%s (%d)%s%s" % (stem, n, dot, ext)
                n += 1
            taken.add(name.lower())
            item["target"] = str(folder / name)
        return out

    def relocate(self, include_placed: bool = False) -> Dict[str, Any]:
        """Umzug ausführen. Sichert zuerst die Datenbank und schreibt jeden Schritt in ein Protokoll, mit dem `undo` ihn zurücknimmt."""
        items = self.plan(include_placed)
        todo = [i for i in items if not i["problem"]]
        result = {"moved": 0, "skipped": len(items) - len(todo), "failed": 0, "journal": "", "backup": ""}
        if not todo:
            return result
        folder = self.base / "data" / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        result["backup"] = str(folder / ("bbs-vor-umzug-%s.db" % stamp))
        dest = sqlite3.connect(result["backup"])
        try:
            self.db.conn.backup(dest)
        finally:
            dest.close()
        journal = folder / ("umzug-%s.jsonl" % stamp)
        result["journal"] = str(journal)
        with open(str(journal), "a", encoding="utf-8") as log_file:
            for item in todo:
                row = self.db.get_file(item["id"])
                if row is None:
                    continue
                src, target = self.path(row), Path(item["target"])
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        target = self.free_name(target.parent, target.name)
                    log_file.write(json.dumps({"id": row["id"], "from": str(src), "to": str(target), "old": row["stored"]}) + "\n")
                    log_file.flush()
                    os.fsync(log_file.fileno())
                    self._move(src, target)
                    self.db.set_stored(row["id"], self._store_form(target))
                    result["moved"] += 1
                except (OSError, StorageError):
                    log.exception("Umzug von Datei %d gescheitert", row["id"])
                    result["failed"] += 1
        return result

    def undo(self, journal: Path) -> Dict[str, int]:
        """Einen Umzug zurücknehmen. Nur Einträge, deren Datei noch genau dort liegt, werden angefasst."""
        result = {"restored": 0, "skipped": 0}
        lines = Path(journal).read_text(encoding="utf-8").splitlines()
        for line in reversed(lines):
            try:
                e = json.loads(line)
                src, dst = Path(e["to"]), Path(e["from"])
                row = self.db.get_file(int(e["id"]))
                old = str(e["old"])
            except (ValueError, KeyError, TypeError):
                result["skipped"] += 1
                continue
            ok = (row is not None and os.path.abspath(str(self.path(row))) == os.path.abspath(str(src)) and src.is_file()
                  and not src.is_symlink() and not dst.exists()
                  and (self.allowed(src) or src.parent == self.legacy) and (self.allowed(dst) or dst.parent == self.legacy))
            if not ok:
                result["skipped"] += 1
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            self._move(src, dst)
            self.db.set_stored(row["id"], old)
            result["restored"] += 1
        return result
