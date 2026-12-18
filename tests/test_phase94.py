"""BinkP gegen einen Hub mit großem Rückstau (0.45.1): zu große Datei überspringen ohne Abbruch, ein Anruf je Hub, Rahmenverlauf bei Fehlern."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import binkp, ftn, pollog
from phosphor.config import Config
from phosphor.server import BBSServer

HUB, ME = "2:240/1", "2:240/9999"
M_NUL, M_ADR, M_PWD, M_FIL, M_OK, M_EOB, M_GOT, M_ERR, M_BSY, M_GET, M_SKIP = range(11)


def cmd(c, text=""):
    d = bytes([c]) + text.encode()
    return struct.pack(">H", 0x8000 | len(d)) + d


def data(chunk):
    return struct.pack(">H", len(chunk)) + chunk


async def read_one(r):
    hdr = await r.readexactly(2)
    n = ((hdr[0] & 0x7F) << 8) | hdr[1]
    body = await r.readexactly(n) if n else b""
    return bool(hdr[0] & 0x80), body


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.servers = []
        self.fakes = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        for f in self.fakes:
            f.close()
            await f.wait_closed()
        self.tmp.cleanup()

    async def boot(self, name, links, extra=None):
        cfg = {"enabled": True, "address": ME, "links": links, "areas": {}}
        cfg.update(extra or {})
        (self.root / name / "config").mkdir(parents=True, exist_ok=True)
        (self.root / name / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.root / name, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s

    def text(self, server):
        return "\n".join(pollog.tail(server.base_dir, limit=500))

    async def fake_hub(self, script):
        """Ein Hub, der anmeldet (ohne Passwort-Prüfung) und danach `script(reader, writer, state)` abspielt."""
        state = {"seen": [], "active": 0, "max_active": 0}

        async def handle(r, w):
            state["active"] += 1
            state["max_active"] = max(state["max_active"], state["active"])
            try:
                for line in ("SYS Fake", "ZYZ boss", "VER Mystic/1.12A43 binkp/1.0"):
                    w.write(cmd(M_NUL, line))
                w.write(cmd(M_ADR, HUB))
                while True:                                    # bis zum Passwort des Anrufers
                    is_cmd, body = await read_one(r)
                    state["seen"].append((is_cmd, body[:1]))
                    if is_cmd and body[0] == M_PWD:
                        break
                w.write(cmd(M_OK, "non-secure"))
                await w.drain()
                await script(r, w, state)
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                state["active"] -= 1
                w.close()

        srv = await asyncio.start_server(handle, "127.0.0.1", 0)
        self.fakes.append(srv)
        return srv.sockets[0].getsockname()[1], state


def link(port, addr=HUB):
    return {"name": "Hub", "address": addr, "host": "127.0.0.1", "port": port, "password": "x"}


class OversizeTests(Base):
    async def test_file_over_the_limit_is_skipped_without_aborting(self):
        old = binkp.MAX_FILE
        binkp.MAX_FILE = 100_000
        self.addCleanup(setattr, binkp, "MAX_FILE", old)

        async def script(r, w, state):
            w.write(cmd(M_FIL, "huge.fr1 400000 1700000000 0"))
            for _ in range(6):                                  # Daten sind schon unterwegs, bevor M_SKIP ankommt
                w.write(data(b"x" * 4096))
            w.write(cmd(M_FIL, "small.txt 5 1700000000 0"))
            w.write(data(b"hello"))
            w.write(cmd(M_EOB))
            await w.drain()
            try:                                                # bis der Anrufer auflegt (sein M_EOB kommt vor den Antworten)
                while True:
                    is_cmd, body = await asyncio.wait_for(read_one(r), 1.0)
                    state["seen"].append((is_cmd, body[:1] + body[1:30]))
            except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                pass

        port, state = await self.fake_hub(script)
        leaf = await self.boot("leaf", [link(port)])
        result = await leaf.ftn.poll(leaf.ftn.cfg.links[0])
        self.assertTrue(result.startswith("ok"), result)
        t = self.text(leaf)
        self.assertIn("Skipping huge.fr1 (400,000 bytes)", t)
        self.assertIn("Receiving: small.txt (5 bytes)", t)
        self.assertRegex(t, r"Session ended \(0 sent, 1 rcvd, 0 skip\)")
        self.assertTrue(any(b[:1] == bytes([M_SKIP]) for _, b in state["seen"] if b))
        self.assertTrue(any(b[:1] == bytes([M_GOT]) for _, b in state["seen"] if b))

    async def test_file_is_skipped_when_the_disk_would_run_full(self):
        import shutil
        real = shutil.disk_usage
        shutil.disk_usage = lambda p: type("U", (), {"free": 1024})()
        self.addCleanup(setattr, shutil, "disk_usage", real)

        async def script(r, w, state):
            w.write(cmd(M_FIL, "bundle.mo0 5000 1700000000 0"))
            w.write(data(b"x" * 5000))
            w.write(cmd(M_EOB))
            await w.drain()
            try:
                while True:
                    await asyncio.wait_for(read_one(r), 1.0)
            except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                pass

        port, _ = await self.fake_hub(script)
        leaf = await self.boot("leaf", [link(port)])
        self.assertTrue((await leaf.ftn.poll(leaf.ftn.cfg.links[0])).startswith("ok"))
        self.assertIn("Skipping bundle.mo0 (5,000 bytes): not enough free disk space", self.text(leaf))

    async def test_empty_data_frame_is_harmless(self):
        async def script(r, w, state):
            w.write(data(b""))
            w.write(cmd(M_EOB))
            await w.drain()
            while True:
                is_cmd, body = await read_one(r)
                if is_cmd and body[0] == M_EOB:
                    break

        port, _ = await self.fake_hub(script)
        leaf = await self.boot("leaf", [link(port)])
        self.assertTrue((await leaf.ftn.poll(leaf.ftn.cfg.links[0])).startswith("ok"))


class FailureTraceTests(Base):
    async def test_cut_connection_logs_the_last_frames_without_secrets(self):
        async def script(r, w, state):
            w.write(cmd(M_FIL, "bundle.fr1 50000 1700000000 0"))
            w.write(struct.pack(">H", 20334) + b"x" * 27)         # mitten im Rahmen aufgelegt
            await w.drain()
            w.close()

        port, _ = await self.fake_hub(script)
        leaf = await self.boot("leaf", [dict(link(port), password="TOPSECRET")])
        self.assertTrue((await leaf.ftn.poll(leaf.ftn.cfg.links[0])).startswith("failed"))
        t = self.text(leaf)
        self.assertIn("Session failed:", t)
        self.assertIn("Last frames:", t)
        self.assertIn("<M_FIL bundle.fr1", t)
        self.assertIn(">M_PWD", t)
        self.assertNotIn("TOPSECRET", t)


class OneCallPerHubTests(Base):
    async def test_two_networks_on_one_hub_call_one_after_the_other(self):
        async def script(r, w, state):
            await asyncio.sleep(0.4)
            w.write(cmd(M_EOB))
            await w.drain()
            while True:
                is_cmd, body = await read_one(r)
                if is_cmd and body[0] == M_EOB:
                    break

        port, state = await self.fake_hub(script)
        leaf = await self.boot("leaf", [link(port)], {"networks": [
            {"name": "zweit", "address": "21:1/9999", "links": [link(port)], "areas": {}}]})
        links = [l for m in leaf.ftn.all() for l in m.cfg.links]
        results = await asyncio.gather(*(leaf.ftn.poll(l) for l in links))
        self.assertEqual(len(results), 2)
        self.assertEqual(state["max_active"], 1)                  # nie zwei Sitzungen gleichzeitig beim selben Hub
        self.assertIn("Waiting: another call to 127.0.0.1", "\n".join(
            pollog.tail(leaf.base_dir, limit=500) + pollog.tail(leaf.base_dir / "data" / "ftn" / "nets" / "zweit", limit=500)) + self.text(leaf))


if __name__ == "__main__":
    unittest.main()
