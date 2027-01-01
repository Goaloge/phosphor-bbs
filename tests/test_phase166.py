"""Phase 166: Netz-Adressen im Nachrichtenmenü."""
import re
import sys
import unittest
from types import SimpleNamespace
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

class GroupTableTests(unittest.TestCase):
    def test_group_names_are_not_areas(self):
        from phosphor import ftn
        mgr = mock.MagicMock()
        mgr.cfg.links = [1]
        mgr._fresh_lists = set()
        mgr._auto_desc = {"m": {}, "f": {}}
        mgr._auto = {}
        for name in ("_FULL_LIST", "_HPT_ROW", "_BBBS_ROW", "_DESC_LINE", "_LIST_ROW", "_MBSE_HEAD", "_MBSE_ROW"):
            setattr(mgr, name, getattr(ftn.FtnManager, name))
        msg = SimpleNamespace(frm="Filemgr", body=[
            "The following is a list of available fileecho groups:", "Group                Description",
            "-------------------- -----------", "AGORANET             Agoranet", "-------------------- -----------",
            "Total: 1 group", " The following is a list of all file areas", "---- ------------", "Con  File tic                  Description", "---- ------------",
            " R   AGN_GAME                  AGN: InterBBS Games", "-------------", "5 Available areas."])
        ftn.FtnManager._learn_list(mgr, msg)
        self.assertEqual([c.args[1] for c in mgr.learn_descriptions.call_args_list], ["AGN_GAME"])

class TicHandOverTests(unittest.TestCase):
    def test_tic_of_another_network_moves_with_its_file(self):
        import tempfile
        from phosphor.tic import TicHandler

        def manager(root, name, link):
            inbound = root / name
            inbound.mkdir()
            m = mock.MagicMock(inbound=inbound)
            m.link_for.side_effect = lambda a, link=link: True if str(a).startswith(link) else None
            return m

        with tempfile.TemporaryDirectory() as tmp:
            one, two = manager(Path(tmp), "one", "64:500/0"), manager(Path(tmp), "two", "12:316/0")
            (one.inbound / "a.zip").write_bytes(b"x")
            (one.inbound / "a.tic").write_text("Area X\r\nFile a.zip\r\nCrc 8CDC1683\r\nFrom 12:316/0\r\n")
            handler = TicHandler.__new__(TicHandler)
            handler.mgr = one
            handler.hand_over(one.inbound / "a.tic", [one, two])
            self.assertEqual(sorted(p.name for p in two.inbound.iterdir()), ["a.tic", "a.zip"])
            self.assertEqual(list(one.inbound.iterdir()), [])

class TossOfOneNetworkTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_sub_network_sorts_across_all_networks(self):
        import asyncio
        from phosphor import ftn
        sub, top = mock.MagicMock(), mock.MagicMock()
        sub._lock, sub.root, sub.nets = asyncio.Lock(), top, []
        sub._toss = mock.AsyncMock(return_value={})
        await ftn.FtnManager.toss(sub)
        top._sort_tics.assert_called_once()

class NamedNodelistTests(unittest.TestCase):
    def test_network_nodelist_is_recognised_by_content(self):
        import io, tempfile, zipfile
        from phosphor.nodelist import crc16
        from phosphor.tic import TicHandler
        body = b"Zone,64,Net,Ort,Sysop,-Unpublished-,300\r\n,1,Box,Ort,Wer,-Unpublished-,300\r\n"
        raw = b";A CNET Nodelist for Friday, January 1, 2027 -- Day number 001 : %05d\r\n" % crc16(body) + body
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "nl").mkdir()
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, "w") as z:
                z.writestr("CNET.001", raw)
            (root / "stored").write_bytes(packed.getvalue())
            for zone, expected in ((21, []), (64, ["nodelist.001"])):       # fremde Zone: nicht übernehmen
                handler = TicHandler.__new__(TicHandler)
                handler.mgr = mock.MagicMock(nodelist_dir=root / "nl")
                handler.mgr.cfg.address.zone = zone
                res = {"nodelist": 0}
                handler._feed_nodelist("CNET.z01", root / "stored", res)
                self.assertEqual([p.name for p in (root / "nl").iterdir()], expected)

class NodelistPagingTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_hits_page_by_page_and_q_stops(self):
        from phosphor import ftn
        nodes = [SimpleNamespace(address="21:1/%d" % i, name="n", sysop="s", location="l", phone="-", flags=[], kind="") for i in range(20)]
        for key, expected in (("ENTER", 20), ("q", 6)):
            s = mock.MagicMock()
            s.term.height = 24
            s.term.send, s.term.read_key = mock.AsyncMock(), mock.AsyncMock(return_value=key)
            s.say, s.pause = mock.AsyncMock(), mock.AsyncMock()
            await ftn._show_nodes(s, nodes)
            self.assertEqual(sum("21:1/" in str(c) for c in s.term.send.call_args_list), expected)

class NodelistHelpWidthTests(unittest.TestCase):
    def test_help_fits_80_columns(self):
        import json
        base = Path(__file__).resolve().parent.parent / "phosphor/themes/default/lang"
        for lang in ("de", "en"):
            for row in json.loads((base / (lang + ".json")).read_text(encoding="utf-8"))["nodelist.help"].split("\n"):
                self.assertLess(len(re.sub(r"\|\d\d", "", row)), 80, row)

class TextGroupTests(unittest.TestCase):
    def test_every_text_group_has_a_name_and_the_list_is_complete(self):
        import json
        from phosphor.gui_texts import GROUPS
        base = Path(__file__).resolve().parent.parent / "phosphor"
        keys = json.loads((base / "themes/default/lang/de.json").read_text(encoding="utf-8"))
        self.assertEqual({k.split(".")[0] for k in keys} - set(GROUPS), set())
        self.assertNotIn("rows.slice(0, 300)", (base / "gui_static/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
