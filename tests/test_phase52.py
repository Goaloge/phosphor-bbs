"""Top-Listen und Gesamtdateiliste."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, files
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r"


class ListTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0, detect_terminal=False))
        self.db = self.server.db
        self.alice = self.db.create_user("alice", auth.hash_password("secret1"))
        self.db.create_area("zz_one", "Area One", "")
        self.area = {a["tag"]: a["id"] for a in self.db.areas(10, self.alice)}["zz_one"]
        self.db.post_message(self.area, self.alice, "a", "x")
        self.db.post_message(self.area, self.alice, "b", "x", from_name="Fern")
        await self.server.start()
        self.clients = []

    async def asyncTearDown(self):
        for c in self.clients:
            c.w.close()
        await self.server.stop()
        self.tmp.cleanup()

    def test_posters_count_local_accounts_only(self):
        self.assertEqual(self.db.top_posters([self.area]), [("alice", 1)])
        self.assertEqual(self.db.top_posters([]), [])

    def test_file_list_text(self):
        row = {"area_name": "Zeug", "name": "A.ZIP", "size": 10, "uploaded": 0, "description": "Zeile\x1b[2J\nzwei"}
        text = files.file_list_text([row], "Test")
        self.assertIn("--- Zeug ---", text)
        self.assertIn("A.ZIP  (", text)
        self.assertIn("    Zeile[2J\r\n    zwei\r\n", text)
        self.assertNotIn("\x1b", text)

    async def test_menu_entry_shows_lists(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        self.clients.append(c)
        for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", "alice" + ENTER), ("Password", "secret1" + ENTER)):
            await c.expect(wait)
            c.send(key)
        for _ in range(6):
            await asyncio.sleep(0.3)
            c.send(" ")
        await c.expect("Main Menu")
        c.send("T")
        await c.expect("Most calls")
        await c.expect("alice")
        c.send(" ")
        await c.expect("Most messages")


if __name__ == "__main__":
    unittest.main()
