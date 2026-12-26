"""Bretter für neue Echos automatisch anlegen (0.48.0)."""
import asyncio_quiet  # noqa: F401
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase95 import HUB, ME
from test_phase96 import pk


class AutoBase(unittest.IsolatedAsyncioTestCase):
    AUTO = {"auto_boards": True}
    HOST = "hub.example"

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": ME, "links": [{"name": "Hub", "address": HUB, "host": self.HOST, "password": "x",
                                                            "packet_password": "pw", "areas": ["WANTED"]}],
               "areas": {"WANTED": {"area": "wanted", "name": "Gewollt"}}}
        cfg.update(self.AUTO)
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.m = self.server.ftn

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def drop(self, name, *packets):
        with zipfile.ZipFile(self.m.inbound / name, "w", zipfile.ZIP_DEFLATED) as z:
            for i, p in enumerate(packets):
                z.writestr("%04d.pkt" % i, p)

    def posted(self):
        return self.server.db.conn.execute("SELECT count(*) FROM messages WHERE subject LIKE 'Betreff %'").fetchone()[0]


class AutoOnTests(AutoBase):
    async def test_new_echo_gets_a_board_and_its_mail(self):
        self.drop("a.mo0", pk("NEW.ECHO", 3), pk("WANTED", 2, 50))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"], res["dropped"]), (5, 0, 0))
        area = self.server.db.area_by_echotag("NEW.ECHO")
        self.assertEqual((area["tag"], area["name"]), ("new_echo", "NEW.ECHO"))
        self.assertIn("NEW.ECHO", self.m.cfg.links[0].areas)               # beim Uplink eingetragen
        self.assertEqual(self.posted(), 5)

    async def test_echo_names_with_ampersand_get_a_board_too(self):
        self.drop("a.mo0", pk("ESP.S&F", 2), pk("RU.FIDO&FSB", 1, 40))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"], res["dropped"]), (3, 0, 0))
        self.assertEqual(self.server.db.area_by_echotag("ESP.S&F")["tag"], "esp_s_f")

    async def test_a_board_from_the_settings_lands_in_the_folder_of_the_net(self):
        db = self.server.db
        folder = db.conn.execute("SELECT id FROM folders WHERE kind='m' AND name=?", (self.m.folder_name(),)).fetchone()
        self.assertIsNotNone(folder)
        self.assertEqual(db.area_by_tag("wanted")["folder_id"], folder[0])
        db.move_area("m", db.area_by_tag("wanted")["id"], None)          # selbst verschoben: bleibt so
        self.m.ensure_areas()
        self.assertIsNone(db.area_by_tag("wanted")["folder_id"])

    async def test_survives_restart(self):
        self.drop("a.mo0", pk("NEW.ECHO", 1))
        await self.m.toss()
        await self.server.stop()
        self.server2 = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server2.start()
        try:
            m2 = self.server2.ftn
            self.assertIn("NEW.ECHO", m2.cfg.links[0].areas)
            self.assertIn("NEW.ECHO", m2.cfg.areas)
            with zipfile.ZipFile(m2.inbound / "b.tu0", "w") as z:
                z.writestr("1.pkt", pk("NEW.ECHO", 2, 10))
            res = await m2.toss()
            self.assertEqual((res["echo"], res["held"]), (2, 0))
        finally:
            await self.server2.stop()
            self.server2.db.close()
            self.server = self.server2

    async def test_long_and_odd_names_get_unique_short_codes(self):
        self.drop("a.mo0", pk("A_VERY_LONG_ECHO_NAME_NUMBER_ONE", 1), pk("A_VERY_LONG_ECHO_NAME_NUMBER_TWO", 1, 5))
        await self.m.toss()
        tags = sorted(self.server.db.area_by_echotag(t)["tag"] for t in ("A_VERY_LONG_ECHO_NAME_NUMBER_ONE", "A_VERY_LONG_ECHO_NAME_NUMBER_TWO"))
        self.assertEqual(len(set(tags)), 2)
        self.assertTrue(all(len(t) <= 20 for t in tags))

    async def test_big_bundles_do_not_drop_what_gets_a_board(self):
        self.m.cfg.unknown_echoes = "drop"
        self.drop("a.mo0", pk("NEW.ECHO", 4))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["dropped"]), (4, 0))

    async def test_existing_board_just_gets_subscribed(self):
        db = self.server.db
        db.set_echotag(db.create_area("mine", "Mein Brett"), "OTHER")
        self.drop("a.mo0", pk("OTHER", 2))
        res = await self.m.toss()
        self.assertEqual(res["echo"], 2)
        self.assertIsNone(db.area_by_tag("other"))                          # kein zweites Brett

    async def test_daily_limit(self):
        self.m.cfg.auto_daily = 2
        self.drop("a.mo0", pk("E.ONE", 1), pk("E.TWO", 1, 5), pk("E.THREE", 1, 9))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"]), (2, 1))
        self.assertIsNone(self.server.db.area_by_echotag("E.THREE"))

    async def test_patterns_limit_which_echoes_count(self):
        self.m.cfg.auto_patterns = ["*.GER", "FSX_*"]
        self.drop("a.mo0", pk("UNIX.GER", 1), pk("FSX_GEN", 1, 5), pk("RU.MILITARY", 1, 9))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"]), (2, 1))
        self.assertIsNone(self.server.db.area_by_echotag("RU.MILITARY"))

    async def test_held_mail_gets_its_board_when_auto_is_switched_on_later(self):
        self.m.cfg.auto_boards = False
        self.drop("a.mo0", pk("LATE.ECHO", 2))
        await self.m.toss()
        self.assertEqual(self.m._held_tags.get("LATE.ECHO"), 2)
        await self.m.toss()                                                  # Anlegen aus: nichts ändert sich, die Post wartet
        self.assertIsNone(self.server.db.area_by_echotag("LATE.ECHO"))
        self.m.cfg.auto_boards = True
        res = await self.m.toss()                                            # ohne neue Post: Einschalten reicht, das Wartende bekommt sein Brett
        self.assertIsNotNone(self.server.db.area_by_echotag("LATE.ECHO"))
        self.assertEqual(res["echo"], 2)
        self.assertEqual(self.m._held_tags, {})

    async def test_a_retry_respects_patterns_and_the_daily_limit(self):
        self.m.cfg.auto_boards = False
        self.drop("a.mo0", pk("UNIX.GER", 1), pk("RU.MILITARY", 1, 5), pk("WINDOWS.GER", 1, 9))
        await self.m.toss()
        self.m.cfg.auto_boards, self.m.cfg.auto_patterns, self.m.cfg.auto_daily = True, ["*.GER"], 1
        await self.m.toss()
        self.assertEqual(sum(1 for t in ("UNIX.GER", "WINDOWS.GER") if self.server.db.area_by_echotag(t)), 1)   # Tageslimit 1
        self.assertIsNone(self.server.db.area_by_echotag("RU.MILITARY"))                                        # Muster


class AutoOffAndGuardsTests(AutoBase):
    AUTO = {}

    async def test_off_by_default(self):
        self.drop("a.mo0", pk("NEW.ECHO", 2))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"]), (0, 2))
        self.assertIsNone(self.server.db.area_by_echotag("NEW.ECHO"))

    async def test_config_defaults_and_limits(self):
        c = ftn.FtnConfig.load(self.base / "config" / "ftn.json")
        self.assertEqual((c.auto_boards, c.auto_patterns, c.auto_daily), (False, ["*"], 500))
        data = json.loads((self.base / "config" / "ftn.json").read_text())
        data.update({"auto_boards": True, "auto_patterns": [" *.ger ", ""], "auto_daily": 99999})
        (self.base / "config" / "ftn.json").write_text(json.dumps(data))
        c = ftn.FtnConfig.load(self.base / "config" / "ftn.json")
        self.assertEqual((c.auto_boards, c.auto_patterns, c.auto_daily), (True, ["*.GER"], 5000))


class NoDownlinksTests(AutoBase):
    HOST = ""                                    # Gegenstelle ohne Host: wir rufen sie nicht an

    async def test_links_we_do_not_call_never_create_boards(self):
        self.drop("a.mo0", pk("NEW.ECHO", 2))
        res = await self.m.toss()
        self.assertEqual((res["echo"], res["held"]), (0, 2))
        self.assertIsNone(self.server.db.area_by_echotag("NEW.ECHO"))


class SecondNetworkTests(unittest.IsolatedAsyncioTestCase):
    async def test_board_belongs_to_the_network_that_made_it(self):
        tmp = tempfile.TemporaryDirectory()
        base = Path(tmp.name) / "bbs"
        (base / "config").mkdir(parents=True)
        cfg = {"enabled": True, "address": "75:49/7", "links": [], "areas": {},
               "networks": [{"name": "fidonet", "address": "2:240/8006", "auto_boards": True,
                             "links": [{"name": "Up", "address": "2:240/8001", "host": "hub.example", "password": "x",
                                        "packet_password": "pw"}]}]}
        (base / "config" / "ftn.json").write_text(json.dumps(cfg))
        server = BBSServer(base, Config(host="127.0.0.1", port=0))
        await server.start()
        try:
            sub = server.ftn.nets[0]
            a, b = ftn.Addr.parse("2:240/8001"), ftn.Addr.parse("2:240/8006")
            msgs = [(a, b, 0, "All", "Hub", "Betreff X 0", "AREA:NEW.ECHO\rMSGID: 2:240/1 000001\rText\r")]
            with zipfile.ZipFile(sub.inbound / "a.mo0", "w") as z:
                z.writestr("1.pkt", ftn.write_packet(a, b, "pw", msgs, "utf-8"))
            res = await server.ftn.toss()
            self.assertEqual((res["echo"], res["held"]), (1, 0))
            self.assertIn("NEW.ECHO", server.ftn.foreign_tags)               # nicht dem Hauptnetz zuordnen
            self.assertTrue((sub.auto_file).exists())
            self.assertFalse((server.ftn.auto_file).exists())
        finally:
            await server.stop()
            server.db.close()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
