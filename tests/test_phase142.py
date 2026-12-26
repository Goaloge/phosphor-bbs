"""Einstellungen in Reitern: jedes Feld genau einmal, höchstens zwölf je Reiter, Namen übersetzt."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import unittest
from pathlib import Path

from phosphor.gui import GROUPS, SUBTABS

EN = Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "i18n" / "en.json"


class SettingsTabsTests(unittest.TestCase):
    def test_every_field_once_and_small_tabs(self):
        for title, fields in GROUPS:
            keys = [f[0] for f in fields]
            tabs = [k.split() for _, k in SUBTABS.get(title, [])] or [keys]
            flat = [k for t in tabs for k in t]
            self.assertEqual(sorted(flat), sorted(keys), title)
            self.assertLessEqual(max(map(len, tabs)), 12, title)

    def test_tab_names_are_translated(self):
        text = EN.read_text(encoding="utf-8")
        data = json.loads(text)
        known = json.dumps(data, ensure_ascii=False)
        same = {"BBS", "Web", "FTP", "BinkP", "Ratios", "Limits"}
        for tabs in SUBTABS.values():
            for name, _ in tabs:
                if name not in same:
                    self.assertIn('"%s": ' % name, known, name)


if __name__ == "__main__":
    unittest.main()
