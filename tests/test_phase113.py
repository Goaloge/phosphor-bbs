"""0.66.0: Zugriffsschutz je Menü mit Ausweichmenü, globale Punkte, Kette nach jedem Punkt."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.menus import check_menus
from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client


def menu(*items, **kw):
    return dict({"title": "menu.main.title", "items": [{"key": k, "text": "menu.main.logout", "action": a} for k, a in items]}, **kw)


class CheckTests(unittest.TestCase):
    def test_main_must_stay_open_and_fallback_must_exist(self):
        lang = {"de": {"menu.main.title": "T", "menu.main.logout": "L"}}
        problems = check_menus({"main": menu(("Q", "logout"), level=10), "x": menu(("Q", "back"), fallback="nix")}, lang)
        self.assertEqual(len(problems), 2)


class FlowTests(Base):
    async def test_fallback_global_items_and_after(self):
        folder = self.server.base_dir / "themes" / self.server.config.theme
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "menus.json").write_text(json.dumps({
            "main": menu(("S", "goto:geheim"), ("Q", "logout"), after="text:DANACH", **{"global": True}),
            "geheim": menu(("Q", "back"), level=200, fallback="ersatz"),
            "ersatz": menu(("Q", "back"), on_enter="text:AUSWEICH"),
            "global": menu(("G", "text:UEBERALL"), ("Q", "text:NIE"))}))
        self.server.theme = self.server.theme.reload()
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for expect, reply in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER),
                              ("press any key", " ")):
            await c.expect(expect)
            c.send(reply)
        await c.expect("Main Menu")
        c.send("G")                                        # Punkt aus dem globalen Menü
        self.assertIn("UEBERALL", await raw_until(c, "DANACH"))
        c.send("S")                                        # zu wenig Stufe: Ausweichmenü
        await raw_until(c, "AUSWEICH")
        c.send("q")
        await raw_until(c, "DANACH")
        c.send("q")                                        # eigene Taste geht vor der globalen
        rest = (await asyncio.wait_for(r.read(-1), 10)).decode("utf-8", "replace")
        self.assertNotIn("NIE", rest)
        w.close()


if __name__ == "__main__":
    unittest.main()
