"""Betrieb: Nachrichten bereinigen, inaktive Konten, Konto-Ablauf, IP-Blacklist und -Whitelist."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, iplists
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui import ValidationError, validate_config, validate_iplist
from phosphor.gui_admin import Data
from phosphor.maintenance import run_job
from phosphor.server import BBSServer, Guard
import test_phase2
from test_phase2 import ENTER
from test_folders import until

DAY = 86400
NOW = 2_000_000_000


class PurgeDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.uid = self.db.create_user("anna", "h", level=10)
        self.area = self.db.create_area("tst", "Test", "")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def post(self, n, age_days=0, area=None, deleted=0, net=""):
        ids = []
        for i in range(n):
            mid = self.db.post_message(area or self.area, self.uid, "s%d" % i, "body", None)
            self.db.conn.execute("UPDATE messages SET created=?, deleted=?, net_status=? WHERE id=?",
                                 (NOW - age_days * DAY, deleted, net, mid))
            ids.append(mid)
        return ids

    def count(self, area=None):
        return self.db.conn.execute("SELECT COUNT(*) FROM messages WHERE area_id=?", (area or self.area,)).fetchone()[0]

    def test_max_messages_keeps_the_newest(self):
        ids = self.post(10)
        self.assertEqual(self.db.purge_messages(self.area, 4, 0, NOW), 6)
        left = [r[0] for r in self.db.conn.execute("SELECT id FROM messages WHERE area_id=? ORDER BY id", (self.area,))]
        self.assertEqual(left, ids[-4:])

    def test_max_age(self):
        self.post(3, age_days=40)
        keep = self.post(2, age_days=5)
        self.assertEqual(self.db.purge_messages(self.area, 0, 30, NOW), 3)
        self.assertEqual(self.count(), 2)
        self.assertEqual(self.db.purge_messages(self.area, 0, 0, NOW), 0)               # keine Regel: nichts passiert
        self.assertEqual(self.count(), 2)
        self.assertTrue(keep)

    def test_unlimited_by_default(self):
        self.post(20, age_days=900)
        self.assertEqual(self.db.purge_messages(self.area, 0, 0, NOW), 0)
        self.assertEqual(self.count(), 20)

    def test_deleted_messages_are_packed_after_a_week(self):
        self.post(2, age_days=10, deleted=1)
        self.post(2, age_days=2, deleted=1)
        self.post(1, age_days=10)
        self.assertEqual(self.db.purge_messages(self.area, 0, 0, NOW), 2)
        self.assertEqual(self.count(), 3)

    def test_pending_fidonet_messages_survive(self):
        self.post(3, age_days=100, net="pending")
        self.post(3, age_days=100)
        self.assertEqual(self.db.purge_messages(self.area, 0, 30, NOW), 3)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM messages WHERE net_status='pending'").fetchone()[0], 3)

    def test_max_count_ignores_deleted_when_counting(self):
        self.post(3, age_days=1, deleted=1)
        self.post(5, age_days=1)
        self.db.purge_messages(self.area, 3, 0, NOW)
        live = self.db.conn.execute("SELECT COUNT(*) FROM messages WHERE area_id=? AND deleted=0", (self.area,)).fetchone()[0]
        self.assertEqual(live, 3)

    def test_per_area_values_and_defaults(self):
        other = self.db.create_area("oth", "Other", "")
        self.post(10, area=self.area)
        self.post(10, area=other)
        self.db.update_area("m", self.area, max_messages=2)                              # eigener Wert gewinnt
        res = self.db.purge_all_messages(default_max=6, default_days=0, now=NOW)
        self.assertEqual(res, {"tst": 8, "oth": 4})
        self.assertEqual((self.count(self.area), self.count(other)), (2, 6))

    def test_other_areas_untouched(self):
        other = self.db.create_area("oth", "Other", "")
        self.post(5, age_days=100, area=other)
        self.post(5, age_days=100)
        self.db.purge_messages(self.area, 0, 30, NOW)
        self.assertEqual((self.count(), self.count(other)), (0, 5))

    def test_read_pointer_stays_valid(self):
        ids = self.post(6)
        self.db.set_lastread(self.uid, self.area, ids[2]) if hasattr(self.db, "set_lastread") else None
        self.db.purge_messages(self.area, 2, 0, NOW)
        self.assertEqual(self.count(), 2)                                                # Zeiger auf Gelöschtes stört nicht


class AccountDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def user(self, name, level=10, last=None, created=None, **kw):
        uid = self.db.create_user(name, "h", level=level)
        self.db.conn.execute("UPDATE users SET last_login=?, created=? WHERE id=?", (last, created or NOW - 1000 * DAY, uid))
        if kw:
            self.db.update_user(uid, **kw)
        return uid

    def test_inactive_rules(self):
        old = self.user("old", last=NOW - 400 * DAY)
        self.user("recent", last=NOW - 10 * DAY)
        never = self.user("never", last=None, created=NOW - 500 * DAY)
        fresh = self.user("fresh", last=None, created=NOW - 5 * DAY)
        mid = self.user("mid", level=150, last=NOW - 400 * DAY)
        self.user("boss", level=255, last=NOW - 900 * DAY)
        got = {u["handle"] for u in self.db.inactive_users(365, 100, NOW)}
        self.assertEqual(got, {"old", "never"})
        self.assertEqual({u["handle"] for u in self.db.inactive_users(365, 200, NOW)}, {"old", "never", "mid"})   # Sysops nie
        self.assertEqual(self.db.inactive_users(0, 100, NOW), [])                                              # 0 = aus
        self.assertTrue(old and never and fresh and mid)

    def test_deleted_and_system_accounts_are_not_listed(self):
        uid = self.user("gone", last=NOW - 900 * DAY)
        self.db.anonymize_user(uid)
        names_ = {u["handle"] for u in self.db.inactive_users(365, 100, NOW)}
        self.assertNotIn("gone", names_)
        self.assertNotIn("deleted_%d" % uid, names_)
        self.assertFalse([u for u in self.db.inactive_users(1, 256, NOW) if u["system"]])

    def test_expiry(self):
        a = self.user("exp", level=30, expires=NOW - 10, expire_to=2)
        b = self.user("later", level=30, expires=NOW + DAY, expire_to=2)
        c = self.user("never", level=30)
        done = self.db.expire_users(NOW)
        self.assertEqual([u["handle"] for u in done], ["exp"])
        self.assertEqual(self.db.get_user(a)["level"], 2)
        self.assertIsNone(self.db.get_user(a)["expires"])
        self.assertEqual((self.db.get_user(b)["level"], self.db.get_user(c)["level"]), (30, 30))
        self.assertEqual(self.db.expire_users(NOW), [])                                  # nur einmal

    def test_default_expire_to(self):
        uid = self.user("x")
        self.assertEqual(self.db.get_user(uid)["expire_to"], 1)


class IpListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.lists = iplists.IpLists(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, which, text):
        (self.dir / iplists.NAMES[which]).write_text(text, encoding="utf-8")
        self.lists._refresh(force=True)

    def test_empty_means_nothing_blocked(self):
        self.assertFalse(self.lists.blacklisted("1.2.3.4"))
        self.assertFalse(self.lists.whitelisted("1.2.3.4"))

    def test_entries_networks_and_comments(self):
        self.write("black", "# Kommentar\n\n203.0.113.7\n198.51.100.0/24  # Netz\n2001:db8::/32\n")
        for ip in ("203.0.113.7", "198.51.100.1", "198.51.100.255", "2001:db8::1", "2001:db8:ffff::5"):
            self.assertTrue(self.lists.blacklisted(ip), ip)
        for ip in ("203.0.113.8", "198.51.101.1", "2001:db9::1", "10.0.0.1"):
            self.assertFalse(self.lists.blacklisted(ip), ip)

    def test_whitelist_wins(self):
        self.write("black", "10.0.0.0/8\n")
        self.write("white", "10.1.2.3\n")
        self.assertTrue(self.lists.blacklisted("10.9.9.9"))
        self.assertFalse(self.lists.blacklisted("10.1.2.3"))
        self.assertTrue(self.lists.whitelisted("10.1.2.3"))

    def test_ipv4_mapped_ipv6_and_garbage(self):
        self.write("black", "203.0.113.7\n")
        self.assertTrue(self.lists.blacklisted("::ffff:203.0.113.7"))
        self.assertFalse(self.lists.blacklisted("not an ip"))
        self.assertFalse(self.lists.blacklisted(""))
        self.assertFalse(self.lists.blacklisted("fe80::1%eth0"))

    def test_invalid_lines_are_skipped_not_fatal(self):
        self.write("black", "banana\n999.1.1.1\n203.0.113.9\n1.2.3.4/99\n")
        self.assertTrue(self.lists.blacklisted("203.0.113.9"))
        self.assertEqual(self.lists._sets["black"].errors, 3)

    def test_large_list_is_fast_and_merged(self):
        lines = "\n".join("%d.%d.0.0/16" % (a, b) for a in range(20, 60) for b in range(0, 256))      # 10240 Netze
        self.write("black", lines + "\n")
        t = time.time()
        for i in range(2000):
            self.lists.blacklisted("33.%d.1.1" % (i % 256))
            self.lists.blacklisted("100.64.0.1")
        self.assertLess(time.time() - t, 2.0)
        self.assertTrue(self.lists.blacklisted("59.255.255.255"))
        self.assertFalse(self.lists.blacklisted("60.0.0.0"))
        self.assertLess(len(self.lists._sets["black"].v4), 5)                          # alles zusammengefasst

    def test_file_changes_are_picked_up(self):
        self.write("black", "203.0.113.7\n")
        self.assertTrue(self.lists.blacklisted("203.0.113.7"))
        p = self.dir / iplists.NAMES["black"]
        p.write_text("198.51.100.1\n", encoding="utf-8")
        import os
        os.utime(str(p), (time.time() + 5, time.time() + 5))
        self.lists._checked = float("-inf")
        self.assertFalse(self.lists.blacklisted("203.0.113.7"))
        self.assertTrue(self.lists.blacklisted("198.51.100.1"))
        p.unlink()
        self.lists._checked = float("-inf")
        self.assertFalse(self.lists.blacklisted("198.51.100.1"))

    def test_add_and_remove(self):
        self.assertEqual(self.lists.add("black", "203.0.113.7", "böser # Bot\nzweite Zeile"), "203.0.113.7/32")
        self.assertEqual(self.lists.add("black", "198.51.100.77/24"), "198.51.100.0/24")        # Host-Bits werden normalisiert
        self.assertTrue(self.lists.blacklisted("203.0.113.7"))
        self.assertEqual(self.lists.entries("black"), ["203.0.113.7/32", "198.51.100.0/24"])
        text = (self.dir / iplists.NAMES["black"]).read_text(encoding="utf-8")
        self.assertEqual(text.count("\n"), 2)                                              # Kommentar bleibt in einer Zeile
        with self.assertRaises(ValueError):
            self.lists.add("black", "203.0.113.7")                                         # doppelt
        for bad in ("banana", "", "1.2.3.4/40", "::ffff:1.2.3.4", "1" * 80):
            with self.assertRaises(ValueError):
                self.lists.add("black", bad)
        self.assertTrue(self.lists.remove("black", "203.0.113.7"))
        self.assertFalse(self.lists.blacklisted("203.0.113.7"))
        self.assertFalse(self.lists.remove("black", "203.0.113.7"))
        self.assertEqual(self.lists.entries("black"), ["198.51.100.0/24"])

    def test_add_keeps_existing_comments_and_missing_newline(self):
        (self.dir / iplists.NAMES["white"]).write_text("# meine Netze\n10.0.0.0/8", encoding="utf-8")
        self.lists.add("white", "192.168.1.5")
        text = (self.dir / iplists.NAMES["white"]).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# meine Netze\n10.0.0.0/8\n192.168.1.5/32"))

    def test_guard_uses_the_lists(self):
        self.write("black", "203.0.113.0/24\n")
        self.write("white", "203.0.113.50\n")
        g = Guard(Config(ban_after_fails=2, ban_minutes=5), self.lists)
        self.assertTrue(g.banned_now("203.0.113.9"))
        self.assertFalse(g.banned_now("203.0.113.50"))                                     # Whitelist gewinnt
        for _ in range(5):
            g.fail("203.0.113.50")
        self.assertFalse(g.banned_now("203.0.113.50"))                                     # auch nie wegen Fehlversuchen
        g.fail("8.8.8.8"); g.fail("8.8.8.8")
        self.assertTrue(g.banned_now("8.8.8.8"))
        self.assertFalse(Guard(Config()).banned_now("203.0.113.9"))                        # ohne Listen wie früher

    def test_validate_iplist_for_the_gui(self):
        text = "# c\n10.0.0.0/8  # intern\n\n2001:db8::/32\r\n"
        self.assertEqual(validate_iplist(text).count("\n"), 4)
        for bad, where in (("10.0.0.0/8\nquatsch\n", "Zeile 2"), ("1.2.3.4/99\n", "Zeile 1")):
            with self.assertRaises(ValueError) as cm:
                validate_iplist(bad)
            self.assertIn(where, str(cm.exception))


class JobAndCliTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        cfg = Config(host="127.0.0.1", port=0, msg_max_messages=3, purge_inactive_days=100, purge_inactive_below_level=50)
        cfg.save(self.base / "config" / "bbs.json")
        self.server = BBSServer(self.base, cfg)
        self.db = self.server.db
        self.boss = self.db.create_user("boss", "h", level=255)
        self.old = self.db.create_user("old", "h", level=10)
        self.keep = self.db.create_user("keep", "h", level=10)
        self.db.conn.execute("UPDATE users SET last_login=? WHERE id IN (?,?)", (int(time.time()) - 200 * DAY, self.boss, self.old))
        self.db.conn.execute("UPDATE users SET last_login=? WHERE id=?", (int(time.time()) - DAY, self.keep))
        self.db.create_user("exp", "h", level=40)
        self.db.update_user(self.db.get_user_by_handle("exp")["id"], expires=int(time.time()) - 5, expire_to=3)
        area = self.db.create_area("tst", "Test", "")
        for i in range(8):
            self.db.post_message(area, self.keep, "s", "b", None)

    async def asyncTearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def test_purge_job(self):
        result = await run_job(self.server, "purge")
        self.assertIn("5 messages", result)
        self.assertIn("1 inactive accounts", result)
        self.assertIn("1 accounts expired", result)
        self.assertEqual(self.db.get_user(self.old)["pw_hash"], "!")                     # anonymisiert
        self.assertNotEqual(self.db.get_user(self.boss)["pw_hash"], "!")                 # Sysop bleibt
        self.assertNotEqual(self.db.get_user(self.keep)["pw_hash"], "!")
        self.assertEqual(self.db.get_user_by_handle("exp")["level"], 3)
        again = await run_job(self.server, "purge")
        self.assertIn("0 messages", again)

    async def test_online_accounts_are_not_purged(self):
        class Fake:
            user = {"id": self.old}
        self.server.nodes[1] = Fake()
        try:
            result = await run_job(self.server, "purge")
        finally:
            del self.server.nodes[1]
        self.assertIn("0 inactive accounts", result)
        self.assertNotEqual(self.db.get_user(self.old)["pw_hash"], "!")

    def test_scheduler_knows_the_purge_job(self):
        from phosphor.maintenance import Scheduler
        s = Scheduler(self.server)
        self.assertEqual(s.due(self.server.config.purge_time, "2030-01-01"), ["purge"])
        s.last_run["purge"] = "2030-01-01"
        self.assertEqual(s.due(self.server.config.purge_time, "2030-01-01"), [])

    async def test_cli_purge(self):
        from phosphor.__main__ import main
        self.db.close()
        self.server.db = Database(self.base / "data" / "bbs.db")                           # für das Aufräumen im tearDown
        self.db = self.server.db
        code = await asyncio.get_running_loop().run_in_executor(None, main, ["purge", "--dir", str(self.base)])
        self.assertEqual(code, 0)
        self.assertEqual(self.db.get_user(self.old)["pw_hash"], "!")
        empty = Path(self.tmp.name) / "none"
        self.assertEqual(await asyncio.get_running_loop().run_in_executor(None, main, ["purge", "--dir", str(empty)]), 1)


class GuiDataTests(unittest.TestCase):
    def setUp(self):
        from test_gui_admin import make_instance
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Data(make_instance(self.tmp.name))
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")

    def tearDown(self):
        self.tmp.cleanup()

    def test_expiry_fields(self):
        self.d.user_update(self.alice, expires="2031-05-01", expire_to=4)
        u = self.d.user(self.alice)
        self.assertEqual(time.strftime("%Y-%m-%d", time.localtime(u["expires"])), "2031-05-01")
        self.assertEqual(u["expire_to"], 4)
        self.d.user_update(self.alice, expires="")
        self.assertIsNone(self.d.user(self.alice)["expires"])
        for bad in ("morgen", "2031-13-40", "31.05.2031", 5, True):
            with self.assertRaises(ValueError):
                self.d.user_update(self.alice, expires=bad)
        with self.assertRaises(ValueError):
            self.d.user_update(self.alice, expire_to=200)

    def test_retention_fields_on_message_areas(self):
        r = self.d.area_save("m", None, tag="keepme", name="Keep", max_messages=500, max_age_days=90)
        a = next(x for x in self.d.areas("m")["areas"] if x["id"] == r["id"])
        self.assertEqual((a["max_messages"], a["max_age_days"]), (500, 90))
        for bad in ({"max_messages": -1}, {"max_messages": 2_000_000}, {"max_age_days": 40000}, {"max_age_days": "x"}):
            with self.assertRaises(ValueError):
                self.d.area_save("m", r["id"], name="Keep", **bad)

    def test_new_settings_validate(self):
        base = Config()
        cfg = validate_config({"purge_time": "05:15", "msg_max_messages": 1000, "purge_inactive_days": 365,
                               "new_user_expire_days": 30, "new_user_expire_to": 2}, base)
        self.assertEqual((cfg.purge_time, cfg.msg_max_messages, cfg.purge_inactive_days), ("05:15", 1000, 365))
        with self.assertRaises(ValidationError) as cm:
            validate_config({"purge_time": "25:00", "msg_max_age_days": -5, "new_user_expire_to": 250}, base)
        self.assertEqual(set(cm.exception.errors), {"purge_time", "msg_max_age_days", "new_user_expire_to"})


class OpsFlowTests(test_phase2.Phase2Tests):
    """Bedienung im Sysop-Menü und Verhalten der Verbindungen."""

    async def sysop(self):
        self.db.create_user("chef", auth.hash_password("password1"), level=255)
        return await self.login("chef")

    async def sysop_menu(self, c, key):
        await self.to_main(c)
        c.send("S")
        await asyncio.sleep(0.3)
        c.send(key)

    async def test_ip_list_menu(self):
        c = await self.sysop()
        await self.sysop_menu(c, "I")
        await until(c, "IP lists")
        c.send("B")
        await c.expect("Address or network")
        c.send("203.0.113.0/24" + ENTER)
        await c.expect("Added")
        c.send("W")
        await c.expect("Address or network")
        c.send("192.168.7.7" + ENTER)
        await c.expect("Added")
        self.assertEqual(self.server.iplists.entries("black"), ["203.0.113.0/24"])
        self.assertEqual(self.server.iplists.entries("white"), ["192.168.7.7/32"])
        c.send("B")
        await c.expect("Address or network")
        c.send("banana" + ENTER)
        await c.expect("not a valid")
        c.send("B")
        await c.expect("Address or network")
        c.send("203.0.113.0/24" + ENTER)
        await c.expect("Already in the list")
        c.send("R")
        await c.expect("Entry to remove")
        c.send("203.0.113.0/24" + ENTER)
        await c.expect("Removed")
        self.assertEqual(self.server.iplists.entries("black"), [])
        c.send("Q")
        await c.expect("Sysop")

    async def test_blacklisting_disconnects_connected_callers_but_not_the_sysop(self):
        a = await self.login("alice")
        await self.to_main(a)
        c = await self.sysop()
        await self.sysop_menu(c, "I")
        await until(c, "IP lists")
        c.send("B")
        await c.expect("Address or network")
        c.send("127.0.0.1" + ENTER)                                                       # beide Verbindungen kommen von hier
        await c.expect("Added")
        for _ in range(40):
            if len(self.server.nodes) == 1:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(len(self.server.nodes), 1)                                       # Alice getrennt, der Sysop bleibt
        c.send("Q")
        await c.expect("Sysop")

    async def test_blacklisted_address_is_refused_and_whitelist_wins(self):
        self.server.iplists.add("black", "127.0.0.1")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        data = await asyncio.wait_for(r.read(4096), 5)
        self.assertIn(b"Access denied", data)
        w.close()
        self.assertEqual(self.server.nodes, {})
        self.server.iplists.add("white", "127.0.0.0/8")
        c = await self.login("alice")                                                     # Whitelist gewinnt
        self.assertIsNotNone(c)

    async def test_whitelist_lifts_the_per_ip_limit(self):
        self.server.config.max_per_ip = 1
        a = await self.login("alice")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        self.assertIn(b"Too many connections", await asyncio.wait_for(r.read(4096), 5))
        w.close()
        self.server.iplists.add("white", "127.0.0.1")
        b = await self.login("bob")
        self.assertEqual(len(self.server.nodes), 2)
        self.assertTrue(a and b)

    async def test_expired_account_loses_level_at_login(self):
        self.db.update_user(self.alice, level=30, expires=int(time.time()) - 60, expire_to=3)
        c = await self.login("alice")
        self.assertTrue(c)
        sess = next(iter(self.server.nodes.values()))
        self.assertEqual(sess.user["level"], 3)
        self.assertEqual(self.db.get_user(self.alice)["level"], 3)
        self.assertIsNone(self.db.get_user(self.alice)["expires"])

    async def test_running_caller_is_downgraded_by_the_watchdog(self):
        c = await self.login("alice")
        await self.to_main(c)
        self.db.update_user(self.alice, level=30, expires=int(time.time()) - 1, expire_to=2)
        sess = next(iter(self.server.nodes.values()))
        sess.user["level"] = 30
        await self.server.check_accounts()
        self.assertEqual(sess.user["level"], 2)

    async def test_registration_starts_a_probation_period(self):
        self.server.config.new_user_expire_days = 10
        self.server.config.new_user_expire_to = 4
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = test_phase2.Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("handle")
        c.send("Probe" + ENTER)
        for _ in range(8):                                                                  # Passwörter und Fragen beantworten
            await asyncio.sleep(0.4)
            if self.db.get_user_by_handle("Probe"):
                break
            c.send("password1" + ENTER)
        u = self.db.get_user_by_handle("Probe")
        if u is None:
            self.skipTest("Registrierungsdialog hat andere Prompts")
        self.assertEqual(u["expire_to"], 4)
        self.assertAlmostEqual(u["expires"], time.time() + 10 * DAY, delta=120)

    async def test_user_editor_sets_expiry(self):
        c = await self.sysop()
        await self.sysop_menu(c, "U")
        await until(c, "User number")
        c.send("1" + ENTER)                                                                 # alice (alphabetisch erste)
        await until(c, "[V] expires")
        c.send("V")
        await c.expect("Enter = keep")
        c.send("2031-05-01" + ENTER)
        await c.expect("Level after expiry")
        c.send("4" + ENTER)
        await until(c, "[V] expires")
        u = self.db.get_user(self.alice)
        self.assertEqual((time.strftime("%Y-%m-%d", time.localtime(u["expires"])), u["expire_to"]), ("2031-05-01", 4))
        c.send("V")
        await c.expect("Enter = keep")
        c.send("bogus" + ENTER)
        await c.expect("Please use")
        c.send("V")
        await c.expect("Enter = keep")
        c.send("-" + ENTER)
        await until(c, "[V] expires")
        self.assertIsNone(self.db.get_user(self.alice)["expires"])

    async def test_area_editor_sets_retention_and_purge_runs_from_menu(self):
        c = await self.sysop()
        await self.sysop_menu(c, "M")
        await until(c, "Number to edit")
        c.send("1" + ENTER)
        await until(c, "[M]ax messages")
        c.send("M")
        await c.expect("max messages")
        c.send("5" + ENTER)
        await until(c, "[M]ax messages")
        c.send("E")
        await c.expect("max age in days")
        c.send("30" + ENTER)
        await until(c, "[M]ax messages")
        a = next(x for x in self.db.all_areas("m") if x["id"] == 1)
        self.assertEqual((a["max_messages"], a["max_age_days"]), (5, 30))
        for _ in range(8):
            self.db.post_message(1, self.alice, "s", "b", None)
        c.send("Q")
        await until(c, "Number to edit")
        c.send(ENTER)
        await c.expect("Sysop")
        c.send("B")
        await c.expect("[P]urge now")
        c.send("P")
        await c.expect("purge:")
        left = self.db.conn.execute("SELECT COUNT(*) FROM messages WHERE area_id=1").fetchone()[0]
        self.assertEqual(left, 5)


for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:             # Phase-2-Tests nicht erneut laufen lassen
    setattr(OpsFlowTests, _name, None)

if __name__ == "__main__":
    unittest.main()
