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
    s.server.config.netbox_show = True
    s.theme.screen.return_value = None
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

    def test_real_names_are_never_shortened(self):
        screens = Path(__file__).resolve().parent.parent / "phosphor/themes/default/screens"
        s = session([("BBSnet", "75:49/7", True, False), ("FidoNet", "2:240/8006", True, True), ("fsxNet", "21:4/120", True, False),
                     ("PiNet", "23:500/16", True, False)])
        s.user["real_name"] = "Maximiliane Musterfrau"
        for art in (None, (screens / "netbox.de.ans").read_text(encoding="utf-8")):
            s.theme.screen.return_value = art
            out = [visible(l) for l in netbox.lines(s, 76)]
            self.assertEqual({len(l) for l in out}, {76})
            self.assertIn("Maximiliane Musterfrau@2:240/8006", "".join(out))
            self.assertIn("Tester@23:500/16", "".join(out))

    def test_the_theme_picture_is_filled_and_keeps_its_shape(self):
        screens = Path(__file__).resolve().parent.parent / "phosphor/themes/default/screens"
        s = session([("Netz%d" % i, "%d:100/1" % i, True, False) for i in range(1, 6)])
        s.theme.screen.return_value = (screens / "netbox.de.ans").read_text(encoding="utf-8")
        out = [visible(l) for l in netbox.lines(s, 76)]
        self.assertEqual({len(l) for l in out}, {76})
        self.assertEqual(len(out), 5)                            # Rahmen, drei Zeilen, Rahmen
        self.assertIn("Netz4", out[1])                           # zweite Spalte, erste Zeile
        self.assertIn("Tester@1:100/1", out[1])
        self.assertNotIn("|X", "".join(out))

    def test_every_line_sets_its_own_colours(self):
        from phosphor import ansiart
        screens = Path(__file__).resolve().parent.parent / "phosphor/themes/default/screens"
        s = session([("Netz%d" % i, "%d:100/1" % i, True, False) for i in range(1, 8)])
        s.theme.screen.return_value = (screens / "netbox.de.ans").read_text(encoding="utf-8")
        for line in netbox.lines(s, 76):                        # wie im Menü: jede Zeile einzeln gesendet
            row = ansiart.parse("|07" + line)["rows"][0]
            border = {f for c, f in zip(row["c"], row["f"]) if c in "│└┘┌┐─"}
            self.assertEqual(border, {"9"}, visible(line))

    def test_sysop_and_caller_can_switch_it_off(self):
        s = session([("Netz", "1:1/1", True, False)])
        s.user["netbox"] = "off"
        self.assertEqual(netbox.lines(s, 76), [])
        s.user["netbox"] = ""
        s.server.config.netbox_show = False
        self.assertEqual(netbox.lines(s, 76), [])

class GalleryColourTests(unittest.TestCase):
    def test_a_colour_running_over_several_lines_stays(self):
        from phosphor import ansiart, gallery
        for row in gallery.lines(b"\x1b[1;31mAAA\r\nBBB\r\nCCC\r\n")[:3]:
            cells = ansiart.parse("|07" + row)["rows"][0]
            self.assertEqual({f for c, f in zip(cells["c"], cells["f"]) if c.strip()}, {"c"}, row)


if __name__ == "__main__":
    unittest.main()
