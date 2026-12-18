"""Origin-Zeile je Echo (0.40.0)."""
import json
import tempfile
import unittest
from pathlib import Path

from phosphor import ftn
from phosphor.ftn import FtnConfig, origin_text
from test_phase8 import A, HubBase, hub_config


class OriginTests(unittest.TestCase):
    def load(self, **areas):
        data = hub_config(False)
        data["areas"] = areas or data["areas"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ftn.json"
            p.write_text(json.dumps(data))
            return FtnConfig.load(p)

    def test_echo_origin_beats_network_beats_bbs_name(self):
        c = self.load(RETRO={"area": "retro", "origin": "Retro Ecke"}, PLAIN={"area": "plain"})
        self.assertEqual(origin_text(c, "Meine BBS", "RETRO"), "Retro Ecke")
        self.assertEqual(origin_text(c, "Meine BBS", "retro"), "Retro Ecke")           # Echotag ohne Rücksicht auf Groß/Klein
        self.assertEqual(origin_text(c, "Meine BBS", "PLAIN"), "Hub BBS")               # der des Netzes
        c.origin = ""
        self.assertEqual(origin_text(c, "Meine BBS", "PLAIN"), "Meine BBS")             # sonst der BBS-Name
        self.assertEqual(origin_text(c, "Meine BBS"), "Meine BBS")

    def test_long_echo_origin_is_cut_for_the_ftn_line(self):
        c = self.load(LONG={"area": "long", "origin": "x" * 100})
        self.assertEqual(len(origin_text(c, "B", "LONG")), 56)


class ExportTests(HubBase):
    """Ein lokaler Beitrag wird als Paket ausgeliefert; die Origin-Zeile steht wirklich so im Paket."""

    def raw(self, addr):
        link = self.mgr.link_for(ftn.Addr.parse(addr))
        return b"".join(f.read_bytes() for f in self.mgr.outbound_files(link))

    async def test_origin_line_in_the_packet(self):
        self.mgr.cfg.areas["TEST_ECHO"]["origin"] = "Retro Ecke"
        area = self.db.area_by_tag("testecho")
        self.db.post_message(area["id"], self.alice, "Mit eigener Origin", "hallo")
        self.assertEqual(self.mgr.scan(), 1)
        raw = self.raw(A)
        self.assertIn(b" * Origin: Retro Ecke (2:240/9999)", raw)
        self.assertNotIn(b"Hub BBS", raw)

    async def test_origin_of_the_network_when_the_echo_has_none(self):
        area = self.db.area_by_tag("testecho")
        self.db.post_message(area["id"], self.alice, "Ohne eigene Origin", "hallo")
        self.assertEqual(self.mgr.scan(), 1)
        self.assertIn(b" * Origin: Hub BBS (2:240/9999)", self.raw(A))


if __name__ == "__main__":
    unittest.main()
