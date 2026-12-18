"""Einrichtung: Eingaben dürfen nie überschrieben werden (GUI-Autoaktualisierung), `init` meldet nicht übernommene Optionen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HTML = (ROOT / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")


class GuiRefreshTests(unittest.TestCase):
    """Die Seite selbst läuft im Browser; hier wird geprüft, dass die Schutzstellen im Code stehen (im Browser getestet am 2026-12-15)."""

    def test_the_timer_never_rebuilds_a_page_that_is_being_typed_in(self):
        timer = HTML[HTML.index("setInterval(async"):]
        timer = timer[:timer.index("}, 5000);")]
        self.assertIn("typing()", timer)                      # fokussiertes Eingabefeld
        self.assertIn("dirty", timer)                         # ungespeicherte Änderungen
        self.assertIn('document.querySelector(".ov")', timer)  # offener Dialog
        self.assertIn('tab === "start"', timer)             # neu gezeichnet wird nur die Übersicht, und nur wenn sich der Lauf-Zustand der BBS geändert hat
        self.assertIn("S.status.running", timer)

    def test_before_setup_the_timer_only_looks_for_a_finished_setup(self):
        timer = HTML[HTML.index("setInterval(async"):]
        timer = timer[:timer.index("}, 5000);")]
        gate = timer[timer.index("if (!S.initialised)"):]
        self.assertIn("api(\"/api/state\")", gate.split("return;")[0])
        self.assertIn(".initialised) refresh()", gate.split("return;")[0])       # neu aufbauen nur, wenn es fertig ist

    def test_setup_form_marks_itself_dirty_and_resets_after_success(self):
        setup = HTML[HTML.index("function viewSetup()"):HTML.index("function field(")]
        self.assertIn('addEventListener("input", () => { dirty = true; })', setup)
        self.assertIn("dirty = false", setup)

    def test_the_old_unconditional_timer_is_gone(self):
        self.assertNotIn('setInterval(() => { if (!dirty && tab === "start") refresh(); }, 5000)', HTML)


class InitCommandTests(unittest.TestCase):
    def run_init(self, base, *extra):
        env = dict(os.environ, PHOSPHOR_SYSOP_PASSWORD="geheim1234")
        p = subprocess.run([sys.executable, "-m", "phosphor", "init", "--dir", str(base)] + list(extra),
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def cfg(self, base):
        return json.loads((Path(base) / "config" / "bbs.json").read_text(encoding="utf-8"))

    def test_first_init_uses_the_given_names_or_the_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, err = self.run_init(Path(d) / "a", "--name", "Meine Box", "--sysop", "Chef")
            self.assertEqual((code, err), (0, ""))
            c = self.cfg(Path(d) / "a")
            self.assertEqual((c["bbs_name"], c["sysop_name"]), ("Meine Box", "Chef"))
            code, _, _ = self.run_init(Path(d) / "b")
            c = self.cfg(Path(d) / "b")
            self.assertEqual((code, c["bbs_name"], c["sysop_name"]), (0, "Phosphor BBS", "Sysop"))

    def test_a_second_init_keeps_the_config_and_says_what_it_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "x"
            self.run_init(base, "--name", "Meine Box", "--sysop", "Chef")
            code, out, err = self.run_init(base, "--name", "Andere Box", "--sysop", "Boss")
            self.assertEqual(code, 0)
            c = self.cfg(base)
            self.assertEqual((c["bbs_name"], c["sysop_name"]), ("Meine Box", "Chef"))              # unverändert
            self.assertIn("--name 'Andere Box' wurde NICHT übernommen", err)
            self.assertIn("--sysop 'Boss' wurde NICHT übernommen", err)
            self.assertIn("aktuell 'Meine Box'", err)

    def test_repeating_with_the_same_values_or_none_is_quiet(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "x"
            self.run_init(base, "--name", "Meine Box", "--sysop", "Chef")
            for extra in ((), ("--name", "Meine Box", "--sysop", "Chef")):
                code, out, err = self.run_init(base, *extra)
                self.assertEqual((code, err), (0, ""), extra)
                self.assertIn("existiert bereits", out)


if __name__ == "__main__":
    unittest.main()
