"""Poll-Protokoll im Stil von Mystic (0.44.0): fidopoll.log, Angaben der Gegenstelle, Dateien, Fehler, Anzeige in der Oberfläche."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import re
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import __version__, auth, control, pollog
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.server import BBSServer
from test_phase5a import free_port

M_NUL, M_ADR, M_ERR = 0, 1, 7
HUB, ME = "2:240/1", "2:240/9999"


def frame(cmd, text=""):
    data = bytes([cmd]) + text.encode()
    return struct.pack(">H", 0x8000 | len(data)) + data


class PologUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_line_format(self):
        pollog.add(self.base, "Scanning 21:1/100", now=time.mktime((2026, 9, 26, 16, 40, 3, 0, 0, -1)))
        self.assertEqual(pollog.path(self.base).read_text(), "Sep 26 16:40:03 Scanning 21:1/100\n")

    def test_hostile_text_stays_one_clean_line(self):
        pollog.add(self.base, "System evil\nSep 01 00:00:00 Session ended (99 sent\x1b[31m\x07")
        lines = pollog.path(self.base).read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertNotIn("\x1b", lines[0])
        self.assertNotIn("\x07", lines[0])
        long = pollog.clean("x" * 1000)
        self.assertLessEqual(len(long), pollog.LINE_MAX)

    def test_rotation_and_keep(self):
        cfg = Config(log_max_kb=100, log_keep=2)
        for i in range(2500):
            pollog.add(self.base, "line %d %s" % (i, "y" * 80), cfg)
        names = sorted(p.name for p in pollog.path(self.base).parent.glob("fidopoll.log*"))
        self.assertEqual(names, ["fidopoll.log", "fidopoll.log.1", "fidopoll.log.2"][:len(names)])
        self.assertLessEqual(len(names), 3)
        self.assertIn("fidopoll.log.1", names)

    def test_tail_for_one_address(self):
        for t in ("---", "Scanning 75:49/0", "Connecting to a port 1", "Session ended (0 sent, 0 rcvd, 0 skip)",
                  "---", "Scanning 21:1/100", "Connecting to b port 2", "---", "Scanning 75:49/0", "Connecting to c port 3"):
            pollog.add(self.base, t)
        mine = pollog.tail(self.base, "75:49/0")
        self.assertEqual([l.split(" ", 3)[3] for l in mine], ["---", "Scanning 75:49/0", "Connecting to c port 3"])
        self.assertEqual(pollog.tail(self.base, "9:9/9"), [])
        self.assertEqual(len(pollog.tail(self.base)), 10)
        self.assertEqual(pollog.tail(Path(self.tmp.name) / "nirgends"), [])

    def test_unwritable_place_does_not_raise(self):
        blocker = self.base / "data"
        blocker.write_text("kein Ordner")
        pollog.add(self.base, "egal")                                     # darf nichts werfen


def two_bbs(root: Path):
    h = auth.hash_password("password1")
    hub_cfg = {"enabled": True, "address": HUB, "binkp_port": free_port(), "binkp_host": "127.0.0.1", "links": [
        {"name": "Leaf", "address": ME, "password": "hubsecret", "packet_password": "pktpw", "areas": ["TEST_ECHO"], "netmail": True}],
        "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}}
    (root / "hub" / "config").mkdir(parents=True)
    (root / "hub" / "config" / "ftn.json").write_text(json.dumps(hub_cfg))
    return h, hub_cfg


class WireTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.servers = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    async def boot(self, name, cfg):
        (self.root / name / "config").mkdir(parents=True, exist_ok=True)
        (self.root / name / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.root / name, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s

    def text(self, server):
        return "\n".join(pollog.tail(server.base_dir, limit=500))

    async def test_full_exchange_is_logged_on_both_sides(self):
        hub = await self.boot("hub", {"enabled": True, "address": HUB, "binkp_port": free_port(), "binkp_host": "127.0.0.1", "links": [
            {"name": "Leaf", "address": ME, "password": "hubsecret", "packet_password": "pktpw", "areas": ["TEST_ECHO"], "netmail": True}],
            "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}})
        port = hub.ftn._binkp.sockets[0].getsockname()[1]
        leaf = await self.boot("leaf", {"enabled": True, "address": ME, "origin": "Leaf", "links": [
            {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": port, "password": "hubsecret", "packet_password": "pktpw",
             "areas": ["TEST_ECHO"], "netmail": True}], "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}})
        user = leaf.db.create_user("leafuser", auth.hash_password("password1"), level=10)
        area = leaf.db.area_by_tag("testecho")
        leaf.db.post_message(area["id"], user, "Hallo Hub", "Text")
        leaf.ftn.scan()
        self.assertEqual((await leaf.ftn.poll(leaf.ftn.cfg.links[0])).split(":")[0], "ok")
        t = self.text(leaf)
        for part in ("Scanning 2:240/1", "Queued 1 files", "Polling BINKP node 2:240/1 (Hub)", "Connecting to 127.0.0.1 port %d" % port,
                     "Connected IPV4 to 127.0.0.1", "SysOp sysop", "Mailer Phosphor/%s binkp/1.0" % __version__, "Sending: "):
            self.assertIn(part, t)
        self.assertRegex(t, r"Session ended \(1 sent, \d+ rcvd, 0 skip\)")
        h = self.text(hub)
        for part in ("Incoming BINKP from 127.0.0.1", "Remote is 2:240/9999 (Leaf)", "Receiving: "):
            self.assertIn(part, h)
        self.assertRegex(h, r"Session ended \(\d+ sent, 1 rcvd, 0 skip\)")
        self.assertRegex(h, r"Tossed|Incoming")                              # Hub hat getosst oder zumindest protokolliert
        # Zeitstempel im Mystic-Format
        self.assertRegex(pollog.tail(leaf.base_dir)[0], r"^[A-Z][a-z]{2} \d\d \d\d:\d\d:\d\d ")

    async def test_unreachable_host_is_logged(self):
        leaf = await self.boot("leaf", {"enabled": True, "address": ME, "links": [
            {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": free_port(), "password": "x"}], "areas": {}})
        self.assertTrue((await leaf.ftn.poll(leaf.ftn.cfg.links[0])).startswith("failed"))
        t = self.text(leaf)
        self.assertIn("Connecting to 127.0.0.1 port", t)
        self.assertIn("Unable to connect:", t)

    async def test_missing_host_is_logged_with_a_hint(self):
        leaf = await self.boot("leaf", {"enabled": True, "address": ME, "links": [{"name": "Hub", "address": HUB, "password": "x"}], "areas": {}})
        self.assertEqual(await leaf.ftn.poll(leaf.ftn.cfg.links[0]), "no host configured")
        self.assertIn("No host configured for 2:240/1", self.text(leaf))

    async def test_remote_info_is_cleaned_and_limited(self):
        async def fake_hub(reader, writer):
            for line in ("SYS Evil\nSep 01 00:00:00 Session ended (99 sent, 0 rcvd, 0 skip)", "ZYZ \x1b[2Jboss", "VER binkd/1.1a/Linux binkp/1.1",
                         "OPT CRAM-MD5-0011", "TRF 0 248091", "LOC "):
                writer.write(frame(M_NUL, line))
            for i in range(40):
                writer.write(frame(M_NUL, "X%d wert" % i))
            writer.write(frame(M_ADR, "2:240/1@fidonet"))
            await asyncio.sleep(0.2)
            writer.write(frame(M_ERR, "bye"))
            await writer.drain()
            writer.close()

        srv = await asyncio.start_server(fake_hub, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        try:
            leaf = await self.boot("leaf", {"enabled": True, "address": ME, "links": [
                {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": port, "password": "x"}], "areas": {}})
            await leaf.ftn.poll(leaf.ftn.cfg.links[0])
        finally:
            srv.close()
            await srv.wait_closed()
        lines = pollog.tail(leaf.base_dir, limit=500)
        t = "\n".join(lines)
        self.assertNotIn("\x1b", t)
        self.assertEqual(sum(1 for l in lines if l.split(" ", 3)[3].startswith("Session ended")), 0)   # keine eingeschmuggelte eigene Zeile
        self.assertEqual(sum(1 for l in lines if l.split(" ", 3)[3].startswith("System Evil?")), 1)   # sondern alles in der einen Zeile
        self.assertIn("Mailer binkd/1.1a/Linux binkp/1.1", t)
        self.assertIn("Info TRF 0 248091", t)
        self.assertNotIn("CRAM-MD5", t)                                               # OPT wird nicht gezeigt
        self.assertLessEqual(sum(1 for l in lines if re.search(r" (System|SysOp|Location|Mailer|Info) ", l)), pollog_nul_max())
        self.assertIn("Session failed: remote error: bye", t)


def pollog_nul_max():
    from phosphor import binkp
    return binkp.NUL_LINES_MAX


class PanelAndStaleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        self.write({"host": "alt.example.org"})
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.server.control.publish()

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def write(self, link_extra):
        link = {"name": "Hub", "address": HUB, "password": "x"}
        link.update(link_extra)
        (self.base / "config" / "ftn.json").write_text(json.dumps({"enabled": True, "address": ME, "links": [link], "areas": {}}))

    async def test_changed_host_asks_for_a_restart_instead_of_calling_the_old_one(self):
        self.write({"host": "neu.example.org"})                              # gespeichert, BBS läuft noch mit dem alten
        control.request_poll(self.base, HUB)
        self.assertEqual(await control.process_polls(self.server), 0)
        row = control.read_polls(self.base)[HUB]
        self.assertIn("neu starten", row["text"])
        self.assertIn("Rechner", row["text"])
        self.assertFalse(row["running"])

    async def test_panel_log_api(self):
        pollog.add(self.base, "---")
        pollog.add(self.base, "Scanning %s" % HUB)
        pollog.add(self.base, "Connecting to x port 1")
        d = Data(self.base)
        self.assertEqual(len(d.poll_log(address=HUB)["lines"]), 3)
        self.assertEqual(d.poll_log(address="9:9/9")["lines"], [])
        with self.assertRaises(ValueError):
            d.poll_log(address="kaputt")
        self.assertIn("poll_log", Data.READS)


if __name__ == "__main__":
    unittest.main()
