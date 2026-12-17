"""Menü-Timer."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, menus
from phosphor.config import Config
from phosphor.server import BBSServer
from phosphor.terminal import Terminal
from test_phosphor import Client


class TimerTests(unittest.IsolatedAsyncioTestCase):
    def test_definition_and_check(self):
        good = {"timer": {"seconds": 5, "action": "stub"}}
        self.assertEqual(menus._timer(good), (5, "stub"))
        for bad in (1, {"seconds": 4, "action": "stub"}, {"seconds": "9", "action": "stub"}, {"seconds": 9}):
            self.assertIsNone(menus._timer({"timer": bad}))
        item = {"key": "A", "text": "t", "action": "stub"}
        problems = menus.check_menus({"main": {"title": "t", "items": [item], "timer": {"seconds": 1}}},
                                     {"de": {"t": "x"}})
        self.assertTrue(any("timer" in p for p in problems))

    async def test_key_or_timeout(self):
        async def never():
            await asyncio.sleep(30)

        term = Terminal(SimpleNamespace(read_key=never), idle_timeout=60)
        self.assertIsNone(await term.read_key_within(0.05))


class TimerInTheBBS(unittest.IsolatedAsyncioTestCase):
    async def test_timer_fires_once(self):
        with tempfile.TemporaryDirectory() as d:
            default = json.loads((Path(menus.__file__).parent / "themes" / "default" / "menus.json").read_text(encoding="utf-8"))
            default["main"]["timer"] = {"seconds": 5, "action": "stub"}
            folder = Path(d) / "themes" / "default"
            folder.mkdir(parents=True)
            (folder / "menus.json").write_text(json.dumps(default), encoding="utf-8")
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False))
            server.db.create_user("alice", auth.hash_password("secret1"))
            await server.start()
            r, w = await asyncio.open_connection("127.0.0.1", server.port)
            c = Client(r, w)
            try:
                for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", "alice\r"), ("Password", "secret1\r")):
                    await c.expect(wait)
                    c.send(key)
                for _ in range(6):
                    await asyncio.sleep(0.3)
                    c.send(" ")
                await c.expect("Main Menu")
                await c.expect("coming soon", timeout=12)
            finally:
                w.close()
                await server.stop()


if __name__ == "__main__":
    unittest.main()
