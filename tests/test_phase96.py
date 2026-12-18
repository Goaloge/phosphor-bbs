"""Ein kaputtes Paket im Bündel macht nicht das ganze Bündel wertlos; überlange Felder werden gekürzt statt abgelehnt (0.47.0)."""
import asyncio_quiet  # noqa: F401
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase95 import packet, HUB, ME


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": ME, "links": [{"name": "Hub", "address": HUB, "host": "127.0.0.1", "password": "x",
                                                            "packet_password": "pw", "areas": ["WANTED"]}],
               "areas": {"WANTED": {"area": "wanted", "name": "Gewollt"}}}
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


def pk(tag, n, start=0):
    a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
    msgs = [(a, b, 0, "All", "Hub", "Betreff %s %d" % (tag, start + i),
             "AREA:%s\rMSGID: 2:240/1 %06x\rText\r" % (tag, start + i)) for i in range(n)]
    return ftn.write_packet(a, b, "pw", msgs, "utf-8")


class BundleResilienceTests(Base):
    async def test_one_broken_packet_does_not_spoil_the_bundle(self):
        good1, good2 = pk("WANTED", 3, 0), pk("WANTED", 4, 100)
        broken = good1[:200]                                     # mitten in der Nachricht abgeschnitten
        with zipfile.ZipFile(self.m.inbound / "a.mo0", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("0001.pkt", good1)
            z.writestr("0002.pkt", broken)
            z.writestr("0003.pkt", good2)
            z.writestr("0004.pkt", b"\0" * 70)                    # Typ 0: kein Paket
        res = await self.m.toss()
        self.assertEqual(res["echo"], 7)
        self.assertEqual(res["bad"], 2)
        self.assertEqual(self.posted(), 7)
        self.assertEqual(list(self.m.inbound.iterdir()), [])
        names = [p.name for p in self.m.bad.iterdir()]
        self.assertEqual(len(names), 2)                          # Muster der kaputten Pakete zur Untersuchung
        self.assertTrue(all(n.startswith("a.mo0-") for n in names))

    async def test_errors_that_apply_to_the_whole_file_still_reject_it(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        wrong = ftn.write_packet(a, b, "falsch", [(a, b, 0, "All", "x", "s", "AREA:WANTED\rx\r")], "utf-8")
        with zipfile.ZipFile(self.m.inbound / "b.tu0", "w") as z:
            for i in range(5):
                z.writestr("%04d.pkt" % i, wrong)
        res = await self.m.toss()
        self.assertEqual(res["bad"], 1)                          # eine Datei, nicht fünf Pakete
        self.assertEqual([p.name.split("_", 1)[1] for p in self.m.bad.iterdir()], ["b.tu0"])

    async def test_unreadable_zip_entry_is_skipped(self):
        p = self.m.inbound / "c.we0"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
            z.writestr("0001.pkt", pk("WANTED", 2, 0))
            z.writestr("0002.pkt", pk("WANTED", 2, 50))
        raw = bytearray(p.read_bytes())
        i = raw.index(b"0002.pkt") + 8 + 80                         # Daten des zweiten Eintrags beschädigen
        raw[i:i + 20] = b"\xff" * 20
        p.write_bytes(bytes(raw))
        res = await self.m.toss()
        self.assertGreaterEqual(res["echo"], 2)
        self.assertEqual(list(self.m.inbound.iterdir()), [])

    async def test_single_broken_packet_file_still_goes_to_bad(self):
        (self.m.inbound / "d.pkt").write_bytes(pk("WANTED", 1)[:150])
        res = await self.m.toss()
        self.assertEqual(res["bad"], 1)
        self.assertEqual(len(list(self.m.bad.iterdir())), 1)


class LenientStringTests(unittest.TestCase):
    def test_overlong_fields_are_shortened_not_rejected(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        raw = bytearray(ftn.write_packet(a, b, "", [(a, b, 0, "All", "Hub", "x", "AREA:T\rMSGID: 2:240/1 1\rtext\r")], "utf-8"))
        i = raw.index(b"All\0")
        raw[i:i + 4] = b"A" * 50 + b"\0"                        # Empfängername mit 50 statt höchstens 35 Zeichen
        got = ftn.read_packet(bytes(raw))[3]
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].to, "A" * 36)

    def test_missing_terminator_is_still_an_error(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        raw = ftn.write_packet(a, b, "", [(a, b, 0, "All", "Hub", "s", "AREA:T\rtext\r")], "utf-8")
        with self.assertRaises(ftn.PacketError):
            ftn.read_packet(raw[:-8])


if __name__ == "__main__":
    unittest.main()
