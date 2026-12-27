"""0.98.0: Die Oberfläche warnt, wenn ein Door im Menü „doors“ fehlt (belegte Taste, fester Punkt fehlt, Bild voll)."""
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.config import Config
from phosphor.gui_menus import MenuStore


class DoorWarningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        Config().save(self.base / "config" / "bbs.json")
        self.store = MenuStore(self.base)

    def doors(self, *keys, **extra):
        data = [{"key": k, "name": "Spiel " + k, "command": ["x"], **extra} for k in keys]
        (self.base / "config" / "doors.json").write_text(json.dumps(data))

    def fixed(self, *items):
        folder = self.base / "themes" / "default"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "menus.json").write_text(json.dumps({"doors": {"title": "menu.doors.title", "items": [
            {"key": k, "text": "Punkt " + k, "actions": a} for k, a in items]}}))

    def test_builtin_menu_is_quiet(self):
        self.doors("A", "B")
        self.assertEqual(self.store.door_warnings(), [])

    def test_builtin_menu_taken_key_and_full_picture(self):
        self.doors("Q")
        self.assertIn("Taste Q", self.store.door_warnings()[0])
        self.doors(*"ABCDEFGHIJK")
        self.assertIn("10 Plätze für 11 Spiele", self.store.door_warnings()[0])

    def test_fixed_items(self):
        self.fixed(("A", "door:A"), ("B", "haustier.show"), ("Q", "back"))
        self.doors("A", "B", "O")
        text = self.store.door_warnings()
        self.assertEqual(len(text), 2)
        self.assertTrue("Spiel B" in text[0] and "Punkt B" in text[0])
        self.assertTrue("Spiel O" in text[1] and "door:O" in text[1])

    def test_item_without_door_and_hidden_door(self):
        self.fixed(("A", "door:A"), ("Z", "door:Z"))
        self.doors("A")
        self.assertIn("door:Z", self.store.door_warnings()[0])
        self.fixed(("Q", "back"))
        self.doors("A", hidden=True)
        self.assertEqual(self.store.door_warnings(), [])


if __name__ == "__main__":
    unittest.main()
