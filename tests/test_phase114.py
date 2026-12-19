"""0.67.0: Grid-Navigation in Menüs, `msg_board` und `msg_post`."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.menus import _nav_target, check_menus, parse_nav
from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client


class NavTests(unittest.TestCase):
    def test_parse_and_jump(self):
        self.assertEqual(parse_nav("Up=A, down=b"), {"up": "A", "down": "b"})
        for bad in ("x=A", "up", "up=AB"):
            with self.assertRaises(ValueError):
                parse_nav(bad)
        items = [{"key": "A", "nav": {"right": "c"}}, {"key": "B"}, {"key": "C"}]
        self.assertEqual(_nav_target(items, 0, "RIGHT"), 2)
        self.assertIsNone(_nav_target(items, 1, "RIGHT"))

    def test_unknown_target_is_reported(self):
        lang = {"de": {"t": "T"}}
        menus = {"main": {"title": "t", "items": [{"key": "a", "text": "t", "action": "back", "nav": {"up": "z"}}]}}
        self.assertEqual(len(check_menus(menus, lang)), 1)


class BoardTests(Base):
    async def test_grid_key_and_post_with_fixed_subject(self):
        area = self.db.create_area("gr", "Gruesse")
        folder = self.server.base_dir / "themes" / self.server.config.theme
        folder.mkdir(parents=True, exist_ok=True)
        items = [{"key": k, "text": "menu.main.logout", "action": a} for k, a in
                 (("A", "text:EINS"), ("B", "text:ZWEI"), ("C", "msg_post:gr,Hallo zusammen"), ("Q", "logout"))]
        items[0]["nav"] = {"right": "C"}
        (folder / "menus.json").write_text(json.dumps({"main": {"title": "menu.main.title", "items": items}}))
        self.server.theme = self.server.theme.reload()
        self.db.update_user(self.alice, menu_mode="")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for expect, reply in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER),
                              ("press any key", " ")):
            await c.expect(expect)
            c.send(reply)
        await c.expect("Main Menu")
        c.send("\x1b[C")                                   # rechts: laut Verdrahtung von A nach C
        c.send(ENTER)
        await raw_until(c, "Hallo zusammen")               # fester Betreff, Editor startet
        w.close()
        self.assertTrue(area)


if __name__ == "__main__":
    unittest.main()
