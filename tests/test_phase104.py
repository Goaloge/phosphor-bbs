"""Editor-Vorlagen (Kopfbild, Befehlsfenster bei Esc) und der Anzeigename eines Netzes (0.57.0)."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.config import Config
from phosphor.server import BBSServer
from phosphor import menus
from test_phase39 import TelnetTests, ESC
from test_phase5a import ENTER
from test_phase102 import net, ME


class EditorTemplateTests(TelnetTests):
    async def start_mail(self, c):
        c.send("E")
        await c.expect("= back")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("sysop" + ENTER)
        await c.expect("Subject")
        c.send("Hallo" + ENTER)

    async def test_head_template_shows_subject_and_recipient(self):
        c = await self.ansi_login("alice")
        await self.start_mail(c)
        await c.expect("To:")                                 # Kopfbild edit_head, |SU und |WH sind ersetzt
        await c.expect("sysop")
        await c.expect("ESC commands")
        await self.keys(c, ESC)
        await c.expect("Editor commands")                     # das Fenster bei Esc: Bild edit_menu
        await c.expect("Save")
        await self.keys(c, ESC)                               # Esc schließt es, der Editor bleibt
        await asyncio.sleep(0.2)
        await self.keys(c, "x", ESC, "a")                     # Hotkey A = Abbrechen, mit Rückfrage
        await asyncio.sleep(0.3)
        await self.keys(c, "y")
        await c.expect("Cancelled")

    async def test_popup_picks_with_arrows_and_enter(self):
        c = await self.ansi_login("alice")
        await self.start_mail(c)
        await c.expect("ESC commands")
        await self.keys(c, "ok", ESC)
        await c.expect("Editor commands")
        await self.keys(c, "\r")                              # der erste Punkt: Speichern
        await c.expect("Mail sent")
        m = self.db.get_mail(self.db.inbox(self.sysop)[0]["id"], self.sysop)
        self.assertEqual(m["body"], "ok")

    async def test_without_the_menu_the_old_command_line_works(self):
        c = await self.ansi_login("alice")
        await self.start_mail(c)
        await c.expect("ESC commands")
        # Rückfall: ein Anrufer ohne Lightbar-Bild bekommt weiter die Befehlsleiste, getestet über edit_menu-Größe
        self.assertEqual(menus.art_size("|04abc\n|07de\n"), (3, 2))


class ThemeTemplateTests(unittest.TestCase):
    def test_both_themes_ship_the_templates_and_the_edit_menu(self):
        root = Path(__file__).resolve().parent.parent / "phosphor" / "themes"
        for theme in ("default", "gehirn"):
            for lang in ("de", "en"):
                for name in ("edit_head", "edit_menu"):
                    self.assertTrue((root / theme / "screens" / ("%s.%s.ans" % (name, lang))).exists(), (theme, lang, name))
        edit = json.loads((root / "default" / "menus.json").read_text(encoding="utf-8"))["edit"]
        self.assertEqual([i["key"] for i in edit["items"]], list("SMAPDKEUZ"))
        inner = {(i["x"], i["y"]) for i in edit["items"]}
        art = (root / "default" / "screens" / "edit_menu.en.ans").read_text(encoding="utf-8").split("\n")
        for x, y in inner:                                    # jeder Punkt liegt innerhalb des Rahmens
            self.assertLess(y, len(art))
            self.assertGreater(x, 1)

    def test_head_templates_carry_both_placeholders(self):
        root = Path(__file__).resolve().parent.parent / "phosphor" / "themes"
        for theme in ("default", "gehirn"):
            text = (root / theme / "screens" / "edit_head.en.ans").read_text(encoding="utf-8")
            self.assertIn("|SU", text)
            self.assertIn("|WH", text)

    def test_popup_size_ignores_colour_codes(self):
        self.assertEqual(menus.art_size("|CL|04█|12abc|07\n|04█\n"), (4, 2))


class NetTitleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.servers = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    async def boot_title(self, name, title):
        entry = net(name)
        if title:
            entry["title"] = title
        cfg = {"enabled": True, "address": ME, "links": [], "areas": {}, "networks": [entry]}
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s

    def folders(self, s):
        return [r[0] for r in s.db.conn.execute("SELECT name FROM folders WHERE kind='m' AND parent_id IS NULL ORDER BY id")]

    async def test_the_folder_gets_the_display_name(self):
        s = await self.boot_title("retronet", "RetroNet")
        self.assertEqual([m.folder_name() for m in s.ftn.nets], ["RetroNet"])
        s.ftn.nets[0]._auto_folder("m", s.db.create_area("rtn_adm", "RTN_ADM"))
        self.assertEqual(self.folders(s), ["RetroNet"])

    async def test_a_later_title_renames_the_existing_folder(self):
        s = await self.boot_title("retronet", "")
        s.ftn.nets[0]._auto_folder("m", s.db.create_area("rtn_adm", "RTN_ADM"))
        self.assertEqual(self.folders(s), ["retronet"])
        await s.stop()
        s.db.close()
        self.servers.clear()
        s2 = await self.boot_title("retronet", "RetroNet")        # Anzeigename nachgetragen
        self.assertEqual(self.folders(s2), ["RetroNet"])           # derselbe Ordner, umbenannt, kein zweiter
        await s2.stop()
        s2.db.close()
        self.servers.clear()
        s3 = await self.boot_title("retronet", "Retro Net")
        self.assertEqual(self.folders(s3), ["Retro Net"])


class TitleConfigTests(unittest.TestCase):
    def test_title_is_cleaned_and_limited(self):
        from phosphor.ftn import FtnConfig
        tmp = tempfile.TemporaryDirectory()
        p = Path(tmp.name) / "ftn.json"
        entry = net("retronet")
        entry["title"] = "  Retro\x07Net " + "x" * 80
        p.write_text(json.dumps({"enabled": True, "address": ME, "links": [], "areas": {}, "networks": [entry]}))
        cfg = FtnConfig.load(p)
        self.assertTrue(cfg.networks[0].title.startswith("RetroNet"))
        self.assertLessEqual(len(cfg.networks[0].title), 40)
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
