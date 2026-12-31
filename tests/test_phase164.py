"""Phase 164: jedes Netz hat seinen eigenen Schalter."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phosphor.ftn import FtnConfig


def link(address, tag):
    return {"name": "Hub", "address": address, "host": "hub.example.org", "areas": [tag]}


def load(main_on, net_on=None):
    net = {"name": "zwei", "address": "3:1/2", "links": [link("3:1/1", "ZWEI")]}
    if net_on is not None:
        net["enabled"] = net_on
    data = {"enabled": main_on, "address": "2:1/2", "links": [link("2:1/1", "EINS")], "networks": [net]}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "ftn.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return FtnConfig.load(path)


class NetworkSwitchTests(unittest.TestCase):
    def test_first_network_off_leaves_the_other_one_on(self):
        cfg = load(False, True)
        self.assertEqual((cfg.enabled, cfg.links, cfg.paused), (False, [], {"EINS"}))
        self.assertTrue(cfg.networks[0].enabled)
        self.assertEqual(len(cfg.networks[0].links), 1)
        self.assertTrue(cfg.any_enabled())

    def test_one_more_network_off(self):
        cfg = load(True, False)
        self.assertEqual(len(cfg.links), 1)
        self.assertEqual((cfg.networks[0].links, cfg.networks[0].paused), ([], {"ZWEI"}))

    def test_old_file_without_own_switch(self):
        self.assertTrue(load(True).networks[0].enabled)
        self.assertFalse(load(False).any_enabled())


if __name__ == "__main__":
    unittest.main()
