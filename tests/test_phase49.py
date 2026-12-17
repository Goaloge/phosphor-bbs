"""Newscan-Auswahl pro Benutzer und Quick-Scan."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

import asyncio

ENTER = "\r"


class ScanTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0, min_password=6))
        self.db = self.server.db
        self.alice = self.db.create_user("alice", auth.hash_password("secret1"))
        self.bob = self.db.create_user("bob", auth.hash_password("secret1"))
        self.db.create_area("zz_one", "Area One", "")
        self.db.create_area("zz_two", "Area Two", "")
        ids = {a["tag"]: a["id"] for a in self.db.areas(10, self.alice)}
        self.one, self.two = ids["zz_one"], ids["zz_two"]
        for a in self.db.areas(10, self.alice):
            if a["id"] not in (self.one, self.two):
                self.db.set_newscan(self.alice, a["id"], False)
        self.first = self.db.post_message(self.one, self.bob, "Erste", "Text eins")
        self.second = self.db.post_message(self.one, self.bob, "Zweite", "Text zwei")
        self.db.post_message(self.two, self.bob, "Dritte", "Text drei")
        await self.server.start()
        self.clients = []

    async def asyncTearDown(self):
        for c in self.clients:
            c.w.close()
        await self.server.stop()
        self.tmp.cleanup()

    async def to_messages(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        self.clients.append(c)
        for wait, text in (("Language", "E"), ("Choose", "3"), ("Handle", "alice" + ENTER),
                           ("Password", "secret1" + ENTER)):
            await c.expect(wait)
            c.send(text)
        for _ in range(6):
            await asyncio.sleep(0.3)
            c.send(" ")
        await c.expect("Main Menu")
        c.send("M")
        await c.expect("Quick scan")
        return c

    def test_exclusion_and_total(self):
        self.assertEqual(self.db.unread_total(self.alice, 10), 3)
        self.db.set_newscan(self.alice, self.one, False)
        self.assertEqual(self.db.unread_total(self.alice, 10), 1)
        self.db.set_newscan(self.alice, self.one, True)
        self.assertEqual(self.db.unread_total(self.alice, 10), 3)

    async def test_choose_areas(self):
        c = await self.to_messages()
        c.send("B")
        await c.expect("Areas to scan")
        number = [a["id"] for a in self.db.areas(10, self.alice)].index(self.two) + 1
        c.send(str(number) + ENTER)
        await c.expect("[ ]")
        c.send(ENTER)
        await asyncio.sleep(0.3)
        self.assertIn(self.two, self.db.newscan_off(self.alice))

    async def test_quick_scan_reads_in_order_only(self):
        c = await self.to_messages()
        c.send("K")
        await c.expect("3 new messages")
        await c.expect("mark all read")
        c.send("2" + ENTER)                      # die zweite zuerst: die erste bleibt neu
        await c.expect("Text zwei")
        await asyncio.sleep(0.3)
        self.assertEqual(self.db.lastread(self.alice, self.one), 0)
        c.send("Q")
        await c.expect("mark all read")
        c.send("1" + ENTER)
        await c.expect("Text eins")
        await asyncio.sleep(0.3)
        self.assertEqual(self.db.lastread(self.alice, self.one), self.first)

    async def test_mark_all(self):
        c = await self.to_messages()
        c.send("K")
        await c.expect("mark all read")
        c.send("M" + ENTER)
        await c.expect("as read?")
        c.send("Y")
        await c.expect("Marked as read")
        self.assertEqual(self.db.unread_total(self.alice, 10), 0)


if __name__ == "__main__":
    unittest.main()
