"""Mehrere FidoNet-Netze gleichzeitig: getrennte Adressen, Ordner, Zuordnung von Echo- und Netmail, BinkP."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from phosphor import binkp, ftn
from phosphor.ftn import FtnConfig
from test_phase5a import Base
from test_phase8 import A, ME, PK, hub_config, echo_msg

FSX_ME, FSX_UP = "21:1/100", "21:1/1"


def config():
    cfg = hub_config(False)
    cfg["networks"] = [{"name": "fsxnet", "address": FSX_ME, "areas": {"FSX_GEN": {"area": "fsxgen"}},
                        "links": [{"name": "Uplink", "address": FSX_UP, "password": "fp", "packet_password": "fk",
                                   "areas": ["FSX_GEN"], "netmail": True}]}]
    return cfg


class ConfigTests(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ftn.json"
            p.write_text(json.dumps(data))
            return FtnConfig.load(p)

    def test_networks_are_read(self):
        c = self.load(config())
        self.assertEqual((c.networks[0].name, str(c.networks[0].address), c.networks[0].origin), ("fsxnet", FSX_ME, "Hub BBS"))

    def test_clashes_are_refused(self):
        for change in ({"name": "../x"}, {"address": "2:5/5"}, {"areas": {"TEST_ECHO": {}}}):
            data = config()
            data["networks"][0].update(change)
            with self.assertRaises(ValueError, msg=change):
                self.load(data)


class AreafixTests(unittest.TestCase):
    def test_request_is_queued_and_inactive_links_are_ignored(self):
        from test_gui_admin import make_instance
        from phosphor.db import Database
        from phosphor.gui_admin import Data
        with tempfile.TemporaryDirectory() as tmp:
            base = make_instance(tmp)
            cfg = config()
            link = cfg["networks"][0]["links"][0]
            link["uplink_password"] = "af"
            (base / "config").mkdir(exist_ok=True)
            path = base / "config" / "ftn.json"
            path.write_text(json.dumps(cfg))
            data = Data(base)
            data.write("areafix", {"address": FSX_UP, "add": ["fsx_gen"], "remove": ["old"], "query": "list"})
            db = Database(base / "data" / "bbs.db")
            row = db.pending_netmail()[0]
            db.close()
            self.assertEqual((row["to_name"], row["to_addr"], row["subject"], row["body"]),
                             ("AreaFix", FSX_UP, "af", "+FSX_GEN\n-OLD\n%LIST"))
            data.write("areafix", {"address": FSX_UP, "query": "unlinked", "robot": "FileFix"})
            db = Database(base / "data" / "bbs.db")
            row = db.pending_netmail()[-1]
            db.close()
            self.assertEqual((row["to_name"], row["body"]), ("FileFix", "%UNLINKED"))
            with self.assertRaises(ValueError):
                data.write("areafix", {"address": FSX_UP, "query": "list", "robot": "Hacker"})
            data.write("areafix", {"address": FSX_UP, "rescan_days": 2})
            db = Database(base / "data" / "bbs.db")
            row = db.pending_netmail()[-1]
            db.close()
            self.assertEqual((row["to_name"], row["body"]), ("AreaFix", "%RESCAN D=2"))
            for bad in (0, 400, -1):
                if bad == 0:
                    continue
                with self.assertRaises(ValueError):
                    data.write("areafix", {"address": FSX_UP, "rescan_days": bad})
            with self.assertRaises(ValueError):                 # FileFix kennt keinen Rückblick
                data.write("areafix", {"address": FSX_UP, "rescan_days": 3, "robot": "FileFix"})
            for query, body in (("all", "%ALL"), ("-all", "%-ALL"), ("pause", "%PAUSE")):
                data.write("areafix", {"address": FSX_UP, "query": query, "robot": "FileFix"})
                db = Database(base / "data" / "bbs.db")
                self.assertEqual(db.pending_netmail()[-1]["body"], body)
                db.close()
            data.write("areafix", {"address": FSX_UP, "resend": "fsxnet.zip", "robot": "FileFix"})
            db = Database(base / "data" / "bbs.db")
            self.assertEqual(db.pending_netmail()[-1]["body"], "%RESEND fsxnet.zip")
            db.close()
            for bad in ({"query": "pause"}, {"resend": "a.zip"}, {"resend": "a b", "robot": "FileFix"}):
                with self.assertRaises(ValueError):
                    data.write("areafix", dict(bad, address=FSX_UP))
            link["active"] = False
            path.write_text(json.dumps(cfg))
            loaded = FtnConfig.load(path)
            self.assertEqual((loaded.networks[0].links, loaded.networks[0].paused), ([], {"FSX_GEN"}))
            with self.assertRaises(ValueError):
                data.write("areafix", {"address": FSX_UP, "add": ["X"]})


class MultiNetTests(Base):
    def prepare(self):
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "ftn.json").write_text(json.dumps(config()))

    @property
    def mgr(self):
        return self.server.ftn

    def packets(self, mgr, address):
        link = mgr.link_for(ftn.Addr.parse(address))
        return [(str(f_orig), m) for f in mgr.outbound_files(link)
                for f_orig, _d, _p, msgs in [ftn.read_packet(f.read_bytes())] for m in msgs]

    async def test_each_network_sends_only_its_own_mail_with_its_own_address(self):
        sub = self.mgr.nets[0]
        for tag, subject in (("testecho", "nach fido"), ("fsxgen", "nach fsx")):
            self.db.post_message(self.db.area_by_tag(tag)["id"], self.alice, subject, "text")
        self.db.add_netmail_out(self.alice, "Jemand", FSX_UP, "netz", "hallo")
        self.assertEqual(self.mgr.scan(), 3)
        fido = self.packets(self.mgr, A)
        fsx = self.packets(sub, FSX_UP)
        self.assertEqual([(o, m.subject) for o, m in fido], [(ME, "nach fido")])
        self.assertEqual(sorted((o, m.subject) for o, m in fsx), [(FSX_ME, "nach fsx"), (FSX_ME, "netz")])
        self.assertEqual(self.mgr.scan(), 0)

    async def test_incoming_packet_is_tossed_by_its_network(self):
        sub = self.mgr.nets[0]
        msg = echo_msg(FSX_UP, area="FSX_GEN", subject="von fsx")
        msg = (msg[0], ftn.Addr.parse(FSX_ME)) + msg[2:]
        pkt = ftn.write_packet(ftn.Addr.parse(FSX_UP), ftn.Addr.parse(FSX_ME), "fk", [msg])
        (sub.inbound / "a.pkt").write_bytes(pkt)
        self.assertEqual((await self.mgr.toss())["echo"], 1)
        area = self.db.area_by_tag("fsxgen")
        self.assertEqual([self.db.get_message(i)["subject"] for i in self.db.message_ids(area["id"])], ["von fsx"])

    async def test_one_binkp_port_serves_both_networks(self):
        sub = self.mgr.nets[0]
        server = await binkp.start_server(self.mgr)          # Port 0: freier Port
        port = server.sockets[0].getsockname()[1]
        self.db.post_message(self.db.area_by_tag("fsxgen")["id"], self.alice, "abholen", "text")
        self.mgr.scan()
        remote = self.mgr.link_for(ftn.Addr.parse(A)).__class__(name="wir", address=ftn.Addr.parse(FSX_ME), password="fp",
                                                               host="127.0.0.1", port=port)
        got = Path(self.tmp.name) / "uplink"
        got.mkdir()

        class Uplink:                                        # die Gegenstelle, die bei uns anruft
            server = self.server
            cfg = FtnConfig(address=ftn.Addr.parse(FSX_UP))
            inbound = got

            def endpoint(self, link):
                return ("127.0.0.1", port)

            def outbound_files(self, link):
                return []
        result = await binkp.call(Uplink(), remote)
        self.assertEqual(len(result.received), 1)
        for _ in range(100):                                 # der Server löscht erst nach seinem Sitzungsende
            if not sub.outbound_files(sub.cfg.links[0]):
                break
            await asyncio.sleep(0.05)
        self.assertEqual(sub.outbound_files(sub.cfg.links[0]), [])
        server.close()


if __name__ == "__main__":
    unittest.main()
