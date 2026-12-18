"""Mitgelieferte Spiele Funkstille und Spurlos: Tests der Spiele, Eintrag bei `init`, Start aus der Instanz."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "phosphor" / "games"


def run(args, **kw):
    env = dict(os.environ, PHOSPHOR_SYSOP_PASSWORD="geheim-genug-123", PYTHONPATH=str(ROOT))
    return subprocess.run([sys.executable] + args, capture_output=True, text=True, env=env, timeout=600, **kw)


class GameTests(unittest.TestCase):
    def test_game_suites(self):
        # Die Spiele haben gleichnamige Module (art, engine ...), deshalb je Spiel ein eigener Prozess.
        for name in ("funkstille", "spurlos"):
            done = run(["-m", "unittest", "discover", "-s", str(GAMES / name / "tests")])
            self.assertEqual(done.returncode, 0, name + "\n" + done.stderr[-2000:])

    def test_init_installs_both_games(self):
        with tempfile.TemporaryDirectory() as d:
            done = run(["-m", "phosphor", "init", "--dir", d])
            self.assertEqual(done.returncode, 0, done.stderr)
            doors = json.loads((Path(d) / "config" / "doors.json").read_text(encoding="utf-8"))
            keys = {x["key"]: x["name"] for x in doors}
            self.assertEqual(set(keys), {"G", "F", "S"}, keys)
            for name in ("funkstille", "spurlos"):
                self.assertTrue((Path(d) / "doors" / name / (name + ".py")).is_file())
            again = run(["-m", "phosphor", "init", "--dir", d])             # zweiter Lauf ändert nichts
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(len(json.loads((Path(d) / "config" / "doors.json").read_text(encoding="utf-8"))), 3)

    def test_taken_key_is_skipped_not_overwritten(self):
        from phosphor import games
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config").mkdir()
            (Path(d) / "config" / "bbs.json").write_text("{}", encoding="utf-8")
            (Path(d) / "config" / "doors.json").write_text(json.dumps([{"key": "S", "name": "Mein Spiel", "command": ["x"]}]), encoding="utf-8")
            notes = games.install_all(d)
            doors = json.loads((Path(d) / "config" / "doors.json").read_text(encoding="utf-8"))
            self.assertEqual([x["name"] for x in doors if x["key"] == "S"], ["Mein Spiel"])
            self.assertTrue(any("übersprungen" in n for n in notes), notes)


if __name__ == "__main__":
    unittest.main()
