"""Große Bündel (Rückstau) werden Paket für Paket verarbeitet, unbekannte Echos je nach Einstellung verworfen oder aufgehoben (0.46.0)."""
import asyncio_quiet  # noqa: F401
import asyncio
import itertools
import time
from types import SimpleNamespace
from unittest import mock
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import binkp, control, ftn, pollog
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.server import BBSServer

HUB, ME = "2:240/1", "2:240/9999"


def packet(tag, n, start=0):
    a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
    msgs = [(a, b, 0, "All", "Hub", "Betreff %s %d" % (tag, start + i),
             "AREA:%s\rMSGID: 2:240/1 %s%06x\rText %d\r" % (tag, tag[:2].lower(), start + i, i)) for i in range(n)]
    return ftn.write_packet(a, b, "", msgs, "utf-8")


def bundle(path: Path, parts):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (tag, n) in enumerate(parts):
            z.writestr("%08x.pkt" % i, packet(tag, n, i * 1000))


class Base(unittest.IsolatedAsyncioTestCase):
    unknown = None

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": ME, "links": [{"name": "Hub", "address": HUB, "host": "127.0.0.1", "password": "x",
                                                            "areas": ["WANTED"]}],
               "areas": {"WANTED": {"area": "wanted", "name": "Gewollt"}}}
        if self.unknown:
            cfg["unknown_echoes"] = self.unknown
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.m = self.server.ftn

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def posted(self):
        return self.server.db.conn.execute("SELECT count(*) FROM messages WHERE subject LIKE 'Betreff %'").fetchone()[0]

    def held(self):
        return list(self.m.held.glob("*.pkt"))


class AutoModeTests(Base):
    async def test_big_bundle_drops_unknown_echoes_but_keeps_wanted_ones(self):
        old = ftn.BIG_BUNDLE
        ftn.BIG_BUNDLE = 1000                                       # „groß“ ist schon ein kleines Bündel
        self.addCleanup(setattr, ftn, "BIG_BUNDLE", old)
        bundle(self.m.inbound / "0000fffb.mo0", [("WANTED", 3), ("WEATHER", 40), ("RU.HOME", 7), ("WANTED", 2)])
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["dropped"], res["held"], res["bad"]), (5, 47, 0, 0))
        self.assertEqual(self.posted(), 5)
        self.assertEqual(self.held(), [])
        self.assertEqual(list(self.m.inbound.iterdir()), [])
        info = control.read_held(self.base)
        self.assertEqual((info["dropped_total"], info["dropped"]["WEATHER"], info["total"]), (47, 40, 0))
        self.assertEqual(Data(self.base).held_state()["dropped"]["RU.HOME"], 7)
        db = self.server.db                                         # mit Brett verschwindet das Echo aus der Anzeige
        db.create_area("wetter", "Wetter", "")
        db.set_echotag(db.area_by_tag("wetter")["id"], "WEATHER")
        state = Data(self.base).held_state()
        self.assertEqual((state["dropped"], state["dropped_total"]), ({"RU.HOME": 7}, 7))

    async def test_small_file_keeps_unknown_echoes(self):
        (self.m.inbound / "0001.pkt").write_bytes(packet("WEATHER", 3))
        res = await self.m.toss()
        self.assertEqual((res["held"], res["dropped"]), (3, 0))
        self.assertEqual(len(self.held()), 1)

    async def test_retry_never_drops_held_mail(self):
        (self.m.inbound / "0001.pkt").write_bytes(packet("WEATHER", 2))
        await self.m.toss()
        old = ftn.BIG_BUNDLE
        ftn.BIG_BUNDLE = 10
        self.addCleanup(setattr, ftn, "BIG_BUNDLE", old)
        self.m.cfg.links[0].areas.append("OTHER")                    # Konfiguration ändert sich: Wiederholung läuft
        res = await self.m.toss()
        self.assertEqual(res["dropped"], 0)
        self.assertEqual(len(self.held()), 1)


class ModeTests(unittest.IsolatedAsyncioTestCase):
    async def run_mode(self, mode):
        class T(Base):
            unknown = mode

            async def runTest(self):
                pass
        t = T()
        await t.asyncSetUp()
        try:
            old = ftn.BIG_BUNDLE
            ftn.BIG_BUNDLE = 1000
            try:
                bundle(t.m.inbound / "big.mo0", [("WEATHER", 20)])
                big = await t.m.toss()
                (t.m.inbound / "small.pkt").write_bytes(packet("COOKING", 2))
                small = await t.m.toss()
            finally:
                ftn.BIG_BUNDLE = old
            return big, small
        finally:
            await t.asyncTearDown()

    async def test_hold_always_keeps(self):
        big, small = await self.run_mode("hold")
        self.assertEqual((big["held"], big["dropped"], small["held"]), (20, 0, 2))

    async def test_drop_always_drops(self):
        big, small = await self.run_mode("drop")
        self.assertEqual((big["dropped"], small["dropped"], small["held"]), (20, 2, 0))

    def test_config_validation(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "ftn.json"
        p.write_text(json.dumps({"address": ME, "unknown_echoes": "bogus"}))
        with self.assertRaises(ValueError):
            ftn.FtnConfig.load(p)
        p.write_text(json.dumps({"address": ME}))
        self.assertEqual(ftn.FtnConfig.load(p).unknown_echoes, "auto")


class FullHoldTests(Base):
    async def test_full_store_drops_and_warns_once(self):
        self.m.HELD_MAX_FILES = 1
        for i in range(4):
            (self.m.inbound / ("%d.pkt" % i)).write_bytes(packet("E%d" % i, 2))
        res = await self.m.toss()
        self.assertEqual((len(self.held()), res["dropped"], res["bad"]), (1, 6, 0))


class BundleSafetyTests(Base):
    async def test_bundle_is_read_packet_by_packet(self):
        bundle(self.m.inbound / "a.mo0", [("WANTED", 5)] * 30)
        got = list(ftn.FtnManager._iter_packets(self.m.inbound / "a.mo0"))
        self.assertEqual(len(got), 30)

    async def test_zip_bomb_and_oversize_entries_are_refused(self):
        p = self.m.inbound / "bomb.mo0"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("x.pkt", b"\0" * (6 * 1024 * 1024))              # 6 MB aus Nullen: Verhältnis weit über dem Limit
        got = list(ftn.FtnManager._iter_packets(p))
        self.assertEqual((got[0][1], "suspiciously" in got[0][2]), (None, True))      # der Eintrag wird gemeldet, nicht das ganze Bündel
        res = await self.m.toss()
        self.assertEqual(res["bad"], 1)
        self.assertEqual(list(self.m.inbound.iterdir()), [])                           # Bündel selbst ist verarbeitet

    async def test_long_toss_does_not_block_other_tasks(self):
        bundle(self.m.inbound / "b.mo0", [("WEATHER", 300)] * 40)
        turns = []

        async def other():                               # zählt, wie oft eine zweite Aufgabe an die Reihe kommt
            while True:
                turns.append(1)
                await asyncio.sleep(0)

        t = asyncio.ensure_future(other())
        clock = itertools.count()                        # jede Abfrage der Uhr ist eine Zehntelsekunde später
        fake = SimpleNamespace(monotonic=lambda: next(clock) / 10, time=time.time, strftime=time.strftime,
                               localtime=time.localtime, gmtime=time.gmtime, mktime=time.mktime, strptime=time.strptime)
        old = ftn.BIG_BUNDLE
        ftn.BIG_BUNDLE = 1000
        try:
            with mock.patch.object(ftn, "time", fake):
                await self.m.toss()
        finally:
            ftn.BIG_BUNDLE = old
            t.cancel()
        self.assertGreaterEqual(len(turns), 40)          # mindestens einmal je Paket, unabhängig vom Tempo des Rechners


class PacketLimitTests(unittest.TestCase):
    def test_packets_with_many_messages_are_allowed(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        msgs = [(a, b, 0, "All", "x", "s", "AREA:T\rt\r")] * 5000
        self.assertEqual(len(ftn.read_packet(ftn.write_packet(a, b, "", msgs))[3]), 5000)


class BinkpLimitTests(unittest.TestCase):
    def test_limits_are_generous_but_bounded(self):
        self.assertGreaterEqual(binkp.MAX_FILE, 512 * 1024 * 1024)
        self.assertLessEqual(binkp.MAX_FILE, 2 * 1024 ** 3)
        self.assertGreater(binkp.MAX_SESSION_BYTES, binkp.MAX_FILE)


if __name__ == "__main__":
    unittest.main()
