"""GUI startet die BBS: auch bei relativem Instanz-Ordner (`--dir instance`), wie ihn die Starter-Skripte übergeben."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import gui
from phosphor.config import Config

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach


class RelativeInstanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)                               # wie beim Doppelklick auf den Starter: Arbeitsordner = Projektordner
        code, out = gui.run_cli(Path("instance"), ["init", "--dir", "instance", "--name", "Testbox", "--sysop", "Chef"],
                                {"PHOSPHOR_SYSOP_PASSWORD": "geheim1234"})
        self.assertEqual(code, 0, out)
        cfg = Config.load(Path("instance/config/bbs.json"))
        cfg.port = 0                                          # freien Port wählen lassen
        cfg.save(Path("instance/config/bbs.json"))

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def test_paths_become_absolute(self):
        self.assertTrue(gui.BBSProcess(Path("instance")).base.is_absolute())
        state = gui.GuiState(Path("instance"), "t", 0)
        self.assertTrue(state.base.is_absolute())
        self.assertTrue(state.bbs.base.is_absolute())
        self.assertEqual(state.cfg_path, Path(self.tmp.name).resolve() / "instance" / "config" / "bbs.json")
        self.assertTrue(state.initialised())

    def test_the_bbs_really_starts_from_a_relative_directory(self):
        state = gui.GuiState(Path("instance"), "t", 0)
        try:
            status = state.bbs.start(state.load_config())
            self.assertTrue(status["running"])
            time.sleep(1.0)
            self.assertTrue(state.bbs.status()["running"])    # läuft weiter, ist nicht nach dem Start ausgestiegen
            out = (state.base / "data" / "logs" / "run.out").read_text(encoding="utf-8", errors="replace")
            self.assertNotIn("Keine Konfiguration", out)
            self.assertIn("läuft auf", out)
        finally:
            state.bbs.stop()
        self.assertFalse(state.bbs.status()["running"])

    def test_cli_entry_resolves_before_serving(self):
        import inspect
        from phosphor import __main__ as cli
        self.assertIn(".resolve()", inspect.getsource(cli.cmd_gui))


if __name__ == "__main__":
    unittest.main()
