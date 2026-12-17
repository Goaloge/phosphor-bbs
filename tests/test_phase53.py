"""Chat-Zeiten und Pflicht-Umfragen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.chat import in_hours
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r"


class HoursTests(unittest.TestCase):
    def test_ranges(self):
        self.assertTrue(in_hours("18:00-23:00", "18:00"))
        self.assertFalse(in_hours("18:00-23:00", "23:00"))
        self.assertTrue(in_hours("22:00-02:00", "01:59"))
        self.assertFalse(in_hours("22:00-02:00", "12:00"))
        self.assertTrue(in_hours("unsinn", "12:00"))


class RequiredPollTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0, detect_terminal=False))
        self.db = self.server.db
        self.alice = self.db.create_user("alice", auth.hash_password("secret1"))
        self.pid = self.db.create_poll("Tee oder Kaffee?", ["Tee", "Kaffee"], 0)
        await self.server.start()

    async def asyncTearDown(self):
        await self.server.stop()
        self.tmp.cleanup()

    async def test_login_waits_for_the_vote(self):
        self.db.set_poll_required(self.pid, True)
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", "alice" + ENTER), ("Password", "secret1" + ENTER)):
            await c.expect(wait)
            c.send(key)
        await c.expect("vote first")
        await c.expect("Tee oder Kaffee?")
        c.send(ENTER)                                   # keine Wahl: die Frage kommt wieder
        await c.expect("Tee oder Kaffee?")
        c.send("1" + ENTER)
        await c.expect("Kaffee")
        for _ in range(50):
            if self.db.poll_voted(self.pid, self.alice) is not None:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(self.db.required_polls(10, self.alice), [])
        w.close()

    def test_only_required_open_polls(self):
        self.assertEqual(self.db.required_polls(10, self.alice), [])
        self.db.set_poll_required(self.pid, True)
        self.db.set_poll_closed(self.pid, True)
        self.assertEqual(self.db.required_polls(10, self.alice), [])


if __name__ == "__main__":
    unittest.main()
