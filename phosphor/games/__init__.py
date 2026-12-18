"""Mitgelieferte Door-Spiele: Funkstille und Spurlos.

Jedes Spiel liegt in einem eigenen Ordner und läuft als eigenes Programm. `install_all` kopiert sie in eine Instanz
(`doors/<name>/`, dort liegt auch der Spielstand) und trägt sie in `config/doors.json` ein. Vorhandene Einträge und
Tasten bleiben unangetastet.
"""
import importlib.util
from pathlib import Path
from typing import List

HERE = Path(__file__).resolve().parent
GAMES = ("funkstille", "spurlos")


def _installer(name: str):
    spec = importlib.util.spec_from_file_location("phosphor_game_install_" + name, HERE / name / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install_all(instance) -> List[str]:
    """Alle Spiele eintragen; gibt je eine Meldung zurück. Eine belegte Taste überspringt das Spiel mit Hinweis."""
    notes = []
    for name in GAMES:
        try:
            entry, _backup = _installer(name).install(instance)
            notes.append("Spiel %s: Taste %s." % (entry["name"], entry["key"]))
        except (ValueError, OSError) as exc:
            notes.append("Spiel %s übersprungen: %s" % (name, exc))
    return notes
