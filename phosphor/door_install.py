"""Ein DOS-Spiel aus einem ZIP oder Ordner als Door einrichten.

Die Dateien landen in `<instanz>/doors/<name>/`, der Startbefehl wird aus den vorhandenen Programmen geraten und
als Eintrag in `config/doors.json` angelegt. Es wird nichts aus dem Internet geladen. Braucht das Spiel noch eine
eigene Einrichtung (SETUP/INSTALL), lässt sich DOSBox-X mit sichtbarem Fenster auf dem Spielordner öffnen.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from .doors import find_dosbox, game_dir

MAX_FILES = 5000
MAX_BYTES = 500 * 1024 * 1024
PROGRAMS = (".bat", ".exe", ".com")
SETUP_WORDS = ("setup", "install", "config", "cfg", "init", "reset", "maint", "edit")


def programs(folder: Path) -> List[str]:
    return sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PROGRAMS)


def guess(names: List[str], slug: str, folder: str = ""):
    """(Startprogramm, Einrichtungsprogramm) raten; "" wenn nichts passt."""
    setup = next((n for w in ("setup", "install", "config", "cfg") for n in names if Path(n).stem.lower().startswith(w)), "")
    play = [n for n in names if not any(w in Path(n).stem.lower() for w in SETUP_WORDS)]
    order = ["start", "run", "door", slug] + ([folder.lower()] if folder else [])
    for suffix in PROGRAMS:                                  # Batchdateien zuerst
        for want in order:
            for n in play:
                if n.lower() == want + suffix:
                    return n, setup
    best = sorted(play, key=lambda n: (PROGRAMS.index(Path(n).suffix.lower()), len(n)))
    return (best[0] if best else ""), setup


def _unpack(source: Path, target: Path) -> None:
    with zipfile.ZipFile(source) as z:
        items = [i for i in z.infolist() if not i.is_dir()]
        if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_BYTES:
            raise ValueError("Das Archiv ist zu groß.")
        for info in items:
            parts = info.filename.replace("\\", "/").split("/")
            if any(p in ("", ".", "..") or ":" in p for p in parts):
                raise ValueError("Unsicherer Dateiname im Archiv: %s" % info.filename[:60])
            out = target.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            try:
                with z.open(info) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            except NotImplementedError:
                raise ValueError("Dieses ZIP nutzt ein altes Packverfahren. Bitte selbst entpacken und den Ordner angeben.")


def _copy(source: Path, target: Path) -> None:
    files = [p for p in source.rglob("*") if p.is_file() and not p.is_symlink()]
    if len(files) > MAX_FILES or sum(p.stat().st_size for p in files) > MAX_BYTES:
        raise ValueError("Der Ordner ist zu groß.")
    for p in files:
        out = target / p.relative_to(source)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, out)


def install(base: Path, source: str, name: str, key: str) -> Dict[str, Any]:
    name, key = name.strip()[:40], key.strip().upper()
    src = Path(os.path.expanduser(source.strip()))
    if not name:
        raise ValueError("Bitte einen Namen angeben.")
    if len(key) != 1 or not key.isalnum():
        raise ValueError("Die Taste ist genau ein Buchstabe oder eine Ziffer.")
    if not source.strip() or not (src.is_dir() or (src.is_file() and zipfile.is_zipfile(src))):
        raise ValueError("ZIP-Datei oder Ordner nicht gefunden.")
    cfg = Path(base) / "config" / "doors.json"
    try:
        doors = json.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else []
    except ValueError:
        raise ValueError("doors.json ist nicht lesbar.")
    if any(str(d.get("key", "")).upper() == key for d in doors):
        raise ValueError("Die Taste %s ist schon vergeben." % key)
    slug = re.sub(r"[^a-z0-9]+", "", name.lower())[:8] or "door" + key.lower()
    root = Path(base).resolve() / "doors"
    target = root / slug
    if target.exists():
        raise ValueError("Den Ordner %s gibt es schon." % target)
    if src.is_dir() and (root == src.resolve() or src.resolve() in root.parents):
        raise ValueError("Dieser Ordner enthält die BBS selbst.")
    target.mkdir(parents=True)
    try:
        (_unpack if src.is_file() else _copy)(src, target)
        game = target
        while not programs(game):                            # ZIP mit einem einzigen Unterordner
            inner = list(game.iterdir())
            if len(inner) != 1 or not inner[0].is_dir():
                break
            game = inner[0]
        names = programs(game)
        start, setup = guess(names, slug, src.stem)
        if not start:
            raise ValueError("Darin ist kein Programm (.BAT, .EXE oder .COM).")
    except (ValueError, OSError, zipfile.BadZipFile):
        shutil.rmtree(target, ignore_errors=True)
        raise
    line = ("call " + start) if start.lower().endswith(".bat") else start
    fossil = next((n for n in names if n.lower() in ("bnu.com", "x00.exe")), "")
    if fossil and fossil != start:
        line = (fossil if fossil.lower() == "bnu.com" else fossil + " eliminate") + "\n" + line
    doors.append({"key": key, "name": name, "type": "dos", "dos_dir": game.relative_to(Path(base).resolve()).as_posix(), "dos_command": line,
                  "encoding": "cp437", "level": 10, "single": True})
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(doors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"dir": str(game), "start": start, "setup": setup, "fossil": fossil, "programs": names}


def desktop_env(env: Dict[str, str], platform: str = sys.platform, runtime: str = "", home: str = "") -> Dict[str, str]:
    """Umgebung für ein sichtbares Fenster. Unter Linux läuft die Steuerung oft ohne Anzeige (Dienst, SSH);
    dann wird die laufende Desktop-Sitzung desselben Benutzers verwendet. Gibt es keine, wird das gemeldet."""
    env = dict(env)
    if platform in ("darwin", "win32") or env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"):
        return env
    run = Path(runtime or "/run/user/%d" % os.getuid())
    sockets = sorted(p.name for p in run.glob("wayland-*") if not p.name.endswith(".lock")) if run.is_dir() else []
    if not sockets:
        raise ValueError("Auf dem Rechner der BBS läuft kein Desktop, ein Fenster kann nicht aufgehen.")
    env.update(XDG_RUNTIME_DIR=str(run), WAYLAND_DISPLAY=sockets[0], DISPLAY=":0")
    xauth = Path(home or os.path.expanduser("~")) / ".Xauthority"
    if xauth.is_file():
        env["XAUTHORITY"] = str(xauth)
    return env


def open_window(base: Path, key: str, program: str = "") -> None:
    """DOSBox-X sichtbar auf dem Spielordner öffnen (zum Einrichten). `program` muss dort liegen; "" = nur Eingabezeile."""
    cfg = Path(base) / "config" / "doors.json"
    door = next((d for d in json.loads(cfg.read_text(encoding="utf-8"))
                 if d.get("type") == "dos" and str(d.get("key", "")).upper() == key.upper()), None)
    if door is None:
        raise ValueError("Diese DOS-Door ist nicht gespeichert.")
    game = game_dir(str(door.get("dos_dir", "")), base)
    if not game.is_dir() or any(c in str(game) for c in '"\r\n'):
        raise ValueError("Spielordner nicht gefunden.")
    if program and program not in programs(game):
        raise ValueError("Dieses Programm liegt nicht im Spielordner.")
    argv = [find_dosbox(str(door.get("dosbox") or "")), "-fastlaunch", "-c", 'mount c "%s"' % game, "-c", "c:"]
    if program:
        argv += ["-c", program]
    env = desktop_env(dict(os.environ))
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True, env=env)
    except OSError:
        raise ValueError("DOSBox-X wurde nicht gefunden. Bitte den Pfad in der Door eintragen.")
    try:
        code = proc.wait(timeout=1.5)                 # sofort wieder beendet: es ging kein Fenster auf
    except subprocess.TimeoutExpired:
        return
    if code:
        raise ValueError("DOSBox-X hat sich sofort beendet, es ging kein Fenster auf.")
