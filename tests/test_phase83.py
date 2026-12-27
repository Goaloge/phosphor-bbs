"""Einstellbare Farbe des Lightbar-Balkens (barcolor)."""
import unittest
from types import SimpleNamespace

from phosphor import barcolor, choice, gui


def fake(user=None, cfg="", theme=""):
    return SimpleNamespace(user=user or {}, server=SimpleNamespace(config=SimpleNamespace(bar_color=cfg)),
                           t=lambda key, **kw: theme or key)


class BarColorTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(barcolor.resolve("red"), "|20|15")
        self.assertEqual(barcolor.resolve("RED"), "|20|15")
        self.assertEqual(barcolor.resolve("|19|00"), "|19|00")
        for bad in ("", "pink", "|17", "|15|17", "|17|99", "17|15"):
            self.assertIsNone(barcolor.resolve(bad), bad)

    def test_order_config_theme_default(self):
        self.assertEqual(barcolor.bar(fake()), "|17|15")
        self.assertEqual(barcolor.bar(fake(theme="green")), "|18|15")
        self.assertEqual(barcolor.bar(fake(cfg="cyan", theme="green")), "|19|00")
        self.assertEqual(barcolor.bar(fake({"bar_color": "red"}, cfg="cyan", theme="green")), "|19|00")   # Anrufer wählt nicht
        self.assertEqual(barcolor.bar(fake(cfg="unsinn", theme="green")), "|18|15")             # Ungültiges wird übersprungen
        self.assertEqual(barcolor.bar(None), "|17|15")

    def test_choice_highlight_uses_color(self):
        block = "|07[A] eins  [B] zwei"
        found = choice.options(block)
        self.assertIn("|20|15", choice.highlight(block, found[0], "|20|15"))
        self.assertIn("|17|15", choice.highlight(block, found[0]))

    def test_gui_validates_setting(self):
        from phosphor.config import Config
        base = Config()
        for ok in ("", "blue", "|20|14"):
            self.assertEqual(gui.validate_config({"bar_color": ok}, base).bar_color, ok)
        with self.assertRaises(gui.ValidationError):
            gui.validate_config({"bar_color": "pink"}, base)


class MenuBarTests(unittest.TestCase):
    def test_check_menus_knows_bar(self):
        from phosphor import menus
        from phosphor.theme import Theme
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            theme = Theme(Path(d), "default")
            good = {**theme.menus(), "x": {"title": "menu.main.title", "items": [{"key": "Q", "text": "menu.main.quit", "action": "back"}], "bar": "red"}}
            bad = {**theme.menus(), "x": {**good["x"], "bar": "pink"}}
            self.assertFalse([p for p in menus.check_menus(good, theme._lang) if "bar" in p])
            self.assertTrue([p for p in menus.check_menus(bad, theme._lang) if "bar" in p])


class HiddenDoorTests(unittest.IsolatedAsyncioTestCase):
    async def test_hidden_doors_are_not_listed(self):
        import json, tempfile
        from pathlib import Path
        from phosphor import doors
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config").mkdir()
            (Path(d) / "config" / "doors.json").write_text(json.dumps([
                {"key": "A", "name": "Alpha", "command": ["true"]},
                {"key": "B", "name": "Beta", "command": ["true"], "hidden": True}]))
            self.assertEqual([x["key"] for x in doors.load_doors(Path(d))], ["A", "B"])       # die Datei behält alle
            s = SimpleNamespace(level=255, server=SimpleNamespace(base_dir=Path(d)))
            self.assertEqual([x["key"] for x in doors.listed_doors(s)], ["A"])


if __name__ == "__main__":
    unittest.main()
