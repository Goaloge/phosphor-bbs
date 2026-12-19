"""Ordner und Dateien auf diesem Rechner auflisten, für den Auswahldialog der Steuer-Oberfläche (nur Namen, kein Inhalt)."""
from __future__ import annotations

import os
import string
import sys
from pathlib import Path
from typing import Any, Dict, List

MAX_ENTRIES = 2000


def _places(base: Path) -> List[Dict[str, str]]:
    found = [("Persönlicher Ordner", Path.home()), ("Instanz", base)]
    if os.name == "nt":
        found += [(d + ":", Path(d + ":\\")) for d in string.ascii_uppercase if os.path.isdir(d + ":\\")]
    else:
        found.append(("Ganzer Rechner", Path("/")))
        if sys.platform == "darwin":
            found += [("Programme", Path("/Applications")), ("Laufwerke", Path("/Volumes"))]
        else:
            found += [(p, Path(p)) for p in ("/media", "/mnt", "/srv") if os.path.isdir(p)]
    return [{"name": n, "path": str(p)} for n, p in found]


def browse(base: Path, path: str = "", mode: str = "dir") -> Dict[str, Any]:
    """`mode`: dir = nur Ordner, file = auch Dateien, zip = auch ZIP-Dateien. Gibt es `path` nicht, gilt der nächste Ordner darüber."""
    base = Path(base).resolve()
    here = Path(os.path.expanduser(str(path).strip())) if str(path).strip() else Path.home()
    if not here.is_absolute():
        here = base / here                                  # relative Angaben gelten wie in der BBS ab dem Instanz-Ordner
    here = Path(os.path.abspath(str(here)))
    try:
        while not here.is_dir() and here != here.parent:
            here = here.parent
    except (OSError, ValueError):
        here = Path.home()
    dirs, files, note = [], [], ""
    try:
        with os.scandir(str(here)) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir():
                        dirs.append(entry.name)
                    elif mode == "file" or (mode == "zip" and entry.name.lower().endswith(".zip")):
                        files.append(entry.name)
                except OSError:
                    continue
    except OSError:
        note = "Dieser Ordner lässt sich nicht lesen (fehlende Berechtigung)."
    dirs.sort(key=str.lower)
    files.sort(key=str.lower)
    if len(dirs) + len(files) > MAX_ENTRIES:
        note = "Sehr viele Einträge: es werden nur die ersten %d gezeigt." % MAX_ENTRIES
        dirs = dirs[:MAX_ENTRIES]
        files = files[:MAX_ENTRIES - len(dirs)]
    entry = lambda n: {"name": n, "path": str(here / n)}
    return {"path": str(here), "parent": "" if here.parent == here else str(here.parent), "dirs": [entry(n) for n in dirs],
            "files": [entry(n) for n in files], "places": _places(base), "note": note}


_BAD = set('<>:"/\\|?*')


def make_dir(base: Path, parent: str, name: str) -> str:
    """Einen Unterordner `name` im Ordner `parent` anlegen und seinen Pfad liefern. Nur eine Ebene, kein Überschreiben."""
    name = str(name).strip()
    if not name or len(name) > 100 or name.startswith(".") or name.endswith(".") or _BAD & set(name) or not name.isprintable():
        raise ValueError("Ungültiger Ordnername (keine Zeichen wie / \\ : * ? \" < > |, kein Punkt am Anfang oder Ende).")
    here = Path(os.path.expanduser(str(parent).strip()))
    if not str(parent).strip() or not here.is_absolute() or not here.is_dir():
        raise ValueError("Den übergeordneten Ordner gibt es nicht.")
    target = here / name
    try:
        target.mkdir()
    except FileExistsError:
        raise ValueError("„%s“ gibt es dort schon." % name)
    except PermissionError:
        raise ValueError("Keine Berechtigung, hier einen Ordner anzulegen.")
    except OSError as exc:
        raise ValueError("Der Ordner lässt sich nicht anlegen: %s" % exc)
    return str(target)
