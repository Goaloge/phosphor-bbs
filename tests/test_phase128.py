"""Steuer-Oberfläche auf Englisch: jeder deutsche Text braucht eine Übersetzung."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import i18n_extract  # noqa: E402


class TranslationTests(unittest.TestCase):
    def test_every_german_text_has_an_english_one(self):
        self.assertEqual(i18n_extract.missing(), [], "Neue Texte in phosphor/gui_static/i18n/en.json ergänzen "
                         "(python3 tools/i18n_extract.py listet sie)")

    def test_placeholders_survive_translation(self):
        table = json.loads((ROOT / "phosphor" / "gui_static" / "i18n" / "en.json").read_text(encoding="utf-8"))
        bad = [k for k, v in table.items() if len(re.findall(r"\{\}", k)) != len(re.findall(r"\{\}", v))]
        self.assertEqual(bad, [])

    def test_every_setting_is_translated(self):
        from phosphor.gui import GROUPS
        table = json.loads((ROOT / "phosphor" / "gui_static" / "i18n" / "en.json").read_text(encoding="utf-8"))
        texts = [" ".join(t.split()) for title, fields in GROUPS for t in [title] + [x for f in fields for x in f[2:4]] if t]
        self.assertEqual([t for t in texts if t not in table], [])

    def test_saved_language_survives(self):
        import tempfile
        from phosphor.gui import saved_ui_lang
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            self.assertEqual(saved_ui_lang(base), "")
            (base / "data").mkdir()
            (base / "data" / "gui.lang").write_text("en", encoding="utf-8")
            self.assertEqual(saved_ui_lang(base), "en")
            (base / "data" / "gui.lang").write_text("<script>", encoding="utf-8")
            self.assertEqual(saved_ui_lang(base), "")


if __name__ == "__main__":
    unittest.main()
