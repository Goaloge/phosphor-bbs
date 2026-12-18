"""Unbekannte Echo-Post wird zurückgehalten statt verworfen, TIC- und andere Nicht-Post-Dateien liegen sauber abseits (0.45.0)."""
import asyncio_quiet  # noqa: F401
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import control, ftn
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.server import BBSServer

HUB, ME = "2:240/1", "2:240/9999"


def packet(tag="TEST_ECHO", n=1, pw=""):
    a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
    msgs = [(a, b, 0, "All", "Hub", "Betreff %d" % i, "AREA:%s\rMSGID: 2:240/1 %08x\rText %d\r" % (tag, abs(hash((tag, i, n))) % 0xFFFFFFFF, i))
            for i in range(n)]
    return ftn.write_packet(a, b, pw, msgs, "utf-8")


class HeldTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": ME, "links": [{"name": "Hub", "address": HUB, "host": "127.0.0.1", "password": "x", "areas": []}],
               "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}}
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.m = self.server.ftn

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def drop(self, name, data):
        (self.m.inbound / name).write_bytes(data)

    def posted(self):
        return self.server.db.conn.execute("SELECT count(*) FROM messages WHERE subject LIKE 'Betreff %'").fetchone()[0]

    def held_files(self):
        return list(self.m.held.glob("*.pkt"))

    async def test_unrouted_echo_is_held_not_lost(self):
        self.drop("0001.pkt", packet(n=3))
        res = await self.m.toss()
        self.assertEqual((res["held"], res["echo"], res["bad"]), (3, 0, 0))
        self.assertEqual(len(self.held_files()), 1)
        self.assertEqual(list(self.m.inbound.iterdir()), [])
        self.assertEqual(list(self.m.bad.iterdir()), [])
        info = control.read_held(self.base)
        self.assertEqual((info["total"], info["tags"], info["dropped_total"]), (3, {"TEST_ECHO": 3}, 0))
        self.assertEqual(Data(self.base).held_state()["total"], 3)

    async def test_mail_is_sorted_in_once_the_link_subscribes(self):
        self.drop("0001.pkt", packet(n=3))
        await self.m.toss()
        self.assertEqual(self.posted(), 0)
        await self.m.toss()                                     # nichts geändert: kein erneuter Versuch
        self.assertEqual(len(self.held_files()), 1)
        self.m.cfg.links[0].areas.append("TEST_ECHO")            # abonniert
        res = await self.m.toss()
        self.assertEqual(res["echo"], 3)
        self.assertEqual(self.posted(), 3)
        self.assertEqual(self.held_files(), [])
        self.assertEqual(control.read_held(self.base)["total"], 0)
        res = await self.m.toss()
        self.assertEqual(self.posted(), 3)                      # nicht doppelt

    async def test_partly_routable_packet_waits_for_the_rest_without_duplicates(self):
        self.m.cfg.links[0].areas.append("TEST_ECHO")
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        data = ftn.write_packet(a, b, "", [
            (a, b, 0, "All", "Hub", "Betreff 1", "AREA:TEST_ECHO\rMSGID: 2:240/1 aaaa0001\rText\r"),
            (a, b, 0, "All", "Hub", "Betreff 2", "AREA:ANDERES\rMSGID: 2:240/1 aaaa0002\rText\r")], "utf-8")
        self.drop("0002.pkt", data)
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"]), (1, 1))
        self.assertEqual(len(self.held_files()), 1)
        self.m.cfg.links[0].areas.append("ANDERES")              # Brett fehlt noch: bleibt liegen, Nachricht 1 wird nicht doppelt
        await self.m.toss()
        self.assertEqual(self.posted(), 1)
        self.assertEqual(len(self.held_files()), 1)

    async def test_real_errors_still_go_to_bad(self):
        self.m.cfg.links[0].packet_password = "geheim"
        self.drop("0003.pkt", packet(pw="falsch"))
        res = await self.m.toss()
        self.assertEqual((res["bad"], res["held"]), (1, 0))
        self.assertEqual(len(list(self.m.bad.iterdir())), 1)

    async def test_tic_and_other_files_are_filed_not_bad(self):
        self.drop("BBSindex.tic", b"AREA BBSINDEX\r\nFile x.zip\r\n")
        self.drop("BBSNnode.011", b"ie Knotenliste " + b"x" * 1500)
        res = await self.m.toss()
        self.assertEqual((res["other"], res["bad"]), (2, 0))
        self.assertEqual(list(self.m.bad.iterdir()), [])
        self.assertEqual(len(list(self.m.other.iterdir())), 2)
        self.assertEqual(list(self.m.inbound.iterdir()), [])

    async def test_cap_on_held_mail(self):
        self.m.HELD_MAX_FILES = 1
        self.drop("0004.pkt", packet(tag="E1"))
        self.drop("0005.pkt", packet(tag="E2"))
        res = await self.m.toss()
        self.assertEqual(len(self.held_files()), 1)
        self.assertEqual((res["dropped"], res["bad"]), (1, 0))                 # voll: verworfen, kein Fehler

    async def test_old_held_and_other_files_are_deleted(self):
        self.drop("0006.pkt", packet())
        self.drop("x.tic", b"AREA X\r\n")
        await self.m.toss()
        old = time.time() - 40 * 86400
        for p in self.m.held.glob("*.pkt"):
            os.utime(p, (old, old))
        for p in list(self.m.other.iterdir()):                        # abgelegte Dateien zählen ab dem Ablage-Tag im Namen (0.51.1)
            p.rename(p.with_name("%d_%s" % (old, p.name.split("_", 1)[1])))
        self.m._pruned = 0.0
        await self.m.toss()
        self.assertEqual(self.held_files(), [])
        self.assertEqual(list(self.m.other.iterdir()), [])

    async def test_index_survives_a_restart(self):
        self.drop("0007.pkt", packet(n=2))
        await self.m.toss()
        again = ftn.FtnManager(self.server)
        self.assertEqual(again._held_tags, {"TEST_ECHO": 2})


if __name__ == "__main__":
    unittest.main()
