"""Beschreibungen der Bretter und Dateibereiche kommen vom Hub: aus der Liste von AreaFix/FileFix und aus Areadesc im TIC (0.59.0)."""
import asyncio_quiet  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase102 import net, ME


class DescriptionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.servers = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    async def boot(self):
        entry = dict(net("retronet"), auto_boards=True, auto_files=True)
        cfg = {"enabled": True, "address": ME, "links": [], "areas": {}, "networks": [entry]}
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s, s.ftn.nets[0]

    def desc(self, s, table, tag):
        return s.db.conn.execute("SELECT description FROM %s WHERE tag=?" % table, (tag,)).fetchone()[0]

    async def test_a_list_reply_fills_in_the_default_descriptions(self):
        s, sub = await self.boot()
        link = sub.cfg.links[0]
        sub._auto_board(link, "RTN_ADM")
        tag = sub.cfg.areas["RTN_ADM"]["area"]
        self.assertEqual(self.desc(s, "msg_areas", tag), "%s echo RTN_ADM" % sub.name)
        msg = SimpleNamespace(frm="AreaFix", body=["Available areas:", "", "RTN_ADM      - RetroNet administration", "RTN_AMIGA    Commodore Amiga", "Zeilen ohne Namen", "OK"])
        sub._learn_list(msg)
        self.assertEqual(self.desc(s, "msg_areas", tag), "RetroNet administration")
        self.assertEqual(sub._auto_desc["m"]["RTN_AMIGA"], "Commodore Amiga")

    async def test_the_list_of_a_bbbs_hub_is_understood(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="BRoboCop", body=[
            " List of all echo areas available for node 80:49/1.0.", " + = Area already connected", "",
            '+MIN_ADMIN                      (618:500/1) "[MicroNet] Micronet', '                                Administration"',
            ' MIN_BBS                        (618:500/1) "[MicroNet] BBS Chat"',
            '+MIN_TEST                       (618:500/1) "[MicroNet] "Test" Message Area"']))
        self.assertEqual(sub._auto_desc["m"], {"MIN_ADMIN": "[MicroNet] Micronet Administration",
                         "MIN_BBS": "[MicroNet] BBS Chat", "MIN_TEST": '[MicroNet] "Test" Message Area'})
        self.assertEqual(sub._auto_desc["f"], {})

    async def test_echo_and_file_list_in_one_reply_stay_apart(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="BRoboCop 618:500/1", body=[
            " List of all echo areas available for node 80:49/1.0.",
            ' MIN_BBS   (618:500/1) "BBS Chat"',
            " List of all file areas available for node 80:49/1.0.",
            ' MIN_BBS   (618:500/1, 0kB) "BBS Dateien"']))
        self.assertEqual((sub._auto_desc["m"]["MIN_BBS"], sub._auto_desc["f"]["MIN_BBS"]), ("BBS Chat", "BBS Dateien"))

    async def test_the_list_of_an_hpt_hub_is_understood(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="Areafix", body=[
            "Available areas for 21:4/120", "fsxNet",
            '*S   FSX_ADS ........................ "Ads + ANSI Art"',
            '     FSX_CRY .......... "Cryptographics"',
            "'*' = area is active"]))
        sub._learn_list(SimpleNamespace(frm="Filefix", body=[
            "Available fileareas for 21:4/120", '*SR  FSX_ARTS ........... "ANSI Art"']))
        self.assertEqual(sub._auto_desc["m"], {"FSX_ADS": "Ads + ANSI Art", "FSX_CRY": "Cryptographics"})
        self.assertEqual(sub._auto_desc["f"], {"FSX_ARTS": "ANSI Art"})
        self.assertEqual(sub._auto["linked"], {"m": ["FSX_ADS"], "f": ["FSX_ARTS"]})

    async def test_a_list_is_read_even_when_it_is_a_dupe(self):
        s, sub = await self.boot()
        link = sub.cfg.links[0]
        msg = SimpleNamespace(frm="BRoboCop 80:49/0", to="Sysop", orig=link.address, dest=sub.cfg.address,
                              body=['MIN_BBS   (80:49/0) "BBS Chat"'])
        s.db.remember_msgid("schon-da")
        if not s.db.get_user_by_handle(s.config.sysop_name):
            s.db.create_user(s.config.sysop_name, "x", level=255)
        msg.msgid, msg.subject = "", "Your request"
        msg.__dict__.update(written=None, kludges=[])
        sub._created = lambda m: None
        res = {"dupes": 0, "bad": 0, "netmail": 0}
        sub._toss_netmail(link, msg, "schon-da", res)
        self.assertEqual((res["dupes"], res["netmail"], sub._auto_desc["m"]), (1, 1, {"MIN_BBS": "BBS Chat"}))

    async def test_a_full_list_replaces_the_old_one(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="FILEFIX", body=["Result: List of all areas:", "OLD_ONE   Alt", "KEPT   Bleibt"]))
        sub._fresh_lists = set()                                   # nächster Durchlauf
        sub._learn_list(SimpleNamespace(frm="FILEFIX", body=["Result: List of all areas:", "KEPT   Bleibt"]))
        sub._learn_list(SimpleNamespace(frm="FILEFIX", body=["Result: List of all areas:", "PART_TWO   Teil zwei"]))
        self.assertEqual(sorted(sub._auto_desc["f"]), ["KEPT", "PART_TWO"])
        sub._learn_list(SimpleNamespace(frm="FILEFIX", body=["List of all linked areas", "OTHER   Verbunden"]))
        self.assertIn("KEPT", sub._auto_desc["f"])

    async def test_a_new_board_gets_a_description_that_was_learned_before(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="AreaFix", body=["RTN_AMIGA   Commodore Amiga"]))
        sub._auto_board(sub.cfg.links[0], "RTN_AMIGA")
        self.assertEqual(self.desc(s, "msg_areas", sub.cfg.areas["RTN_AMIGA"]["area"]), "Commodore Amiga")

    async def test_a_description_written_by_hand_is_kept(self):
        s, sub = await self.boot()
        sub._auto_board(sub.cfg.links[0], "RTN_ADM")
        area = s.db.area_by_echotag("RTN_ADM")
        s.db.update_area("m", area["id"], description="Meine eigene Beschreibung")
        sub._learn_list(SimpleNamespace(frm="AreaFix", body=["RTN_ADM   Vom Hub"]))
        self.assertEqual(self.desc(s, "msg_areas", area["tag"]), "Meine eigene Beschreibung")

    async def test_file_area_description_comes_from_the_tic_and_from_the_file_list(self):
        s, sub = await self.boot()
        link = sub.cfg.links[0]
        local = sub.auto_file_area(link, "UTIL_WIN", "Windows utilities")
        self.assertEqual(self.desc(s, "file_areas", local), "Windows utilities")
        local2 = sub.auto_file_area(link, "GAMES")
        self.assertEqual(self.desc(s, "file_areas", local2), "%s file area GAMES" % sub.name)
        sub._learn_list(SimpleNamespace(frm="FileFix", body=["GAMES    Games and demos"]))
        self.assertEqual(self.desc(s, "file_areas", local2), "Games and demos")

    async def test_a_new_board_asks_the_hub_for_its_list_once(self):
        s, sub = await self.boot()
        link = sub.cfg.links[0]
        link.netmail, link.uplink_password = True, "geheim"
        s.db.create_user("sysop", "x", level=255)
        sub._auto_board(link, "RTN_ADM")
        sub._auto_board(link, "RTN_AMIGA")
        sent = [(m["to_name"], m["body"]) for m in s.db.pending_netmail()]
        self.assertEqual(sent, [("AreaFix", "%LIST")])

    async def test_descriptions_survive_a_restart(self):
        s, sub = await self.boot()
        sub._learn_list(SimpleNamespace(frm="AreaFix", body=["RTN_ADM   RetroNet administration"]))
        sub._flush_auto()
        await s.stop()
        s.db.close()
        self.servers.clear()
        s2, sub2 = await self.boot()
        self.assertEqual(sub2._auto_desc["m"]["RTN_ADM"], "RetroNet administration")


if __name__ == "__main__":
    unittest.main()
