"""Twit-Filter und Rundmail."""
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


class TwitAndBroadcastTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0, detect_terminal=False))
        self.db = self.server.db
        h = auth.hash_password("secret1")
        self.alice = self.db.create_user("alice", h)
        self.bob = self.db.create_user("Bob", h)
        self.boss = self.db.create_user("boss", h, level=255)
        self.db.create_area("zz_one", "Area One", "")
        self.area = {a["tag"]: a["id"] for a in self.db.areas(10, self.alice)}["zz_one"]
        await self.server.start()
        self.clients = []

    async def asyncTearDown(self):
        for c in self.clients:
            c.w.close()
        await self.server.stop()
        self.tmp.cleanup()

    def unread(self):
        return [a["unread"] for a in self.db.areas(10, self.alice) if a["id"] == self.area][0]

    def test_filter_covers_areas_and_mail(self):
        mine = self.db.post_message(self.area, self.boss, "a", "x")
        self.db.post_message(self.area, self.bob, "b", "x")
        self.db.post_message(self.area, self.boss, "c", "x", from_name="Fremder Ärger")
        self.db.send_mail(self.bob, self.alice, "hi", "x")
        self.assertTrue(self.db.toggle_twit(self.alice, "BOB"))
        self.assertTrue(self.db.toggle_twit(self.alice, "fremder ärger"))
        self.assertEqual(self.db.message_ids(self.area, self.alice), [mine])
        self.assertEqual(len(self.db.message_ids(self.area)), 3)
        self.assertEqual(self.unread(), 1)
        self.assertEqual([m["id"] for m in self.db.unread_messages(self.alice, self.area, 10)], [mine])
        self.assertEqual((self.db.inbox(self.alice), self.db.unread_mail(self.alice)), ([], 0))
        self.assertFalse(self.db.toggle_twit(self.alice, "bob"))
        self.assertEqual((self.unread(), self.db.unread_mail(self.alice)), (2, 1))

    async def login(self, handle):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        self.clients.append(c)
        for wait, text in (("Language", "E"), ("Choose", "3"), ("Handle", handle + ENTER), ("Password", "secret1" + ENTER)):
            await c.expect(wait)
            c.send(text)
        for _ in range(6):
            await asyncio.sleep(0.3)
            c.send(" ")
        await c.expect("Main Menu")
        return c

    async def test_twit_menu_refuses_sysop(self):
        c = await self.login("alice")
        c.send("P")
        await c.expect("Ignore senders")
        c.send("X")
        await c.expect("Name to ignore")
        c.send("boss" + ENTER)
        await c.expect("cannot ignore")
        c.send("Bob" + ENTER)
        await c.expect("is now ignored")
        self.assertEqual(self.db.twits(self.alice), ["bob"])

    async def test_broadcast(self):
        self.db.update_user(self.bob, locked=1)
        c = await self.login("boss")
        c.send("E")
        await c.expect("to all")
        c.send("A" + ENTER)
        await c.expect("From which level")
        c.send(ENTER)
        await c.expect("Subject")
        c.send("News" + ENTER)
        await asyncio.sleep(0.5)
        c.send("Hello" + ENTER + "/S" + ENTER)
        await c.expect("Send to 1 users?")
        c.send("Y")
        await c.expect("Sent to 1 users")
        self.assertEqual([m["subject"] for m in self.db.inbox(self.alice)], ["News"])
        self.assertEqual(self.db.inbox(self.bob), [])


if __name__ == "__main__":
    unittest.main()
