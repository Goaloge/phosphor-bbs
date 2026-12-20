"""Bretter abonnieren: in der Brettliste, Voreinstellung für Netzbretter, Meldung beim Login."""
import asyncio_quiet  # noqa: F401
import asyncio
import tempfile
import unittest
from pathlib import Path

from phosphor import auth
from phosphor.db import Database
from test_phase2 import Phase2Tests

ENTER = "\r"


class DbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "bbs.db")
        self.addCleanup(self.db.close)

    def echo(self, tag):
        aid = self.db.create_area(tag, tag, "")
        self.db.set_echotag(aid, tag.upper())
        return aid

    def test_default_subscribes_everything(self):
        uid = self.db.create_user("a", "x")
        aid = self.echo("netz")
        self.assertEqual(self.db.newscan_off(uid), set())
        self.assertIn(aid, [a["id"] for a in self.db.areas(10, uid)])

    def test_unsubscribed_start(self):
        self.db.echo_subscribed = False
        early = self.db.create_user("a", "x")
        eid = self.echo("netz")
        local = self.db.create_area("lokal", "Lokal", "")
        late = self.db.create_user("b", "x")
        self.assertEqual(self.db.newscan_off(early), {eid})        # neues Netzbrett: für alle aus
        self.assertEqual(self.db.newscan_off(late), {eid})         # neuer Benutzer: Netzbretter aus
        self.assertNotIn(local, self.db.newscan_off(late))         # eigene Bretter bleiben an

    def test_summary_counts_only_subscribed(self):
        uid = self.db.create_user("a", "x")
        other = self.db.create_user("o", "x")
        one, two = self.db.create_area("eins", "Eins", ""), self.db.create_area("zwei", "Zwei", "")
        for aid, n in ((one, 3), (two, 5)):
            for _ in range(n):
                self.db.post_message(aid, other, "s", "b")
        self.assertEqual(self.db.unread_summary(uid, 10), (8, 2))
        self.db.set_newscan(uid, two, False)
        self.assertEqual(self.db.unread_summary(uid, 10), (3, 1))


class ListTests(Phase2Tests):
    async def test_subscribe_in_the_board_list_and_login_text(self):
        one = self.db.create_area("netz_eins", "Netz Eins", "")
        for _ in range(4):
            self.db.post_message(one, self.bob, "s", "b")
        c = await self.login("alice", before="Subscribed boards")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Netz Eins")
        row = [a["id"] for a in self.db.areas(10, self.alice.__int__() if hasattr(self.alice, "__int__") else self.alice)].index(one) + 1
        c.send("s%d" % row + ENTER)
        await c.expect("Netz Eins")
        self.assertIn(one, self.db.newscan_off(self.alice))
        c.send("f" + ENTER)                                      # nur Abos: Netz Eins verschwindet
        await c.expect("subscribed boards only")
        while "Area number" not in c.buf:
            c.buf += (await asyncio.wait_for(c.r.read(4096), 12)).decode("latin-1")
        self.assertNotIn("Netz Eins", c.buf.split("Area number")[0])


class LightbarTests(unittest.IsolatedAsyncioTestCase):
    async def test_s_key_toggles_the_line_under_the_bar(self):
        from test_phase39 import TelnetTests
        t = TelnetTests("ansi_login")
        await t.asyncSetUp()
        try:
            c = await t.ansi_login("alice")
            first = t.db.areas(10, t.alice)[0]["id"]
            c.send("M")
            await c.expect("Messages")
            c.send("A")
            await c.expect("Message areas")
            await asyncio.sleep(0.5)
            c.send("s")
            for _ in range(40):
                await asyncio.sleep(0.1)
                if first in t.db.newscan_off(t.alice):
                    break
            self.assertIn(first, t.db.newscan_off(t.alice))
            c.send("s")
            for _ in range(40):
                await asyncio.sleep(0.1)
                if first not in t.db.newscan_off(t.alice):
                    break
            self.assertNotIn(first, t.db.newscan_off(t.alice))
        finally:
            await t.asyncTearDown()


for _name in [n for n in dir(Phase2Tests) if n.startswith("test_")]:
    setattr(ListTests, _name, None) if _name != "test_subscribe_in_the_board_list_and_login_text" else None
del Phase2Tests

if __name__ == "__main__":
    unittest.main()
