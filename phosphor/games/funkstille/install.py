#!/usr/bin/env python3
"""Funkstille in eine Phosphor-Instanz eintragen oder wieder austragen.

    python3 install.py /pfad/zur/instanz [--key F] [--level 10]
    python3 install.py /pfad/zur/instanz --uninstall
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = sorted(p.name for p in HERE.glob("*.py") if p.name != "install.py")
NAME = "Funkstille / Radio Silence"


def _is_ours(door):
    cmd = door.get("command") if isinstance(door, dict) else None
    return isinstance(cmd, list) and any(Path(str(c)).name == "funkstille.py" for c in cmd)


def _load(path):
    if not path.exists():
        return []
    try:
        doors = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise ValueError("%s ist kein gültiges JSON, nichts geändert: %s" % (path, exc))
    if not isinstance(doors, list):
        raise ValueError("%s enthält keine Liste, nichts geändert." % path)
    return doors


def _save(path, doors):
    """Vorhandene Datei sichern, dann in einem Schritt ersetzen. Gibt den Pfad der Sicherung zurück."""
    backup = None
    if path.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup, n = path.with_name("%s.vor-funkstille-%s" % (path.name, stamp)), 1
        while backup.exists():
            n += 1
            backup = path.with_name("%s.vor-funkstille-%s-%d" % (path.name, stamp, n))
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".neu")
    tmp.write_text(json.dumps(doors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if backup:
        shutil.copymode(path, tmp)
    os.replace(tmp, path)
    return backup


def _config(instance):
    instance = Path(instance).expanduser().resolve()
    if not (instance / "config" / "bbs.json").is_file():
        raise ValueError("%s ist keine Phosphor-Instanz (config/bbs.json fehlt)." % instance)
    return instance, instance / "config" / "doors.json"


def install(instance, key=None, level=None):
    instance, cfg = _config(instance)
    doors = _load(cfg)
    ours = next((d for d in doors if _is_ours(d)), None)
    # Bei einer Aktualisierung bleiben eigene Anpassungen (Taste, Stufe, Name ...) erhalten
    entry = dict(ours) if ours else {"key": "F", "name": NAME, "level": 10, "max_minutes": 30,
                                     "encoding": "utf8", "pty": False, "echo": False}
    if key:
        entry["key"] = key.upper()
    if level is not None:
        entry["level"] = level
    wanted = str(entry["key"]).upper()
    if len(wanted) != 1 or not wanted.isalnum() or wanted == "Q":
        raise ValueError("Die Taste ist genau ein Buchstabe oder eine Ziffer (nicht Q).")
    if any(d is not ours and isinstance(d, dict) and str(d.get("key", "")).upper() == wanted for d in doors):
        raise ValueError("Die Taste %s ist schon vergeben. Wähle mit --key eine andere." % wanted)
    target = instance / "doors" / "funkstille"
    (target / "data").mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(HERE / name, target / name)
    entry["command"] = ["{python}", str(target / "funkstille.py")]
    if ours:
        doors[doors.index(ours)] = entry
    else:
        doors.append(entry)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    return entry, _save(cfg, doors)


def uninstall(instance):
    """Eintrag entfernen; Spielstand und Dateien bleiben liegen."""
    instance, cfg = _config(instance)
    doors = _load(cfg)
    rest = [d for d in doors if not _is_ours(d)]
    if len(rest) == len(doors):
        raise ValueError("Funkstille ist in dieser Instanz nicht eingetragen.")
    return _save(cfg, rest)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Funkstille installieren / install Funkstille")
    parser.add_argument("instance", help="Ordner der BBS-Instanz / BBS instance folder")
    parser.add_argument("--key", help="Taste im Spielemenü / menu key (F)")
    parser.add_argument("--level", type=int, help="Mindeststufe / minimum level (10)")
    parser.add_argument("--uninstall", action="store_true", help="Eintrag entfernen / remove entry")
    args = parser.parse_args(argv)
    try:
        if args.uninstall:
            backup = uninstall(args.instance)
            print("Funkstille ausgetragen. Spielstand bleibt in doors/funkstille/data.")
        else:
            entry, backup = install(args.instance, args.key, args.level)
            print("Funkstille installiert: Spielemenü, Taste %s." % entry["key"])
    except (ValueError, OSError) as exc:
        print("Fehler: %s" % exc, file=sys.stderr)
        return 1
    if backup:
        print("Sicherung: %s" % backup)
    return 0


if __name__ == "__main__":
    sys.exit(main())
