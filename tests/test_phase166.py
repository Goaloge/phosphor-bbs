"""Phase 166: Netz-Adressen im Nachrichtenmenü."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import netbox


def session(nets):
    managers = []
    for title, address, on, real in nets:
        m = mock.MagicMock()
        m.cfg.title, m.cfg.address, m.cfg.enabled, m.cfg.real_names = title, address, on, real
        managers.append(m)
    s = mock.MagicMock()
    s.server.ftn.all.return_value = managers
    s.user = {"handle": "Tester", "real_name": "Erika Muster"}
    s.t = lambda key, **kw: "Netz-Adressen"
    return s


def visible(line):
    return re.sub(r"\|\d\d", "", line)


class NetboxTests(unittest.TestCase):
    def test_name_and_address_per_enabled_network(self):
        s = session([("BBSnet", "75:49/7", True, False), ("Aus", "1:1/1", False, False), ("FidoNet", "2:240/8006", True, True)])
        self.assertEqual(netbox.entries(s), [("BBSnet", "Tester@75:49/7"), ("FidoNet", "Erika Muster@2:240/8006")])

    def test_lines_have_one_width(self):
        s = session([("Netz%d" % i, "%d:100/1" % i, True, False) for i in range(1, 10)])
        for width in (76, 60, 40):
            out = netbox.lines(s, width)
            self.assertEqual({len(visible(l)) for l in out}, {width})
            self.assertIn("Tester@9:100/1", visible("".join(out)))
        self.assertEqual(len(netbox.lines(s, 76)), 7)           # zweispaltig
        self.assertEqual(netbox.lines(session([]), 76), [])

    def test_long_names_keep_the_address(self):
        self.assertEqual(netbox.shorten("Erika Muster@2:240/8006", 22), "E. Muster@2:240/8006")
        self.assertEqual(netbox.shorten("Langerhandlename@314:413/92", 20), "Langerhan@314:413/92")


if __name__ == "__main__":
    unittest.main()
