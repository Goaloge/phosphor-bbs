"""Dateibereiche für neue TIC-Bereiche automatisch anlegen; Ordner je Netz (0.51.0)."""
import asyncio_quiet  # noqa: F401
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn
from phosphor.config import Config
from phosphor.server import BBSServer
from phosphor.tic import format_tic
from test_phase10 import make_list
from test_phase13 import PAYLOAD, make_tic
from test_phase5a import Base
from test_phase95 import HUB, ME
from test_phase96 import pk


def zipped(name, data):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, data)
    return out.getvalue()


class AutoFilesBase(Base):
    AUTO = {"auto_files": True}
    HOST = "hub.example"
    TIC_PW = "tp"

    def prepare(self):
        (self.base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": ME, "tic": {"enabled": True, "areas": {}},
               "links": [{"name": "Hub", "address": HUB, "host": self.HOST, "password": "x", "packet_password": "pw",
                          "tic_password": self.TIC_PW, "areas": ["WANTED"]}],
               "areas": {"WANTED": {"area": "wanted", "name": "Gewollt"}}}
        cfg.update(self.AUTO)
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))

    @property
    def m(self):
        return self.server.ftn

    def tic(self, area, name, pw=None):
        data = PAYLOAD + name.encode()                                # jede Datei anders, sonst gilt sie als Dublette
        t = make_tic(name=name, data=data, frm=HUB, to=ME, pw=pw or self.TIC_PW, area=area)
        (self.m.inbound / name).write_bytes(data)
        (self.m.inbound / (name + ".tic")).write_bytes(format_tic(t))

    def files(self, tag):
        return self.server.db.list_files(self.server.db.file_area_by_tag(tag)["id"])


class AutoFilesTests(AutoFilesBase):
    async def test_unknown_tic_area_gets_a_file_area(self):
        self.tic("NEW.FILES", "a.zip")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["bad"]), (1, 0))
        self.assertEqual([f["name"] for f in self.files("new_files")], ["a.zip"])
        self.assertIn("NEW.FILES", self.m.cfg.links[0].tic_add)            # beim Uplink eingetragen
        self.assertTrue(self.m.auto_file.exists())

    async def test_survives_restart(self):
        self.tic("NEW.FILES", "a.zip")
        await self.m.toss()
        await self.server.stop()
        s2 = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await s2.start()
        try:
            self.assertIn("NEW.FILES", s2.ftn.cfg.tic_areas)
            self.assertIn("NEW.FILES", s2.ftn.cfg.links[0].tic_add)
            data = PAYLOAD + b"b"
            t = make_tic(name="b.zip", data=data, frm=HUB, to=ME, pw=self.TIC_PW, area="NEW.FILES")
            (s2.ftn.inbound / "b.zip").write_bytes(data)
            (s2.ftn.inbound / "b.zip.tic").write_bytes(format_tic(t))
            res = await s2.ftn.toss()
            self.assertEqual((res["tic"], res["bad"]), (1, 0))
        finally:
            await s2.stop()
            s2.db.close()
            self.server = s2

    async def test_wrong_password_never_creates_an_area(self):
        self.tic("NEW.FILES", "a.zip", pw="falsch")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, 1))
        self.assertIsNone(self.server.db.file_area_by_tag("new_files"))

    async def test_patterns_and_daily_limit_are_shared_with_boards(self):
        self.m.cfg.auto_patterns = ["*.FILES"]
        self.m.cfg.auto_daily = 2
        self.tic("A.FILES", "a.zip")
        self.tic("B.FILES", "b.zip")
        self.tic("C.FILES", "c.zip")
        self.tic("D.OTHER", "d.zip")
        res = await self.m.toss()
        self.assertEqual(res["tic"], 2)
        self.assertEqual(res["bad"], 2)                                      # dritter über dem Limit, vierter passt nicht
        self.assertIsNone(self.server.db.file_area_by_tag("d_other"))

    async def test_board_and_file_area_share_one_daily_budget(self):
        self.m.cfg.auto_boards = True
        self.m.cfg.auto_daily = 1
        with zipfile.ZipFile(self.m.inbound / "a.mo0", "w") as z:
            z.writestr("1.pkt", pk("NEW.ECHO", 1))
        await self.m.toss()
        self.tic("NEW.FILES", "a.zip")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, 1))

    async def test_each_network_gets_its_own_folder(self):
        self.m.cfg.auto_boards = True
        with zipfile.ZipFile(self.m.inbound / "a.mo0", "w") as z:
            z.writestr("1.pkt", pk("NEW.ECHO", 1))
        self.tic("NEW.FILES", "a.zip")
        await self.m.toss()
        db = self.server.db
        rows = db.conn.execute("SELECT kind, name FROM folders ORDER BY kind").fetchall()
        self.assertEqual([tuple(r) for r in rows], [("f", "FidoNet"), ("m", "FidoNet")])
        self.assertIsNotNone(db.area_by_echotag("NEW.ECHO")["folder_id"])
        self.assertIsNotNone(db.file_area_by_tag("new_files")["folder_id"])

    async def test_folder_can_be_switched_off(self):
        self.m.cfg.auto_folder = False
        self.tic("NEW.FILES", "a.zip")
        await self.m.toss()
        self.assertIsNone(self.server.db.file_area_by_tag("new_files")["folder_id"])


class NodelistFromTicTests(AutoFilesBase):
    AUTO = {"auto_files": True, "nodelist_accept_inbound": True}

    def send_list(self, name, data):
        t = make_tic(name=name, data=data, frm=HUB, to=ME, pw=self.TIC_PW, area="NODELIST")
        (self.m.inbound / name).write_bytes(data)
        (self.m.inbound / (name + ".tic")).write_bytes(format_tic(t))

    async def test_a_nodelist_from_a_tic_area_reaches_the_browser_and_stays_in_the_area(self):
        self.send_list("NODELIST.Z52", zipped("nodelist.052", make_list(day=52)))
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["nodelist"], res["bad"]), (1, 1, 0))
        self.assertGreater(len(self.m.nodelist), 0)
        self.assertEqual([f["name"] for f in self.files("nodelist")], ["NODELIST.Z52"])

    async def test_a_broken_list_stays_a_download_only(self):
        self.send_list("NODELIST.053", b"garbage")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["nodelist"], res["bad"]), (1, 0, 1))
        self.assertIsNone(self.m.nodelist)
        self.assertEqual(len(self.files("nodelist")), 1)


class MainNetDescriptionTests(AutoFilesBase):
    async def test_mixed_case_list_and_net_name_instead_of_fidonet(self):
        db, m = self.server.db, self.m
        m.cfg.title = "bbsnet"
        self.assertEqual(m._default_desc("m", "X"), "bbsnet echo X")
        self.assertTrue(m._is_default_desc("m", "WANTED", "FidoNet echo WANTED"))
        reply = SimpleNamespace(frm="AreaFix", body=["Command: %LIST", " Result: List of all areas:",
                                                     "  Wanted                Gewollt und gut       "])
        m._learn_list(reply)
        self.assertEqual(db.area_by_echotag("WANTED")["description"], "Gewollt und gut")
        self.assertEqual(sorted(m._auto_desc["m"]), ["WANTED"])

    async def test_net_folder_no_longer_says_fidonet(self):
        db, m = self.server.db, self.m
        m.cfg.title = "RetroNET"
        old = db.create_folder("m", None, "RetroNET", "FidoNet")
        own = db.create_folder("f", None, "RetroNET", "Meine Dateien")
        m._describe_folders()
        desc = lambda i: db.conn.execute("SELECT description FROM folders WHERE id=?", (i,)).fetchone()[0]
        self.assertEqual((desc(old), desc(own)), ("RetroNET network", "Meine Dateien"))


class AutoFilesOffTests(AutoFilesBase):
    AUTO = {}

    async def test_off_by_default(self):
        self.tic("NEW.FILES", "a.zip")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, 1))


class NoDownlinkTests(AutoFilesBase):
    HOST = ""

    async def test_links_we_do_not_call_never_create_areas(self):
        self.tic("NEW.FILES", "a.zip")
        res = await self.m.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
