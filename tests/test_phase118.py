"""0.70.0: Theme-Verwaltung und eigene Sprachen."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.theme import Theme

from test_phase5a import Base
from test_phase24 import raw_until
from test_phosphor import Client


class ThemeManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        Config().save(self.base / "config" / "bbs.json")
        self.data = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def cfg(self):
        return Config.load(self.base / "config" / "bbs.json")

    def test_theme_create_edit_copy_activate_delete(self):
        self.data.write("theme_create", {"name": "Neu"})
        self.data.write("theme_set", {"name": "neu", "what": "edit"})
        self.data.write("text_save", {"key": "list.title", "values": {"de": "|13"}})
        self.assertEqual(Theme(self.base, "neu").t("de", "list.title"), "|13")
        self.assertNotEqual(Theme(self.base, "default").t("de", "list.title"), "|13")
        self.data.write("theme_create", {"name": "kopie", "copy_from": "neu"})
        self.assertEqual(Theme(self.base, "kopie").t("de", "list.title"), "|13")
        self.data.write("theme_set", {"name": "kopie", "what": "offer"})
        self.assertIn("kopie", self.cfg().themes)
        self.data.write("theme_set", {"name": "neu", "what": "active"})
        with self.assertRaises(ValueError):
            self.data.write("theme_delete", {"name": "neu"})
        self.data.write("theme_delete", {"name": "kopie"})
        self.assertNotIn("kopie", self.cfg().themes)
        self.assertTrue((self.base / "data" / "trash" / "theme-kopie").is_dir())
        for bad in ("../x", "default", ""):
            with self.assertRaises(ValueError):
                self.data.write("theme_create", {"name": bad})
        with self.assertRaises(ValueError):
            self.data.write("theme_delete", {"name": "../data"})

    def test_own_language(self):
        self.data.write("language_create", {"code": "fr", "title": "Français", "fallback": "de"})
        theme = Theme(self.base, "default")
        self.assertIn("fr", theme.languages)
        self.assertEqual(theme.lang_name("fr"), "Français")
        self.assertEqual(theme.t("fr", "msg.areas.title"), theme.t("de", "msg.areas.title"))
        self.assertIsNotNone(theme.screen("welcome", "fr"))
        self.data.write("text_save", {"key": "msg.areas.title", "values": {"fr": "|11=== Forums ==="}})
        self.assertIn("Forums", Theme(self.base, "default").t("fr", "msg.areas.title"))
        self.assertIn("Forums", (self.base / "lang" / "fr.json").read_text(encoding="utf-8"))
        row = [x for x in self.data.read("themes", {})["languages"] if x["code"] == "fr"][0]
        self.assertEqual((row["done"], row["offered"]), (1, False))
        self.data.write("language_set", {"code": "fr", "what": "offer"})
        self.assertIn("fr", self.cfg().languages)
        self.data.write("language_delete", {"code": "fr"})
        self.assertNotIn("fr", self.cfg().languages)
        with self.assertRaises(ValueError):
            self.data.write("language_delete", {"code": "de"})


class CallerTests(Base):
    async def test_caller_can_pick_own_language(self):
        base = Path(self.server.base_dir)
        (base / "lang").mkdir(exist_ok=True)
        (base / "lang" / "fr.json").write_text(json.dumps({"_name": "Français", "_fallback": "de", "term.title": "|15TERMINAL-FR"}), encoding="utf-8")
        self.server.theme = self.server.theme.reload()
        self.server.config.languages = ["en", "de", "fr"]
        self.server.config.detect_terminal = False
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("[F] Fran")
        c.send("F")
        await c.expect("TERMINAL-FR")
        w.close()


class SshRestartTests(unittest.TestCase):
    def test_ssh_port_is_reusable_after_restart(self):
        source = (Path(__file__).parent.parent / "phosphor" / "sshd.py").read_text(encoding="utf-8")
        self.assertIn('options["reuse_address"] = True', source)


if __name__ == "__main__":
    unittest.main()
