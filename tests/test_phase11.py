"""Phase 11: Zugriffs-Ausdrücke (ACS)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import time
import unittest
from types import SimpleNamespace

from phosphor import acs, doors, menus, qwk
from phosphor.acs import AcsError, Ctx, check, describe, matches, parse, validate
from test_phase5a import Base, ENTER
from test_phase6 import build_rep
from test_phase7 import NntpClient
from test_phase9 import put_file


def ctx(level=10, groups=(), handle="alice", calls=5, age=40, up=2, lang="en", when="2025-01-06 14:30"):
    return Ctx(level=level, handle=handle, groups={g.lower() for g in groups}, calls=calls, age_days=age, up_files=up,
               lang=lang, now=time.strptime(when, "%Y-%m-%d %H:%M"))                  # Montag, 14:30


class ParserTests(unittest.TestCase):
    def test_terms(self):
        c = ctx(level=20, groups=["VIPs"], calls=7, age=30, up=3, lang="de")
        yes = ["s20", "s1", "g:vips", "G:VIPS", "u:alice", "c7", "a30", "p3", "l:de", "h14", "h8-18", "w1", "w1-5", "w1-1",
               "S20", ""]
        no = ["s21", "g:other", "u:bob", "c8", "a31", "p4", "l:en", "h15", "h0-8", "w2", "w6-7"]
        for e in yes:
            self.assertTrue(matches(e, c), e)
        for e in no:
            self.assertFalse(matches(e, c), e)

    def test_logic_and_precedence(self):
        c = ctx(level=20, groups=["a"])
        t = lambda e: matches(e, c)
        self.assertTrue(t("s20 g:a"))                 # Leerzeichen = UND
        self.assertTrue(t("s20&g:a"))
        self.assertFalse(t("s20 g:b"))
        self.assertTrue(t("s20 g:b | g:a"))           # UND bindet stärker als ODER
        self.assertFalse(t("s99 | g:b g:a"))          # = s99 | (g:b UND g:a)
        self.assertTrue(t("s99 | s20 g:a"))
        self.assertTrue(t("!g:b"))
        self.assertFalse(t("!g:a"))
        self.assertTrue(t("!!g:a"))
        self.assertTrue(t("!g:b s20"))
        self.assertFalse(t("!(g:a s20)"))
        self.assertTrue(t("(s99 | g:a) s20"))
        self.assertFalse(t("(s99 | g:b) s20"))
        self.assertTrue(t("((((s20))))"))

    def test_time_ranges_wrap_midnight(self):
        self.assertTrue(matches("h22-6", ctx(when="2025-01-06 23:10")))
        self.assertTrue(matches("h22-6", ctx(when="2025-01-06 03:00")))
        self.assertFalse(matches("h22-6", ctx(when="2025-01-06 12:00")))
        self.assertTrue(matches("w6-1", ctx(when="2025-01-12 12:00")))                # Sonntag, Bereich Sa-Mo
        self.assertTrue(matches("w6-1", ctx(when="2025-01-06 12:00")))
        self.assertFalse(matches("w6-1", ctx(when="2025-01-08 12:00")))               # Mittwoch

    def test_check_semantics(self):
        self.assertTrue(check("", ctx()))
        self.assertTrue(check("   ", ctx()))
        self.assertFalse(check("s99", ctx()))
        self.assertFalse(check("garbage(", ctx()))                                   # ungültig = nein
        self.assertTrue(check("s255 g:none", ctx(level=200)))                        # Sysops umgehen ACS
        self.assertFalse(matches("s255", ctx(level=200)))                            # ... das Prüfwerkzeug nicht
        self.assertFalse(matches("garbage(", ctx(level=255)))

    def test_errors_have_positions(self):
        cases = {"s": 0, "s999": 0, "g:": 1, "g": 0, "(s1": 0, "s1)": 2, "|s1": 0, "s1 |": 4, "x5": 0, "h25-1": 0,
                 "s1g:a": 2, "w0": 0, "w8": 0, "!": 1, "()": 1, "s1 $": 3, "s1-5": 0, "g:a b:": 5, "l": 0, "h9-": 2}
        for text, pos in cases.items():
            err = validate(text)
            self.assertIsInstance(err, AcsError, text)
            self.assertEqual(err.pos, pos, (text, str(err)))
        self.assertIsNone(validate("s10 g:vips | (h8-18 w1-5)"))
        self.assertIsNone(validate(""))

    def test_limits(self):
        self.assertIsNotNone(validate("s1 " * 100))                                  # zu lang
        self.assertIsNotNone(validate("(" * 40 + "s1" + ")" * 40))                    # zu tief verschachtelt
        self.assertIsNone(validate("(" * 10 + "s1" + ")" * 10))
        self.assertIsNone(validate("s1 | " * 30 + "s2"))
        for evil in ("__import__('os')", "s1; rm -rf /", "g:a\x00", "s1\n\ns2 ;", "${x}", "g:" + "a" * 60):
            err = validate(evil) if len(evil) < 200 else None
            self.assertTrue(err is not None or evil.startswith("s1\n"), evil)

    def test_describe(self):
        self.assertEqual(describe("s10 g:vips"), "level >= 10 AND in group vips")
        self.assertEqual(describe("!g:x | s5"), "NOT in group x OR level >= 5")
        self.assertEqual(describe("(h8-18 w1-5)"), "hour 8-18 AND weekday 1-5 (1=Mon)")
        self.assertEqual(describe(""), "everybody")
        self.assertEqual(describe("h7"), "hour 7")
        self.assertIs(parse("s10 g:vips"), parse("s10 g:vips"))                       # Cache


class DbAccessTests(Base):
    async def test_message_area_visibility_and_posting(self):
        db = self.db
        area = db.create_area("club", "Club")
        db.update_area("m", area, acs="g:members | s100", post_acs="g:writers")
        names = lambda uid, lvl: [a["tag"] for a in db.areas(lvl, uid)]
        self.assertNotIn("club", names(self.alice, 10))
        self.assertEqual(db.unread_total(self.alice, 10), 0)
        gid = db.create_group("members")
        db.add_to_group(self.alice, gid)
        self.assertIn("club", names(self.alice, 10))
        self.assertIn("club", names(self.sysop, 255))                                # Sysop sieht alles
        # Schreib-ACS getrennt vom Lese-ACS
        row = next(a for a in db.areas(10, self.alice) if a["tag"] == "club")
        self.assertFalse(db.acs_ok(row["post_acs"], self.alice, 10))
        db.add_to_group(self.alice, db.create_group("writers"))
        self.assertTrue(db.acs_ok(row["post_acs"], self.alice, 10))
        self.assertTrue(db.acs_ok("", self.alice, 10))
        self.assertFalse(db.acs_ok("s1", 99999))                                      # unbekannter Benutzer
        self.assertTrue(db.acs_ok("s1", self.sysop, 255))
        # Stufe und ACS gelten gemeinsam
        db.update_area("m", area, read_level=50)
        self.assertNotIn("club", names(self.alice, 10))
        # ungültig gespeichert -> für normale Benutzer geschlossen, Sysops kommen weiter hinein
        db.update_area("m", area, read_level=0, acs="s1 (")
        self.assertNotIn("club", names(self.alice, 10))
        self.assertIn("club", names(self.sysop, 255))

    async def test_file_area_acs_in_lists_search_and_new(self):
        db = self.db
        area = db.create_file_area("vault", "Vault")
        put_file(self, db, area, "treasure.zip", b"gold", self.sysop)
        db.update_area("f", area, acs="a30")                                          # Konto mindestens 30 Tage alt
        young = db.create_user("young", "x", level=10)
        self.assertEqual(db.search_files("treasure", 10, young), [])
        self.assertEqual(db.new_files(young, 10), [])
        self.assertNotIn("vault", [a["tag"] for a in db.file_areas(10, young)])
        db.conn.execute("UPDATE users SET created=? WHERE id=?", (int(time.time()) - 40 * 86400, young))
        self.assertEqual(len(db.search_files("treasure", 10, young)), 1)
        self.assertEqual(len(db.new_files(young, 10)), 1)
        self.assertIn("vault", [a["tag"] for a in db.file_areas(10, young)])

    async def test_menu_items_and_doors(self):
        gid = self.db.create_group("beta")
        sess = SimpleNamespace(level=10, user={"id": self.alice}, server=self.server)
        menu = {"items": [{"key": "A", "action": "x"}, {"key": "B", "action": "y", "acs": "g:beta"},
                          {"key": "C", "action": "z", "acs": "s5 !g:beta"}, {"key": "D", "action": "w", "level": 50},
                          {"key": "E", "action": "v", "acs": "bogus("}]}
        keys = lambda s: [i["key"] for i in menus._visible(s, menu)]
        self.assertEqual(keys(sess), ["A", "C"])
        self.db.add_to_group(self.alice, gid)
        self.assertEqual(keys(sess), ["A", "B"])
        boss = SimpleNamespace(level=255, user={"id": self.sysop}, server=self.server)
        self.assertEqual(keys(boss), ["A", "B", "C", "D", "E"])                       # Sysop: alles
        door = {"name": "d", "acs": "g:beta s5"}
        self.assertTrue(doors._door_groups_ok(sess, door))
        self.db.remove_from_group(self.alice, gid)
        self.assertFalse(doors._door_groups_ok(sess, door))
        self.assertFalse(doors._door_groups_ok(sess, {"name": "d", "acs": "bogus("}))
        self.assertTrue(doors._door_groups_ok(boss, door))
        self.assertTrue(doors._door_groups_ok(sess, {"name": "plain"}))

    async def test_qwk_import_respects_post_acs(self):
        db = self.db
        area = db.create_area("club", "Club")
        db.update_area("m", area, post_acs="g:writers")
        user = db.get_user(self.alice)
        rep = build_rep("PHOSPHOR", [(area, "ALL", "alice", "Hi", "text")])
        msgs = qwk.parse_rep(rep, "PHOSPHOR")
        done, problems = qwk.import_messages(db, user, "2026-01-01", msgs, None)
        self.assertEqual((done, len(problems)), (0, 1))
        db.add_to_group(self.alice, db.create_group("writers"))
        done, problems = qwk.import_messages(db, user, "2026-01-01", msgs, None)
        self.assertEqual((done, len(problems)), (1, 0))


class NntpAcsTests(Base):
    config_kw = {"nntp_port": "auto", "gateway_domain": "bbs.test"}

    async def test_posting_and_listing(self):
        area = self.db.create_area("club", "Club")
        self.db.update_area("m", area, post_acs="g:writers", acs="s10")
        c = await NntpClient.open(self.server.nntp.port)
        await c.login()
        self.assertIn("bbs.club %d 1 n" % 0, (await c.multi("LIST"))[1])               # nicht beschreibbar
        self.assertTrue((await c.post("Newsgroups: bbs.club\nSubject: x\n\nbody")).startswith("440"))
        self.db.add_to_group(self.alice, self.db.create_group("writers"))
        self.assertIn("bbs.club 0 1 y", (await c.multi("LIST"))[1])
        self.assertTrue((await c.post("Newsgroups: bbs.club\nSubject: x\n\nbody")).startswith("240"))
        # lesen verlangt das Lese-ACS: ein Konto mit zu niedriger Stufe sieht den Bereich nicht
        self.db.update_area("m", area, acs="s50")
        self.assertTrue((await c.cmd("GROUP bbs.club")).startswith("411"))


class FlowTests(Base):
    async def open_area(self, c):
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")

    async def test_download_and_upload_acs(self):
        put_file(self, self.db, 1, "locked.zip", b"data" * 100, self.sysop)
        self.db.update_area("f", 1, download_acs="g:leech", upload_acs="g:giver")
        c = await self.telnet_login("alice")
        await self.open_area(c)
        c.send("D")
        await c.expect("File number(s)")
        c.send("1" + ENTER)
        await c.expect("not allowed to do that")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        c.send("U")
        await c.expect("not allowed to do that")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_file(1)["downloads"], 0)

    async def test_admin_edits_area_acs_and_test_tool(self):
        gid = self.db.create_group("vips")
        self.db.add_to_group(self.alice, gid)
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        c.send("M")
        await c.expect("Message areas")
        await c.expect("Number to edit")
        c.send("1" + ENTER)
        await c.expect("ACS read: -")
        c.send("A")
        await c.expect("Access expression")
        c.send("s10 g:" + ENTER)
        await c.expect("Invalid expression")
        self.assertEqual(self.db.all_areas("m")[0]["acs"], "")
        c.send("A")
        await c.expect("Access expression")
        c.send("s10 g:vips" + ENTER)
        await c.expect("level >= 10 AND in group vips")
        self.assertEqual(self.db.all_areas("m")[0]["acs"], "s10 g:vips")
        c.send("P")
        await c.expect("Access expression")
        c.send("h8-18" + ENTER)
        await c.expect("hour 8-18")
        self.assertEqual(self.db.all_areas("m")[0]["post_acs"], "h8-18")
        c.send("A")
        await c.expect("Access expression")
        c.send("-" + ENTER)
        await c.expect("Expression removed")
        self.assertEqual(self.db.all_areas("m")[0]["acs"], "")
        c.send("Q")
        await c.expect("Number to edit")
        c.send(ENTER)
        await c.expect("Sysop Tools")
        # Prüfwerkzeug
        c.send("A")
        await c.expect("Access expressions")
        await c.expect("Expression to test")
        c.send("g:vips" + ENTER)
        await c.expect("Means:")
        await c.expect("in group vips")
        await c.expect("1")
        await c.expect("alice")
        await c.expect("Expression to test")
        c.send("s5 (" + ENTER)
        await c.expect("Invalid expression")
        await c.expect("Expression to test")
        c.send(ENTER)
        await c.expect("Sysop Tools")


if __name__ == "__main__":
    unittest.main()
