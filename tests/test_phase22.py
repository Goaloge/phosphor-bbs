"""Voting Booth (Umfragen) und BBS-Liste."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.db import Database, MIGRATIONS
from phosphor.extras import valid_host
from test_folders import until
from test_phase5a import Base, Client, ENTER


class HostTests(unittest.TestCase):
    def test_valid_and_invalid_hosts(self):
        for good in ("example.com", "a-b.example.org", "localhost", "192.168.1.5", "::1", "bbs.example.com.", "BBS.Example.COM",
                     "x" * 63 + ".de"):
            self.assertTrue(valid_host(good), good)
        for bad in ("", " ", "-a.com", "a-.com", "a..b", "a_b.com", "1.2.3", "999.1.1.1", "a b.com", "x" * 64 + ".com",
                    "http://x.com", "x.com:23", "evil|1.com", "bü.de", "x.com/path", "a" * 254, "\x1b[31m.com"):
            self.assertFalse(valid_host(bad), repr(bad))


class PollDbTests(Base):
    async def test_create_validates_option_count(self):
        db = self.db
        for options in ([], ["only"], ["x%d" % n for n in range(11)]):
            with self.assertRaises(ValueError):
                db.create_poll("Q?", options)
        self.assertEqual(db.list_polls(255, self.sysop), [])                       # nichts halb angelegt
        pid = db.create_poll("Q?", ["a", "b"])
        self.assertEqual([o["text"] for o in db.poll_options(pid)], ["a", "b"])
        self.assertEqual(len(db.poll_options(db.create_poll("Q10", ["x%d" % n for n in range(10)]))), 10)

    async def test_visibility_by_level_and_order(self):
        db = self.db
        open1 = db.create_poll("one", ["a", "b"])
        hidden = db.create_poll("vip", ["a", "b"], min_level=50)
        closed = db.create_poll("old", ["a", "b"])
        db.set_poll_closed(closed, True)
        open2 = db.create_poll("two", ["a", "b"])
        mine = [p["id"] for p in db.list_polls(10, self.alice)]
        self.assertEqual(mine, [open2, open1, closed])                             # offene zuerst, neueste vorn
        self.assertNotIn(hidden, mine)
        self.assertIn(hidden, [p["id"] for p in db.list_polls(255, self.sysop)])

    async def test_vote_rules(self):
        db = self.db
        pid = db.create_poll("Q?", ["a", "b"])
        other = db.create_poll("Q2?", ["c", "d"])
        a, b = [o["id"] for o in db.poll_options(pid)]
        foreign = db.poll_options(other)[0]["id"]
        self.assertEqual(db.poll_vote(pid, self.alice, foreign, 10), "option")       # Antwort einer anderen Umfrage
        self.assertEqual(db.poll_vote(pid, self.alice, 99999, 10), "option")
        self.assertEqual(db.poll_vote(99999, self.alice, a, 10), "gone")
        self.assertIsNone(db.poll_voted(pid, self.alice))
        self.assertEqual(db.poll_vote(pid, self.alice, a, 10), "ok")
        self.assertEqual(db.poll_vote(pid, self.alice, b, 10), "voted")              # nur eine Stimme
        self.assertEqual(db.poll_voted(pid, self.alice), a)
        self.assertEqual(db.poll_vote(pid, self.sysop, b, 255), "ok")
        self.assertEqual({o["id"]: o["votes"] for o in db.poll_options(pid)}, {a: 1, b: 1})
        db.set_poll_closed(pid, True)
        carol = db.create_user("carol", "h", level=10)
        self.assertEqual(db.poll_vote(pid, carol, a, 10), "closed")
        db.set_poll_closed(pid, False)
        self.assertEqual(db.poll_vote(pid, carol, a, 10), "ok")
        vip = db.create_poll("vip", ["a", "b"], min_level=50)
        self.assertEqual(db.poll_vote(vip, self.alice, db.poll_options(vip)[0]["id"], 10), "level")
        self.assertEqual(db.poll_vote(vip, self.sysop, db.poll_options(vip)[0]["id"], 255), "ok")

    async def test_unvoted_and_delete(self):
        db = self.db
        p1 = db.create_poll("one", ["a", "b"])
        p2 = db.create_poll("two", ["a", "b"])
        db.create_poll("vip", ["a", "b"], min_level=50)
        self.assertEqual(db.unvoted_polls(10, self.alice), 2)
        db.poll_vote(p1, self.alice, db.poll_options(p1)[0]["id"], 10)
        self.assertEqual(db.unvoted_polls(10, self.alice), 1)
        db.set_poll_closed(p2, True)
        self.assertEqual(db.unvoted_polls(10, self.alice), 0)                        # geschlossene zählen nicht
        db.delete_poll(p1)
        self.assertIsNone(db.get_poll(p1))
        self.assertEqual(db.conn.execute("SELECT COUNT(*) FROM poll_votes WHERE poll_id=?", (p1,)).fetchone()[0], 0)
        self.assertEqual(db.conn.execute("SELECT COUNT(*) FROM poll_options WHERE poll_id=?", (p1,)).fetchone()[0], 0)


class BbsListDbTests(Base):
    async def test_add_duplicates_and_status(self):
        db = self.db
        one = db.add_bbs("Zeta Box", "Zeta.Example.com", 23, "Zed", "Mystic", "alt", self.alice, "pending")
        self.assertIsNotNone(one)
        self.assertIsNone(db.add_bbs("Anders", "zeta.example.com", 23, "", "", "", self.alice, "ok"))   # Host ohne Groß/Klein
        self.assertIsNotNone(db.add_bbs("Anders", "zeta.example.com", 2323, "", "", "", self.alice, "ok"))
        self.assertEqual(db.count_bbs(), 2)
        self.assertEqual(db.count_bbs("pending", self.alice), 1)
        self.assertEqual(db.count_bbs("pending", self.sysop), 0)
        self.assertEqual([b["name"] for b in db.list_bbs("ok")], ["Anders"])
        db.set_bbs_status(one, "ok")
        self.assertEqual([b["name"] for b in db.list_bbs("ok")], ["Anders", "Zeta Box"])       # nach Name sortiert
        self.assertEqual(db.list_bbs("ok")[1]["adder"], "alice")
        db.delete_bbs(one)
        self.assertIsNone(db.get_bbs(one))

    async def test_search_folds_case_and_umlauts(self):
        db = self.db
        db.add_bbs("Grüne Box", "gruen.example.org", 23, "Jürgen", "Synchronet", "Retro und mehr", self.alice, "ok")
        db.add_bbs("Zweite", "zwei.example.org", 23, "", "Mystic", "", self.alice, "ok")
        names = lambda q: [b["name"] for b in db.list_bbs("ok", q)]
        self.assertEqual(names("GRÜNE"), ["Grüne Box"])
        self.assertEqual(names("jürgen"), ["Grüne Box"])
        self.assertEqual(names("mystic"), ["Zweite"])
        self.assertEqual(names("example.org"), ["Grüne Box", "Zweite"])
        self.assertEqual(names("nichts"), [])
        self.assertEqual(len(names("   ")), 2)

    async def test_stats_count_polls_and_approved_bbs(self):
        self.db.create_poll("Q?", ["a", "b"])
        self.db.add_bbs("A", "a.example.com", 23, "", "", "", None, "ok")
        self.db.add_bbs("B", "b.example.com", 23, "", "", "", None, "pending")
        st = self.db.stats()
        self.assertEqual((st["polls"], st["bbs_list"]), (1, 1))


class RelayHeloTests(unittest.TestCase):
    """Der EHLO-Name kommt aus der Konfiguration. smtplib darf nie socket.getfqdn() fragen (kann bei kaputtem DNS 30 s hängen)."""

    def send(self, domain):
        from unittest import mock
        from phosphor import mailgw
        from phosphor.config import Config
        cfg = Config(gateway_domain=domain, relay_host="127.0.0.1", relay_port=2525, relay_from="bbs@example.org", relay_starttls=False)
        seen = {}

        class Fake(object):
            def __init__(self, host, port, **kw):
                seen.update(kw)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def send_message(self, msg):
                seen["sent"] = True

        with mock.patch.object(mailgw.smtplib, "SMTP", Fake):
            mailgw.send_via_relay(cfg, "x@example.com", "Hi", "Body", "a@bbs.test", "alice")
        return seen

    def test_domain_is_used_as_ehlo_name(self):
        seen = self.send("bbs.example.org")
        self.assertEqual(seen["local_hostname"], "bbs.example.org")
        self.assertTrue(seen["sent"])

    def test_missing_or_odd_domain_falls_back_to_localhost(self):
        for domain in ("", "bad domain", "evil\r\nRCPT TO:<x@y>", "x" * 300):
            self.assertEqual(self.send(domain)["local_hostname"], "localhost", repr(domain))


class MigrationTests(unittest.TestCase):
    def test_migration_14_upgrades_an_existing_database(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = sqlite3.connect(str(path), isolation_level=None)
            for sql in MIGRATIONS[:13]:
                con.executescript(sql)
            con.execute("PRAGMA user_version=13")
            con.close()
            db = Database(path)
            try:
                self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
                self.assertGreaterEqual(len(MIGRATIONS), 14)
                pid = db.create_poll("Q?", ["a", "b"])
                self.assertEqual(len(db.poll_options(pid)), 2)
                self.assertIsNotNone(db.add_bbs("X", "x.example.com", 23, "", "", "", None, "ok"))
            finally:
                db.close()


class PollFlowTests(Base):
    async def goto(self, c, key, expect):
        c.send(key)
        await c.expect(expect)

    async def test_vote_and_see_results(self):
        pid = self.db.create_poll("Lieblingsfarbe?", ["Rot", "Gruen", "Blau"])
        c = await self.telnet_login("alice")
        await self.goto(c, "V", "Voting Booth")
        await c.expect("Lieblingsfarbe?")
        await c.expect("new")                                                         # noch nicht abgestimmt
        c.send("1" + ENTER)
        await c.expect("Rot")
        await c.expect("Blau")
        await c.expect("Your answer")
        c.send("2" + ENTER)
        await c.expect("your vote counts")
        shown = await until(c, "press any key")
        self.assertIn("100%", shown)
        self.assertIn("1 vote(s)", shown)
        c.send(" ")
        await c.expect("Poll (number")
        c.send(ENTER)
        await c.expect("Main Menu")
        self.assertEqual(self.db.poll_voted(pid, self.alice), self.db.poll_options(pid)[1]["id"])
        c.send("V")                                                                   # zweiter Besuch: gleich das Ergebnis
        await c.expect("Poll (number")
        c.send("1" + ENTER)
        shown = await until(c, "press any key")
        self.assertNotIn("Your answer", shown)
        self.assertIn("100%", shown)

    async def test_results_only_does_not_vote(self):
        pid = self.db.create_poll("Q?", ["a", "b"])
        c = await self.telnet_login("alice")
        await self.goto(c, "V", "Poll (number")
        c.send("1" + ENTER)
        await c.expect("Your answer")
        c.send("0" + ENTER)
        shown = await until(c, "press any key")
        self.assertIn("0 vote(s)", shown)
        self.assertIsNone(self.db.poll_voted(pid, self.alice))

    async def test_wrong_input_changes_nothing(self):
        pid = self.db.create_poll("Q?", ["a", "b"])
        c = await self.telnet_login("alice")
        await self.goto(c, "V", "Poll (number")
        c.send("7" + ENTER)                                                           # keine Umfrage 7: zurück ins Menü
        await c.expect("Main Menu")
        c.send("V")
        await c.expect("Poll (number")
        c.send("1" + ENTER)
        await c.expect("Your answer")
        c.send("9" + ENTER)                                                           # keine Antwort 9
        await c.expect("Poll (number")                                                # gleich wieder die Liste, keine Pause
        self.assertIsNone(self.db.poll_voted(pid, self.alice))

    async def test_closed_poll_shows_results_without_voting(self):
        pid = self.db.create_poll("Q?", ["a", "b"])
        self.db.poll_vote(pid, self.sysop, self.db.poll_options(pid)[0]["id"], 255)
        self.db.set_poll_closed(pid, True)
        c = await self.telnet_login("alice")
        await self.goto(c, "V", "Poll (number")
        c.send("1" + ENTER)
        shown = await until(c, "press any key")
        self.assertIn("closed", shown)
        self.assertIn("100%", shown)
        self.assertNotIn("Your answer", shown)

    async def test_login_hint_only_for_open_unvoted_polls(self):
        self.db.create_poll("Q?", ["a", "b"])
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)       # von Hand anmelden, um die Hinweiszeile zu sehen
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("1 poll(s) you have not voted")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("V")
        await c.expect("Poll (number")
        c.send("1" + ENTER)
        await c.expect("Your answer")
        c.send("1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Poll (number")
        c.send(ENTER)
        await c.expect("Main Menu")
        c.send("Q")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)       # nach der Stimme kein Hinweis mehr
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        shown = await until(c, "press any key")
        self.assertNotIn("not voted", shown)

    async def test_user_text_cannot_inject_pipe_codes(self):
        self.db.create_poll("A|15B?", ["x|10y", "z"])
        c = await self.telnet_login("alice")
        await self.goto(c, "V", "Poll (number")
        c.send("1" + ENTER)
        shown = await until(c, "Your answer")
        self.assertIn("A|15B?", shown)
        self.assertIn("x|10y", shown)

    async def test_sysop_creates_closes_and_deletes_polls(self):
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop")
        await self.goto(c, "V", "Manage polls")
        await c.expect("Enter = back")
        c.send("N" + ENTER)
        await c.expect("Question")
        c.send("Pipe|14 oder Tabs?" + ENTER)
        for n, text in enumerate(("Pipes", "Tabs"), 1):
            await c.expect("Answer %d" % n)
            c.send(text + ENTER)
        await c.expect("Answer 3")
        c.send(ENTER)
        await c.expect("Minimum level")
        c.send("20" + ENTER)
        await c.expect("Poll created")
        polls = self.db.list_polls(255, self.sysop)
        self.assertEqual(len(polls), 1)
        self.assertEqual((polls[0]["question"], polls[0]["min_level"]), ("Pipe/14 oder Tabs?", 20))
        self.assertEqual([o["text"] for o in self.db.poll_options(polls[0]["id"])], ["Pipes", "Tabs"])
        await c.expect("Enter = back")
        c.send("C1" + ENTER)
        await c.expect("Enter = back")
        self.assertEqual(self.db.get_poll(polls[0]["id"])["closed"], 1)
        c.send("C1" + ENTER)
        await c.expect("Enter = back")
        self.assertEqual(self.db.get_poll(polls[0]["id"])["closed"], 0)
        c.send("D1" + ENTER)
        await c.expect("Delete poll")
        c.send("n")
        await c.expect("Enter = back")
        self.assertIsNotNone(self.db.get_poll(polls[0]["id"]))
        c.send("D1" + ENTER)
        await c.expect("Delete poll")
        c.send("y")
        await c.expect("Deleted")
        self.assertIsNone(self.db.get_poll(polls[0]["id"]))

    async def test_poll_with_one_answer_is_refused(self):
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop")
        await self.goto(c, "V", "Enter = back")
        c.send("N" + ENTER)
        await c.expect("Question")
        c.send("Nur eine?" + ENTER)
        await c.expect("Answer 1")
        c.send("einzige" + ENTER)
        await c.expect("Answer 2")
        c.send(ENTER)
        await c.expect("at least two answers")
        self.assertEqual(self.db.list_polls(255, self.sysop), [])


class BbsFlowTests(Base):
    async def goto(self, c, key, expect):
        c.send(key)
        await c.expect(expect)

    async def add(self, c, name, host, port="", sysop="", software="", desc="", upto=None):
        """BBS vorschlagen. `upto`: nach dieser Eingabe aufhören (der Server bricht dort ab)."""
        c.send("A" + ENTER)
        for prompt, value in (("Name of the BBS", name), ("Address", host), ("Telnet port", port),
                              ("Sysop (optional)", sysop), ("Software", software), ("Short description", desc)):
            await c.expect(prompt)
            c.send(value + ENTER)
            if prompt == upto:
                return

    async def test_user_suggests_sysop_approves_everyone_sees(self):
        c = await self.telnet_login("alice")
        await self.goto(c, "B", "BBS list")
        await c.expect("No entries")
        await self.add(c, "Retro|15Box", "Retro.Example.com", "2323", "Rudi", "Mystic", "Alles retro")
        await c.expect("sysop will review")
        rows = self.db.list_bbs("pending")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["name"], rows[0]["host"], rows[0]["port"], rows[0]["added_by"]),
                         ("Retro/15Box", "retro.example.com", 2323, self.alice))
        await c.expect("BBS list")
        self.assertEqual(self.db.list_bbs("ok"), [])                                  # noch nicht sichtbar
        await c.expect("Number = details")
        c.send("Q" + ENTER)
        await c.expect("Main Menu")
        c.send("Q")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)       # von Hand anmelden, um den Sysop-Hinweis zu sehen
        s = Client(r, w)
        await s.expect("Language")
        s.send("E")
        await s.expect("Choose")
        s.send("3")
        await s.expect("Handle")
        s.send("sysop" + ENTER)
        await s.expect("Password")
        s.send("password1" + ENTER)
        await s.expect("1 BBS suggestion(s) waiting")
        await s.expect("press any key")
        s.send(" ")
        await s.expect("Main Menu")
        s.send("S")
        await s.expect("Sysop")
        await self.goto(s, "K", "Manage BBS list")
        await s.expect("Retro/15Box")
        await s.expect("Enter = back")
        s.send("A1" + ENTER)
        await s.expect("Approved")
        self.assertEqual(len(self.db.list_bbs("ok")), 1)
        c2 = await self.telnet_login("alice")
        await self.goto(c2, "B", "Retro/15Box")
        await c2.expect("Number = details")
        c2.send("1" + ENTER)
        shown = await until(c2, "press any key")
        for text in ("retro.example.com:2323", "Rudi", "Mystic", "Alles retro", "alice"):
            self.assertIn(text, shown)

    async def test_validation_and_duplicates(self):
        self.db.add_bbs("Alt", "alt.example.com", 23, "", "", "", None, "ok")
        c = await self.telnet_login("alice")
        await self.goto(c, "B", "BBS list")
        await self.add(c, "Kaputt", "not a host", upto="Address")
        await c.expect("not a valid address")
        await c.expect("Number = details")
        await self.add(c, "Kaputt", "ok.example.com", "99999", upto="Telnet port")
        await c.expect("between 1 and 65535")
        await c.expect("Number = details")
        await self.add(c, "Kaputt", "ok.example.com", "abc", upto="Telnet port")
        await c.expect("between 1 and 65535")
        await c.expect("Number = details")
        await self.add(c, "Doppelt", "ALT.example.com", "23")
        await c.expect("already in the list")
        await c.expect("Number = details")
        self.assertEqual(self.db.count_bbs(), 1)

    async def test_default_port_and_empty_name_cancels(self):
        c = await self.telnet_login("alice")
        await self.goto(c, "B", "BBS list")
        c.send("A" + ENTER)
        await c.expect("Name of the BBS")
        c.send(ENTER)
        await c.expect("Number = details")
        self.assertEqual(self.db.count_bbs(), 0)
        await self.add(c, "Standard", "std.example.com")
        await c.expect("sysop will review")
        self.assertEqual(self.db.list_bbs("pending")[0]["port"], 23)

    async def test_pending_cap_per_user(self):
        for n in range(5):
            self.db.add_bbs("B%d" % n, "b%d.example.com" % n, 23, "", "", "", self.alice, "pending")
        c = await self.telnet_login("alice")
        await self.goto(c, "B", "BBS list")
        c.send("A" + ENTER)
        await c.expect("already have 5 suggestions")
        self.assertEqual(self.db.count_bbs(), 5)

    async def test_search_and_paging(self):
        for n in range(15):
            self.db.add_bbs("Box %02d" % n, "h%02d.example.com" % n, 23, "", "Mystic" if n == 7 else "", "", None, "ok")
        c = await self.telnet_login("alice")
        await self.goto(c, "B", "page 1/2")
        await c.expect("Box 11")
        await c.expect("Number = details")
        c.send("N" + ENTER)
        shown = await until(c, "Number = details")
        self.assertIn("page 2/2", shown)
        self.assertIn("Box 14", shown)
        c.send("S mystic" + ENTER)
        shown = await until(c, "Number = details")
        self.assertIn("Box 07", shown)
        self.assertNotIn("Box 08", shown)
        c.send("C" + ENTER)
        await c.expect("page 1/2")

    async def test_sysop_adds_directly_and_deletes(self):
        c = await self.telnet_login("sysop")
        await self.goto(c, "B", "BBS list")
        await self.add(c, "Direkt", "direkt.example.com")
        await c.expect("Added")
        self.assertEqual([b["name"] for b in self.db.list_bbs("ok")], ["Direkt"])
        await c.expect("Number = details")
        c.send("Q" + ENTER)
        await c.expect("Main Menu")
        c.send("S")
        await c.expect("Sysop")
        await self.goto(c, "K", "Manage BBS list")
        await c.expect("Enter = back")
        c.send("V" + ENTER)
        await c.expect("approved")
        await c.expect("Direkt")
        await c.expect("Enter = back")
        c.send("D1" + ENTER)
        await c.expect("Delete")
        c.send("n")
        await c.expect("Enter = back")
        self.assertEqual(self.db.count_bbs(), 1)
        c.send("D1" + ENTER)
        await c.expect("Delete")
        c.send("y")
        await c.expect("Deleted")
        self.assertEqual(self.db.count_bbs(), 0)


class BbsListConfigTests(Base):
    config_kw = {"bbslist_level": 50, "bbslist_approval": False}

    async def test_level_gate_for_suggestions(self):
        c = await self.telnet_login("alice")
        c.send("B")
        await c.expect("BBS list")
        await c.expect("Number = details")
        c.send("A" + ENTER)
        await c.expect("level is too low")
        self.assertEqual(self.db.count_bbs(), 0)

    async def test_without_approval_entries_are_visible_at_once(self):
        self.db.update_user(self.alice, level=60)
        c = await self.telnet_login("alice")
        c.send("B")
        await c.expect("Number = details")
        c.send("A" + ENTER)
        for prompt, value in (("Name of the BBS", "Offen"), ("Address", "offen.example.com"), ("Telnet port", ""),
                              ("Sysop (optional)", ""), ("Software", ""), ("Short description", "")):
            await c.expect(prompt)
            c.send(value + ENTER)
        await c.expect("Added")
        self.assertEqual([b["name"] for b in self.db.list_bbs("ok")], ["Offen"])


if __name__ == "__main__":
    unittest.main()
