"""Abrufen aus der Oberfläche (0.43.0): Anfrage, Ausführung in der laufenden BBS, gespeichertes Ergebnis."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, control
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.server import BBSServer

M_ADR, M_ERR = 1, 7


def frame(cmd, text=""):
    data = bytes([cmd]) + text.encode()
    return struct.pack(">H", 0x8000 | len(data)) + data


def link(address="21:1/1", host="127.0.0.1", port=24554):
    return {"name": "Hub", "address": address, "host": host, "port": port, "password": "x"}


def write_ftn(base: Path, **extra):
    d = {"enabled": True, "address": "21:1/100", "origin": "T", "links": [link()], "areas": {}}
    d.update(extra)
    (base / "config").mkdir(parents=True, exist_ok=True)
    (base / "config" / "ftn.json").write_text(json.dumps(d))


def fake_online(base: Path, running=True):
    (base / "data").mkdir(parents=True, exist_ok=True)
    control._write(control.online_path(base), json.dumps({"pid": 0, "updated": time.time() if running else 1.0, "nodes": []}))


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_remember_and_read(self):
        control.remember_poll(self.base, "21:1/1", "ok: sent 1, received 2")
        control.remember_poll(self.base, "2:240/1", "failed: x", now=100.0)
        got = control.read_polls(self.base)
        self.assertEqual(got["21:1/1"]["text"], "ok: sent 1, received 2")
        self.assertFalse(got["21:1/1"]["running"])
        self.assertEqual(got["2:240/1"]["time"], 100.0)

    def test_running_flag_expires(self):
        control.remember_poll(self.base, "21:1/1", "läuft …", running=True, now=1000.0)
        self.assertTrue(control.read_polls(self.base, now=1010.0)["21:1/1"]["running"])
        self.assertFalse(control.read_polls(self.base, now=1000.0 + control.POLL_RUNNING_MAX + 5)["21:1/1"]["running"])

    def test_garbage_is_ignored(self):
        p = control.last_poll_path(self.base)
        p.parent.mkdir(parents=True)
        for text in ("{kaputt", "[1,2]", json.dumps({"a": 5, "b": {"time": "x"}})):
            p.write_text(text)
            try:
                self.assertIsInstance(control.read_polls(self.base), dict)
            except (TypeError, ValueError):
                self.fail("kaputte Datei darf die Oberfläche nicht stören: %r" % text)

    def test_request_needs_a_running_bbs_and_a_valid_address(self):
        with self.assertRaises(ValueError) as cm:
            control.request_poll(self.base, "21:1/1")
        self.assertIn("läuft nicht", str(cm.exception))
        fake_online(self.base)
        for bad in ("", "abc", "21:1", "1:2/3; rm"):
            with self.assertRaises(ValueError, msg=bad):
                control.request_poll(self.base, bad)
        self.assertIn("angefordert", control.request_poll(self.base, "21:1/1@fsxnet"))
        files = list(control.control_dir(self.base).glob("poll-*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_text())["address"], "21:1/1")        # ohne Domain, normiert

    def test_second_request_while_running_is_refused(self):
        fake_online(self.base)
        control.request_poll(self.base, "21:1/1")
        with self.assertRaises(ValueError) as cm:
            control.request_poll(self.base, "21:1/1")
        self.assertIn("läuft gerade", str(cm.exception))


class PanelApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "inst"
        Config(sysop_name="Chef").save(self.base / "config" / "bbs.json")
        db = Database(self.base / "data" / "bbs.db")
        db.create_user("Chef", auth.hash_password("geheim1234"), level=255)
        db.close()
        self.d = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, **kw):
        with self.assertRaises(ValueError) as cm:
            self.d.poll_now(**kw)
        return str(cm.exception)

    def test_refusals_are_explained(self):
        write_ftn(self.base, enabled=False)
        self.assertIn("Kein Netz ist eingeschaltet", self.err(address="21:1/1"))
        write_ftn(self.base)
        self.assertIn("nicht gespeichert", self.err(address="9:9/9"))
        write_ftn(self.base, links=[dict(link(), host="")])
        self.assertIn("kein Rechner", self.err(address="21:1/1"))
        write_ftn(self.base)
        self.assertIn("läuft nicht", self.err(address="21:1/1"))               # BBS nicht gestartet

    def test_request_is_written_and_state_is_readable(self):
        write_ftn(self.base)
        fake_online(self.base)
        self.assertTrue(self.d.poll_now(address="21:1/1")["ok"])
        state = self.d.poll_state()
        self.assertTrue(state["running"])
        self.assertTrue(state["links"]["21:1/1"]["running"])
        self.assertEqual(len(list(control.control_dir(self.base).glob("poll-*.json"))), 1)

    def test_names_are_registered(self):
        self.assertIn("poll_state", Data.READS)
        self.assertIn("poll_now", Data.WRITES)


class RunningBbsTests(unittest.IsolatedAsyncioTestCase):
    """Echt: Anfrage ablegen, die laufende BBS ruft einen nachgebauten Uplink an, das Ergebnis wird gespeichert."""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        self.server = None
        self.hub = None

    async def asyncTearDown(self):
        if self.hub:
            self.hub.close()
            await self.hub.wait_closed()
        if self.server:
            await self.server.stop()
            self.server.db.close()
        self.tmp.cleanup()

    async def start(self, hub_reply):
        calls = []

        async def fake_hub(reader, writer):
            calls.append(1)
            writer.write(frame(M_ADR, "21:1/1"))
            await writer.drain()
            await asyncio.sleep(0.2)
            writer.write(frame(M_ERR, hub_reply))
            await writer.drain()
            writer.close()

        self.hub = await asyncio.start_server(fake_hub, "127.0.0.1", 0)
        port = self.hub.sockets[0].getsockname()[1]
        write_ftn(self.base, links=[link(port=port)])
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.server.control.publish()
        return calls

    async def wait_done(self, address="21:1/1", seconds=10):
        for _ in range(int(seconds * 20)):
            row = control.read_polls(self.base).get(address)
            if row and not row["running"]:
                return row
            await asyncio.sleep(0.05)
        self.fail("Anruf wurde nicht fertig: %r" % control.read_polls(self.base))

    async def test_request_runs_in_the_bbs_and_the_result_is_kept(self):
        calls = await self.start("stop")
        control.request_poll(self.base, "21:1/1")
        self.assertTrue(control.read_polls(self.base)["21:1/1"]["running"])
        self.assertEqual(await control.process(self.server), 0)                 # kein Anrufer getrennt
        row = await self.wait_done()
        self.assertEqual(len(calls), 1)
        self.assertTrue(row["text"].startswith("failed:"), row)
        self.assertIn("stop", row["text"])
        self.assertEqual(list(control.control_dir(self.base).glob("poll-*.json")), [])     # Anfrage ist weg

    async def test_running_is_visible_while_the_call_is_on(self):
        await self.start("stop")
        control.request_poll(self.base, "21:1/1")
        await control.process(self.server)
        await asyncio.sleep(0.05)
        self.assertTrue(control.read_polls(self.base)["21:1/1"]["running"])
        await self.wait_done()

    async def test_unknown_link_is_reported(self):
        await self.start("stop")
        control.request_poll(self.base, "9:9/9")
        await control.process(self.server)
        row = control.read_polls(self.base)["9:9/9"]
        self.assertFalse(row["running"])
        self.assertIn("kennt die laufende BBS noch nicht", row["text"])

    async def test_old_requests_are_dropped(self):
        calls = await self.start("stop")
        control._write(control.control_dir(self.base) / "poll-0123456789abcdef.json",
                       json.dumps({"address": "21:1/1", "time": time.time() - 3600}))
        await control.process(self.server)
        await asyncio.sleep(0.5)
        self.assertEqual(calls, [])
        self.assertEqual(list(control.control_dir(self.base).glob("poll-*.json")), [])

    async def test_automatic_calls_are_recorded_too(self):
        await self.start("stop")
        await self.server.ftn.poll(self.server.ftn.cfg.links[0])
        row = control.read_polls(self.base)["21:1/1"]
        self.assertFalse(row["running"])
        self.assertTrue(row["text"].startswith("failed:"))


if __name__ == "__main__":
    unittest.main()
