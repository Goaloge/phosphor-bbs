"""Phase 9: Ratios (Upload-Guthaben) und Gruppen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace

from phosphor import access, doors
from phosphor import xfer
from test_phase3 import ClientChannel
from test_phase5a import Base, ENTER
from test_phase7 import NntpClient

MB = 1048576


def put_file(base, db, area_id, name, data, uploader, status="ok"):
    fid = db.add_file(area_id, name, "test file", len(data), "h%s%d" % (name, len(data)), uploader, status)
    (base.server.files_dir / str(fid)).write_bytes(data)
    return fid


class GroupDbTests(Base):
    async def test_group_crud_and_membership(self):
        db = self.db
        gid = db.create_group("Vips", "very important")
        with self.assertRaises(sqlite3.IntegrityError):
            db.create_group("vips")                                           # Namen sind ohne Groß-/Kleinschreibung eindeutig
        db.add_to_group(self.alice, gid)
        db.add_to_group(self.alice, gid)                                      # doppelt schadet nicht
        self.assertEqual([g["name"] for g in db.user_groups(self.alice)], ["Vips"])
        self.assertEqual([m["handle"] for m in db.group_members(gid)], ["alice"])
        self.assertEqual(db.list_groups()[0]["members"], 1)
        db.update_group(gid, ratio_factor=5, extra_minutes=10)
        self.assertEqual((db.get_group(gid)["ratio_factor"], db.group_by_name("VIPS")["id"]), (5, gid))
        with self.assertRaises(ValueError):
            db.update_group(gid, id=99)
        db.set_area_groups("m", db.area_by_tag("general")["id"], [gid])
        db.delete_group(gid)
        self.assertEqual((db.user_groups(self.alice), db.list_groups()), ([], []))
        self.assertEqual(db.area_groups("m", db.area_by_tag("general")["id"]), [])
        # Löschen eines Benutzers entfernt seine Mitgliedschaften
        g2 = db.create_group("g2")
        db.add_to_group(self.alice, g2)
        db.anonymize_user(self.alice)
        self.assertEqual(db.group_members(g2), [])

    async def test_message_area_restricted_to_group(self):
        db = self.db
        gid = db.create_group("vips")
        area = db.create_area("vip", "VIP lounge")
        db.post_message(area, self.sysop, "Secret", "x")
        db.set_area_groups("m", area, [gid])
        names = lambda uid, lvl: [a["tag"] for a in db.areas(lvl, uid)]
        self.assertNotIn("vip", names(self.alice, 10))
        self.assertEqual(db.unread_total(self.alice, 10), 0)
        self.assertIn("vip", names(self.sysop, 255))                           # Sysops sehen alles
        db.add_to_group(self.alice, gid)
        self.assertIn("vip", names(self.alice, 10))
        self.assertEqual(db.unread_total(self.alice, 10), 1)
        # Stufe gilt weiterhin zusätzlich
        db.update_area("m", area, read_level=50)
        self.assertNotIn("vip", names(self.alice, 10))
        # Bereich ohne Gruppen bleibt offen
        db.set_area_groups("m", area, [])
        db.update_area("m", area, read_level=0)
        db.remove_from_group(self.alice, gid)
        self.assertIn("vip", names(self.alice, 10))

    async def test_file_area_restricted_to_group(self):
        db = self.db
        gid = db.create_group("vips")
        area = db.create_file_area("vipfiles", "VIP files")
        put_file(self, db, area, "secret.zip", b"data", self.sysop)
        db.set_area_groups("f", area, [gid])
        self.assertNotIn("vipfiles", [a["tag"] for a in db.file_areas(10, self.alice)])
        self.assertEqual(db.search_files("secret", 10, self.alice), [])
        self.assertEqual(db.new_files(self.alice, 10), [])
        self.assertEqual(db.unread_files(self.alice, 10), 0)
        self.assertEqual(len(db.search_files("secret", 255, self.sysop)), 1)
        db.add_to_group(self.alice, gid)
        self.assertIn("vipfiles", [a["tag"] for a in db.file_areas(10, self.alice)])
        self.assertEqual(len(db.search_files("secret", 10, self.alice)), 1)
        self.assertEqual(len(db.new_files(self.alice, 10)), 1)

    async def test_doors_respect_groups(self):
        gid = self.db.create_group("gamers")
        sess = lambda uid, lvl: SimpleNamespace(level=lvl, user={"id": uid}, server=self.server)
        open_door, vip_door = {"name": "a"}, {"name": "b", "groups": ["Gamers"]}
        self.assertTrue(doors._door_groups_ok(sess(self.alice, 10), open_door))
        self.assertFalse(doors._door_groups_ok(sess(self.alice, 10), vip_door))
        self.assertTrue(doors._door_groups_ok(sess(self.sysop, 255), vip_door))
        self.db.add_to_group(self.alice, gid)
        self.assertTrue(doors._door_groups_ok(sess(self.alice, 10), vip_door))


class GroupNntpTests(Base):
    config_kw = {"nntp_port": "auto", "gateway_domain": "bbs.test"}

    async def test_nntp_hides_group_areas(self):
        gid = self.db.create_group("vips")
        area = self.db.create_area("vip", "VIP lounge")
        self.db.set_area_groups("m", area, [gid])
        c = await NntpClient.open(self.server.nntp.port)
        await c.login()
        self.assertNotIn("bbs.vip", " ".join((await c.multi("LIST"))[1]))
        self.assertTrue((await c.cmd("GROUP bbs.vip")).startswith("411"))
        self.db.add_to_group(self.alice, gid)
        self.assertTrue((await c.cmd("GROUP bbs.vip")).startswith("211"))


class GroupLimitTests(Base):
    config_kw = {"daily_minutes": 10, "daily_download_mb": 10}

    async def test_group_extras_add_to_limits(self):
        g1 = self.db.create_group("a")
        g2 = self.db.create_group("b")
        self.db.update_group(g1, extra_minutes=5, extra_dl_mb=2)
        self.db.update_group(g2, extra_minutes=10, extra_dl_mb=3)
        c = await self.telnet_login("alice")
        sess = next(n for n in self.server.nodes.values() if n.user and n.user["id"] == self.alice)
        self.assertLessEqual(sess.time_left(), 10 * 60)
        self.assertEqual(sess.dl_remaining(), 10 * MB)
        self.db.add_to_group(self.alice, g1)
        self.db.add_to_group(self.alice, g2)
        self.assertEqual(sess.dl_remaining(), 15 * MB)
        self.assertGreater(sess.time_left(), 10 * 60 + 14 * 60 - 30)           # 10 + 5 + 10 Minuten
        self.assertEqual(access.group_extras(self.db, self.alice), {"minutes": 15, "dl_mb": 5})
        # Unbegrenzt bleibt unbegrenzt
        self.server.config.daily_download_mb = 0
        self.assertIsNone(sess.dl_remaining())


class RatioUnitTests(Base):
    config_kw = {"ratio_enabled": True, "ratio_factor": 2, "ratio_start_mb": 5}

    async def test_factor_precedence_and_exemption(self):
        db, cfg = self.db, self.server.config
        user = lambda: db.get_user(self.alice)
        self.assertEqual(access.factor_for(cfg, db, user()), 2)
        g1, g2 = db.create_group("a"), db.create_group("b")
        db.update_group(g1, ratio_factor=3)
        db.update_group(g2, ratio_factor=5)
        db.add_to_group(self.alice, g1)
        self.assertEqual(access.factor_for(cfg, db, user()), 3)
        db.add_to_group(self.alice, g2)
        self.assertEqual(access.factor_for(cfg, db, user()), 5)                 # höchster Gruppenwert
        db.update_user(self.alice, ratio_factor=1)
        self.assertEqual(access.factor_for(cfg, db, user()), 1)                 # Benutzerwert schlägt Gruppen
        self.assertFalse(access.ratio_exempt(db, user()))
        db.update_group(g1, ratio_free=1)
        self.assertTrue(access.ratio_exempt(db, user()))                        # eine befreite Gruppe genügt
        db.update_group(g1, ratio_free=0)
        db.update_user(self.alice, ratio_free=1)
        self.assertTrue(access.ratio_exempt(db, user()))
        self.assertTrue(access.ratio_exempt(db, db.get_user(self.sysop)))       # Sysop immer

    async def test_balance_award_and_cost(self):
        db, cfg = self.db, self.server.config
        self.assertEqual(access.balance(cfg, db, self.alice), 5 * MB)
        self.assertEqual(access.award_upload(cfg, db, self.alice, 1000), 2000)
        u = db.get_user(self.alice)
        self.assertEqual((u["credits"], u["up_files"], u["up_bytes"]), (2000, 1, 1000))
        self.assertEqual(access.balance(cfg, db, self.alice), 5 * MB + 2000)
        files = [{"size": 700, "free_dl": 0}, {"size": 300, "free_dl": 1}]
        self.assertEqual(access.download_cost(cfg, db, u, files), 700)          # Gratis-Bereich kostet nichts
        access.charge_download(cfg, db, u, files)
        u = db.get_user(self.alice)
        self.assertEqual((u["credits"], u["dl_files"], u["dl_total"]), (1300, 2, 1000))
        # Ratio aus: nichts wird abgebucht, Statistik läuft weiter
        cfg.ratio_enabled = False
        self.assertEqual(access.download_cost(cfg, db, u, files), 0)
        access.charge_download(cfg, db, u, files)
        self.assertEqual(db.get_user(self.alice)["credits"], 1300)
        self.assertEqual(db.get_user(self.alice)["dl_files"], 4)
        # Netzwerk-Systemkonto bekommt nie Guthaben
        self.assertEqual(access.award_upload(cfg, db, db.network_user_id(), 1000), 0)
        self.assertEqual(access.award_upload(cfg, db, 99999, 1000), 0)


class RatioFlowTests(Base):
    config_kw = {"ratio_enabled": True, "ratio_factor": 2, "ratio_start_mb": 0, "upload_approval": True}

    async def open_area(self, c):
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")

    async def download(self, c, number="1"):
        c.send("D")
        await c.expect("File number(s)")
        c.send(number + ENTER)

    async def test_download_needs_credits_and_charges(self):
        data = b"x" * 5000
        fid = put_file(self, self.db, 1, "tool.zip", data, self.sysop)
        c = await self.telnet_login("alice")
        await self.open_area(c)
        await self.download(c)
        await c.expect("Not enough credits: you have 0 B")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_file(fid)["downloads"], 0)
        # Sysop schreibt Guthaben gut -> Download klappt und wird abgebucht
        self.db.add_credits(self.alice, 8000)
        await self.download(c)
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")
        with tempfile.TemporaryDirectory() as tmp:
            got = await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
            self.assertEqual(got[0][1].read_bytes(), data)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["credits"], u["dl_files"], u["dl_total"]), (3000, 1, 5000))
        # Zweiter Versuch: 3000 < 5000
        await self.download(c)
        await c.expect("you have 2.9 K")
        self.assertEqual(self.db.get_user(self.alice)["credits"], 3000)

    async def test_free_area_and_exempt_users_pay_nothing(self):
        data = b"y" * 4000
        put_file(self, self.db, 1, "free.zip", data, self.sysop)
        self.db.update_area("f", 1, free_dl=1)
        c = await self.telnet_login("alice")
        await self.open_area(c)
        await self.download(c)
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")
        with tempfile.TemporaryDirectory() as tmp:
            await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["credits"], u["dl_files"], u["dl_total"]), (0, 1, 4000))     # gezählt, aber gratis

    async def test_upload_earns_credit_after_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "mine.txt"
            src.write_bytes(b"u" * 1500)
            c = await self.telnet_login("alice")
            await self.open_area(c)
            c.send("U")
            await c.expect("Transfer protocol")
            c.send("Y")
            await c.expect("Ready to receive")
            await xfer.send_ymodem(ClientChannel(c.r, c.w), [("mine.txt", src)])
            await c.expect("Description")
            c.send("mine" + ENTER)
            await c.expect("after the sysop has approved")
            await c.expect("press any key")
            c.send(" ")
            await c.expect("[Q]uit")
            self.assertEqual(self.db.get_user(self.alice)["credits"], 0)                 # noch nichts: nicht freigegeben
            # Freigabe durch den Sysop
            s = await self.telnet_login("sysop")
            s.send("S")
            await s.expect("Sysop Tools")
            s.send("P")
            await s.expect("[A]pprove")
            s.send("A")
            await s.expect("Approved")
            u = self.db.get_user(self.alice)
            self.assertEqual((u["credits"], u["up_files"], u["up_bytes"]), (3000, 1, 1500))
            # Sysop-Upload ist sofort frei und gibt Guthaben
            src2 = Path(tmp) / "boss.txt"
            src2.write_bytes(b"b" * 700)
            await s.expect("Sysop Tools")
            s.send("Q")
            await s.expect("Main Menu")
            await self.open_area(s)
            s.send("U")
            await s.expect("Transfer protocol")
            s.send("Y")
            await s.expect("Ready to receive")
            await xfer.send_ymodem(ClientChannel(s.r, s.w), [("boss.txt", src2)])
            await s.expect("Description")
            s.send("boss" + ENTER)
            await s.expect("You earned 1.4 K of download credit")
            self.assertEqual(self.db.get_user(self.sysop)["credits"], 1400)

    async def test_profile_shows_stats_groups_and_credits(self):
        gid = self.db.create_group("vips")
        self.db.add_to_group(self.alice, gid)
        self.db.add_credits(self.alice, 2048)
        c = await self.telnet_login("alice")
        c.send("P")
        await c.expect("My Profile")
        c.send("I")
        await c.expect("Groups")
        await c.expect("vips")
        await c.expect("Credits")
        await c.expect("2.0 K (1:2)")
        self.db.update_user(self.alice, ratio_free=1)

    async def test_ratio_off_downloads_free(self):
        self.server.config.ratio_enabled = False
        put_file(self, self.db, 1, "any.zip", b"z" * 900, self.sysop)
        c = await self.telnet_login("alice")
        await self.open_area(c)
        await self.download(c)
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")
        with tempfile.TemporaryDirectory() as tmp:
            await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_user(self.alice)["credits"], 0)


class AdminFlowTests(Base):
    async def sysop_menu(self):
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        return c

    async def test_manage_groups_members_and_user_settings(self):
        c = await self.sysop_menu()
        c.send("G")
        await c.expect("=== Groups ===")
        await c.expect("Number to edit")
        c.send("n" + ENTER)
        await c.expect("Group name")
        c.send("bad name!" + ENTER)
        await c.expect("Invalid or already used")
        await c.expect("Number to edit")
        c.send("n" + ENTER)
        await c.expect("Group name")
        c.send("vips" + ENTER)
        await c.expect("vips")
        await c.expect("Number to edit")
        c.send("1" + ENTER)
        await c.expect("Members: 0")
        c.send("A")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Members: 1")
        c.send("A")
        await c.expect("Handle")
        c.send("nobody" + ENTER)
        await c.expect("No such user")
        c.send("M")
        await c.expect("Extra minutes")
        c.send("20" + ENTER)
        await c.expect("Extra minutes: 20")
        c.send("F")
        await c.expect("Ratio factor")
        c.send("4" + ENTER)
        await c.expect("Ratio: 1:4")
        c.send("E")
        await c.expect("Exempt: yes")
        c.send("Q")
        await c.expect("Number to edit")
        c.send(ENTER)
        await c.expect("Sysop Tools")
        g = self.db.group_by_name("vips")
        self.assertEqual((g["extra_minutes"], g["ratio_factor"], g["ratio_free"]), (20, 4, 1))
        self.assertEqual([m["handle"] for m in self.db.group_members(g["id"])], ["alice"])
        # Benutzerseite: Gruppe entfernen/hinzufügen, Guthaben, Ratio, Befreiung
        c.send("U")
        await c.expect("User number")
        c.send("1" + ENTER)
        await c.expect("Groups: vips")
        c.send("G")
        await c.expect("Group change")
        c.send("-vips" + ENTER)
        await c.expect("Groups: -")
        c.send("G")
        await c.expect("Group change")
        c.send("+ghost" + ENTER)
        await c.expect("Unknown group")
        c.send("G")
        await c.expect("Group change")
        c.send("+VIPS" + ENTER)
        await c.expect("Groups: vips")
        c.send("C")
        await c.expect("credits in MB")
        c.send("50" + ENTER)
        await c.expect("Credits: 55.0 M")                                      # 5 MB Startguthaben + 50
        c.send("C")
        await c.expect("credits in MB")
        c.send("abc" + ENTER)
        await c.expect("Exempt")
        c.send("R")
        await c.expect("Ratio factor")
        c.send("7" + ENTER)
        await c.expect("Ratio: 1:7")
        c.send("E")
        await c.expect("Exempt: yes")
        c.send("R")
        await c.expect("Ratio factor")
        c.send(ENTER)
        await c.expect("Ratio: default")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["credits"], u["ratio_factor"], u["ratio_free"]), (50 * MB, None, 1))
        c.send("Q")

    async def test_restrict_areas_by_group_and_free_downloads(self):
        gid = self.db.create_group("vips")
        c = await self.sysop_menu()
        c.send("M")
        await c.expect("Message areas")
        await c.expect("Number to edit")
        c.send("1" + ENTER)
        await c.expect("Restricted to groups: -")
        c.send("G")
        await c.expect("Group names")
        c.send("nope" + ENTER)
        await c.expect("Unknown group: nope")
        c.send("G")
        await c.expect("Group names")
        c.send("vips" + ENTER)
        await c.expect("Restricted to groups: vips")
        self.assertEqual([g["name"] for g in self.db.area_groups("m", 1)], ["vips"])
        c.send("G")
        await c.expect("Group names")
        c.send("-" + ENTER)
        await c.expect("Restricted to groups: -")
        self.assertEqual(self.db.area_groups("m", 1), [])
        c.send("Q")
        await c.expect("Number to edit")
        c.send(ENTER)
        await c.expect("Sysop Tools")
        c.send("F")
        await c.expect("File areas")
        await c.expect("Number to edit")
        c.send("1" + ENTER)
        await c.expect("Free downloads (no credits needed): no")
        c.send("F")
        await c.expect("Free downloads (no credits needed): yes")
        self.assertEqual(self.db.all_areas("f")[0]["free_dl"], 1)
        c.send("P")                                                     # Ordner des Bereichs: erst abgelehnt, dann gesetzt
        await c.expect("Folder (")
        c.send("/etc" + ENTER)
        await c.expect("file_roots")
        self.assertEqual(self.db.all_areas("f")[0]["path"], "")
        c.send("P")
        await c.expect("Folder (")
        c.send("data/files/spiele" + ENTER)
        await c.expect("spiele")
        self.assertEqual(self.db.all_areas("f")[0]["path"], "data/files/spiele")
        self.assertEqual(gid, self.db.group_by_name("vips")["id"])

    async def test_non_sysops_cannot_manage_groups(self):
        from phosphor.menus import ACTIONS
        said = []

        async def say(key, **kw):
            said.append(key)
        sess = SimpleNamespace(level=10, say=say)
        await ACTIONS["adm_groups"](sess, "")
        self.assertEqual(said, ["msg.noaccess"])
        self.assertEqual(self.db.list_groups(), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
