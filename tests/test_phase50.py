"""Terminal-Erkennung und Theme-Auswahl."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r"


class Base(unittest.IsolatedAsyncioTestCase):
    cfg = {}

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0, **self.cfg))
        self.db = self.server.db
        self.alice = self.db.create_user("alice", auth.hash_password("secret1"))
        await self.server.start()
        self.clients = []

    async def asyncTearDown(self):
        for c in self.clients:
            c.w.close()
        await self.server.stop()
        self.tmp.cleanup()

    async def connect(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        self.clients.append(c)
        return c

    def session(self):
        return list(self.server.nodes.values())[0]


class DetectTests(Base):
    async def answer(self, column, typed=""):
        c = await self.connect()
        await c.expect("Language")
        c.send("E")
        await c.expect("\x1b[6n")
        c.send(typed + "\x1b[1;1R")
        await c.expect("\x1b[6n")
        c.send("\x1b[1;%dR" % column)
        return c

    async def check(self, column, mode):
        c = await self.answer(column)
        await c.expect("Handle")
        self.assertNotIn("Choose", c.buf)
        self.assertEqual(self.session().term.mode, mode)

    async def test_utf8(self):
        await self.check(2, "utf8")

    async def test_cp437(self):
        await self.check(4, "cp437")

    async def test_unclear_asks(self):
        c = await self.answer(7)
        await c.expect("Choose")

    async def test_typed_ahead_keys_are_kept(self):
        c = await self.answer(2, typed="alice" + ENTER)
        await c.expect("Password")

    async def test_silent_terminal_asks(self):
        c = await self.connect()
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")


class ThemeTests(Base):
    cfg = {"ask_theme": True, "detect_terminal": False, "themes": ["default", "gehirn"]}

    async def to_handle(self, choice):
        c = await self.connect()
        for wait, key in (("Language", "E"), ("Choose", "3"), ("Theme:", None)):
            await c.expect(wait)
            if key:
                c.send(key)
        await c.expect("Number")
        c.send(choice)
        await c.expect("Handle")
        return c

    @unittest.skipUnless((Path(__file__).resolve().parent.parent / "phosphor" / "themes" / "gehirn").is_dir(), "privates Theme fehlt")
    async def test_choice_at_connect(self):
        self.assertEqual(self.server.theme_names(), ["default", "gehirn"])
        await self.to_handle("2")
        self.assertEqual(self.session().theme.name, "gehirn")

    @unittest.skipUnless((Path(__file__).resolve().parent.parent / "phosphor" / "themes" / "gehirn").is_dir(), "privates Theme fehlt")
    async def test_saved_theme_wins_after_login(self):
        self.db.update_user(self.alice, theme="gehirn")
        c = await self.to_handle(ENTER)
        self.assertEqual(self.session().theme.name, "default")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("secret1" + ENTER)
        for _ in range(100):
            await asyncio.sleep(0.05)
            if self.session().theme.name == "gehirn":
                break
        self.assertEqual(self.session().theme.name, "gehirn")

    async def test_removed_theme_and_plugin_texts(self):
        self.server.theme.add_lang("en", {"x.y": "hallo"})
        self.assertEqual(self.server.theme_for("gehirn").t("en", "x.y"), "hallo")
        self.server.config.themes = []
        self.assertIs(self.server.theme_for("gehirn"), self.server.theme)
        self.assertIs(self.server.theme_for("../x"), self.server.theme)


if __name__ == "__main__":
    unittest.main()
