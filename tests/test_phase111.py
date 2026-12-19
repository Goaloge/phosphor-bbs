"""0.64.0: PING-Antwort, Zeitzone, Rücksendung unzustellbarer Netmail."""
import asyncio_quiet  # noqa: F401
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn
from phosphor.config import Config
from phosphor.server import BBSServer

ME, HUB = ftn.Addr.parse("2:240/8006"), ftn.Addr.parse("2:240/1")


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.server = BBSServer(base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.server.start()
        self.link = ftn.Link(name="hub", address=HUB, netmail=True)
        self.mgr = ftn.FtnManager(self.server, ftn.FtnConfig(address=ME, links=[self.link], hub=True))

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def toss(self, ident, **kw):
        res = ftn.toss_result()
        msg = ftn.Msg(**dict({"orig": HUB, "dest": ME, "frm": "Jane Doe", "to": "PING", "subject": "test", "vias": ["2:240/1 @x"]}, **kw))
        self.mgr._toss_netmail(self.link, msg, ident, res)
        return self.mgr._fwd.get(self.link.key, [])

    async def test_ping_is_answered_with_the_path(self):
        out = self.toss("a")
        self.assertEqual((out[0][1], out[0][3], out[0][4], out[0][5]), (HUB, "Jane Doe", "Ping", "Pong: test"))
        self.assertIn("Via 2:240/1 @x", out[0][6])
        self.assertIn("TZUTC: ", out[0][6])

    async def test_robots_do_not_answer_each_other(self):
        self.assertEqual(self.toss("b", frm="Ping"), [])

    async def test_unroutable_netmail_is_returned_once(self):
        far = ftn.Addr.parse("3:1/1")
        out = self.toss("c", dest=far, to="Someone", body=["hello"])
        self.assertEqual(out[0][5], "Undeliverable: test")
        self.assertIn("no route", out[0][6])
        self.assertEqual(len(self.toss("d", dest=far, to="Someone", subject="Undeliverable: test")), 1)


if __name__ == "__main__":
    unittest.main()
