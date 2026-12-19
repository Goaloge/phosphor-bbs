"""0.65.0: Fragen und Bedingungen in Menü-Befehlen, Menüs `login` und `logoff`."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import acs
from phosphor.gui_menus import _check_one
from phosphor.menus import ACTIONS, check_menus, split_cond
from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client


class ParseTests(unittest.TestCase):
    def test_condition_is_split_off(self):
        self.assertEqual(split_cond("[y] bbslist"), ("y", "bbslist", ""))
        self.assertEqual(split_cond("[s20 !y]show:a,nopause"), ("s20 !y", "show", "a,nopause"))
        self.assertEqual(split_cond("callers:5"), ("", "callers", "5"))

    def test_answer_term(self):
        self.assertTrue(acs.matches("y", acs.Ctx(yes=True)))
        self.assertFalse(acs.matches("y", acs.Ctx(level=255)))
        self.assertTrue(acs.matches("!y", acs.Ctx()))
        self.assertIsNotNone(acs.validate("y5"))

    def test_checks(self):
        known = set(ACTIONS)
        _check_one("[y]callers:5", known, "x")
        _check_one("-Y:Frage", known, "x")
        with self.assertRaises(ValueError):
            _check_one("[zz]callers", known, "x")
        menus = {"main": {"title": "t", "items": [{"key": "a", "text": "t", "action": "[((]callers"}]}}
        self.assertTrue(any("Bedingung" in p for p in check_menus(menus, {"de": {"t": "T"}})))


class FlowTests(Base):
    async def test_login_and_logoff_menus_run_and_the_answer_decides(self):
        folder = self.server.base_dir / "themes" / self.server.config.theme
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "menus.json").write_text(json.dumps({
            "login": {"title": "menu.main.title", "items": [], "on_enter": "text:ANMELDEABLAUF"},
            "logoff": {"title": "menu.main.title", "items": [],
                       "on_enter": "ask:Mailboxen?;[y]text:GEZEIGT;[!y]text:UEBERSPRUNGEN;askno:Nochmal?;[y]text:DOCH;break;text:NIE;logout"}}))
        self.server.theme = self.server.theme.reload()
        for answer, seen, hidden in (("y", "GEZEIGT", "UEBERSPRUNGEN"), ("n", "UEBERSPRUNGEN", "GEZEIGT")):
            r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
            c = Client(r, w)
            for expect, reply in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER),
                                  ("press any key", " ")):
                await c.expect(expect)
                c.send(reply)
            await raw_until(c, "ANMELDEABLAUF")
            await c.expect("Main Menu")
            c.send("Q")
            await raw_until(c, "Mailboxen?")
            c.send(answer)
            shown = await raw_until(c, "Nochmal?")
            self.assertIn(seen, shown)
            self.assertNotIn(hidden, shown)
            c.send(ENTER)                                  # Vorgabe Nein
            rest = (await asyncio.wait_for(r.read(-1), 10)).decode("utf-8", "replace")     # bis die BBS auflegt
            self.assertNotIn("DOCH", rest)
            self.assertNotIn("NIE", rest)
            w.close()


if __name__ == "__main__":
    unittest.main()
