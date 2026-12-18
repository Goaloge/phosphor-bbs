"""Domain je Netz (0.42.0): Konfiguration, Prüfung der Eingabe und die Adresse in der BinkP-Anmeldung."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import struct
import tempfile
import unittest
from pathlib import Path

from phosphor import binkp, ftn
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase5a import free_port

M_NUL, M_ADR, M_PWD, M_ERR = 0, 1, 2, 7


def frame(cmd, text=""):
    data = bytes([cmd]) + text.encode()
    return struct.pack(">H", 0x8000 | len(data)) + data


async def read_cmds(reader, until, limit=8):
    """Befehlsrahmen lesen, bis `until` kommt; ergibt eine Liste (Befehl, Text)."""
    out = []
    for _ in range(limit):
        hdr = await asyncio.wait_for(reader.readexactly(2), 5)
        data = await asyncio.wait_for(reader.readexactly(((hdr[0] & 0x7F) << 8) | hdr[1]), 5)
        if hdr[0] & 0x80 and data:
            out.append((data[0], data[1:].decode()))
            if data[0] == until:
                break
    return out


def cfg_dict(**extra):
    d = {"enabled": True, "address": "2:240/9999", "origin": "Test", "links": [], "areas": {}}
    d.update(extra)
    return d


class DomainConfigTests(unittest.TestCase):
    def test_default_is_no_domain(self):
        c = ftn.FtnConfig._from_data(cfg_dict())
        self.assertEqual((c.domain, c.adr()), ("", "2:240/9999"))

    def test_domain_is_cleaned_and_used(self):
        c = ftn.FtnConfig._from_data(cfg_dict(domain=" @FsxNet "))
        self.assertEqual((c.domain, c.adr()), ("fsxnet", "2:240/9999@fsxnet"))

    def test_bad_domains_are_refused(self):
        for bad in ("a b", "x;rm", "-start", "ä", "x" * 40, "a/b"):
            with self.assertRaises(ValueError, msg=bad):
                ftn.FtnConfig._from_data(cfg_dict(domain=bad))

    def test_address_with_domain_is_still_parsed(self):
        a = ftn.Addr.parse("21:1/100@fsxnet")
        self.assertEqual(str(a), "21:1/100")

    def test_each_network_has_its_own_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ftn.json"
            p.write_text(json.dumps(cfg_dict(domain="fidonet", networks=[
                {"name": "fsxnet", "address": "21:1/100", "domain": "fsxnet", "links": [], "areas": {}},
                {"name": "andere", "address": "75:49/0", "links": [], "areas": {}}])))
            main = ftn.FtnConfig.load(p)
        self.assertEqual([c.adr() for c in [main] + main.networks],
                         ["2:240/9999@fidonet", "21:1/100@fsxnet", "75:49/0"])     # kein Erben vom Hauptnetz

    def test_bad_domain_in_a_network_is_refused_when_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ftn.json"
            p.write_text(json.dumps(cfg_dict(networks=[
                {"name": "x", "address": "21:1/100", "domain": "bad domain", "links": [], "areas": {}}])))
            with self.assertRaises(ValueError):
                ftn.FtnConfig.load(p)


class WireTests(unittest.IsolatedAsyncioTestCase):
    """Echte Verbindungen: was die BBS beim BinkP-Anmelden tatsächlich sendet."""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        self.port = free_port()
        self.server = None

    async def asyncTearDown(self):
        if self.server:
            await self.server.stop()
            self.server.db.close()
        self.tmp.cleanup()

    async def start(self, data):
        (self.base / "config" / "ftn.json").write_text(json.dumps(data))
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()

    async def test_answering_side_lists_all_networks_with_their_domains(self):
        await self.start(cfg_dict(binkp_port=self.port, binkp_host="127.0.0.1", domain="fidonet", networks=[
            {"name": "fsxnet", "address": "21:1/100", "domain": "fsxnet", "links": [], "areas": {}},
            {"name": "ohne", "address": "75:49/0", "links": [], "areas": {}}]))
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            cmds = await read_cmds(r, M_ADR)
        finally:
            w.close()
        self.assertEqual(dict(cmds)[M_ADR], "2:240/9999@fidonet 21:1/100@fsxnet 75:49/0")

    async def test_calling_side_sends_the_domain(self):
        hub = {}

        async def fake_hub(reader, writer):
            writer.write(frame(M_ADR, "21:1/1@fsxnet"))
            await writer.drain()
            cmds = await read_cmds(reader, M_PWD)
            hub["adr"] = dict(cmds).get(M_ADR)
            writer.write(frame(M_ERR, "stop"))
            await writer.drain()
            writer.close()

        srv = await asyncio.start_server(fake_hub, "127.0.0.1", 0)
        hport = srv.sockets[0].getsockname()[1]
        try:
            await self.start(cfg_dict(address="21:1/100", domain="fsxnet", links=[
                {"name": "H", "address": "21:1/1", "host": "127.0.0.1", "port": hport, "password": "x"}]))
            await self.server.ftn.poll(self.server.ftn.cfg.links[0])
        finally:
            srv.close()
            await srv.wait_closed()
        self.assertEqual(hub["adr"], "21:1/100@fsxnet")

    async def test_without_a_domain_nothing_changes(self):
        hub = {}

        async def fake_hub(reader, writer):
            writer.write(frame(M_ADR, "21:1/1"))
            await writer.drain()
            hub["adr"] = dict(await read_cmds(reader, M_PWD)).get(M_ADR)
            writer.write(frame(M_ERR, "stop"))
            await writer.drain()
            writer.close()

        srv = await asyncio.start_server(fake_hub, "127.0.0.1", 0)
        hport = srv.sockets[0].getsockname()[1]
        try:
            await self.start(cfg_dict(address="21:1/100", links=[
                {"name": "H", "address": "21:1/1", "host": "127.0.0.1", "port": hport, "password": "x"}]))
            await self.server.ftn.poll(self.server.ftn.cfg.links[0])
        finally:
            srv.close()
            await srv.wait_closed()
        self.assertEqual(hub["adr"], "21:1/100")


if __name__ == "__main__":
    unittest.main()
