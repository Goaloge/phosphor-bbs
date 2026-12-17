"""Schnelle Gewinne: Anzeigedatei-Befehl, Auto-Signatur, gesendete Post, Time Bank, Nachrichtensuche."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.config import Config
from phosphor.db import MIGRATIONS, Database
from phosphor.gui import ValidationError, validate_config
from phosphor.gui_admin import Data
from phosphor.menus import run_action
from phosphor.theme import Theme
import test_phase2
from test_phase2 import ENTER
from test_folders import until


class Phase16DbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.anna = self.db.create_user("anna", "h", level=10)
        self.bob = self.db.create_user("bob", "h", level=10)
        self.area = self.db.create_area("tst", "Test", "")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_migration_11_upgrades_an_existing_database(self):
        path = Path(self.tmp.name) / "old.db"
        con = sqlite3.connect(str(path), isolation_level=None)
        for sql in MIGRATIONS[:10]:
            con.executescript(sql)
        con.execute("PRAGMA user_version=10")
        con.close()
        db = Database(path)
        try:
            self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            uid = db.create_user("neu", "h", level=10)
            u = db.get_user(uid)
            self.assertEqual((u["signature"], u["bank_minutes"]), ("", 0))
            cols = {r[1] for r in db.conn.execute("PRAGMA table_info(mail)")}
            self.assertIn("sender_deleted", cols)
        finally:
            db.close()

    def test_search_is_case_and_umlaut_insensitive(self):
        self.db.post_message(self.area, self.anna, "Grüße aus MÜNCHEN", "Hallo Welt")
        self.db.post_message(self.area, self.bob, "Anderes", "Das Wetter in Köln ist schön")
        for text, expect in (("münchen", 1), ("MÜNCHEN", 1), ("hallo", 1), ("KÖLN", 1), ("bob", 1), ("ANNA", 1), ("fehlt", 0)):
            self.assertEqual(len(self.db.search_messages(text, [self.area])), expect, text)

    def test_search_respects_areas_deleted_limit_and_wildcards(self):
        other = self.db.create_area("oth", "Other", "")
        a = self.db.post_message(self.area, self.anna, "Treffer eins", "x")
        self.db.post_message(other, self.anna, "Treffer zwei", "x")
        gone = self.db.post_message(self.area, self.anna, "Treffer drei", "x")
        self.db.delete_message(gone)
        self.assertEqual([r["id"] for r in self.db.search_messages("treffer", [self.area])], [a])
        self.assertEqual(len(self.db.search_messages("treffer", [self.area, other])), 2)
        self.assertEqual(self.db.search_messages("treffer", []), [])
        self.assertEqual(self.db.search_messages("   ", [self.area]), [])
        for _ in range(30):
            self.db.post_message(self.area, self.anna, "Viele Viele", "y")
        self.assertEqual(len(self.db.search_messages("viele", [self.area], limit=5)), 5)
        self.db.post_message(self.area, self.anna, "50% reduziert_", "z")
        self.assertEqual(len(self.db.search_messages("%", [self.area])), 1)             # % und _ sind keine Platzhalter
        self.assertEqual(len(self.db.search_messages("_", [self.area])), 1)
        self.assertEqual(self.db.search_messages("x'; DROP TABLE messages;--", [self.area]), [])
        self.assertTrue(self.db.message_ids(self.area))

    def test_search_scan_window_and_order(self):
        ids = [self.db.post_message(self.area, self.anna, "alt neu %d" % i, "t") for i in range(10)]
        res = self.db.search_messages("alt", [self.area], limit=100, scan=3)
        self.assertEqual([r["id"] for r in res], ids[::-1][:3])                         # nur die neuesten 3 durchsucht, neueste zuerst

    def test_sent_mail_lists_only_own_mail(self):
        m1 = self.db.send_mail(self.anna, self.bob, "an bob", "b")
        self.db.send_mail(self.bob, self.anna, "an anna", "b")
        self.db.send_mail(self.anna, self.bob, "netz", "b", from_name="Fido User", origin="2:240/1")
        self.assertEqual([m["id"] for m in self.db.sent_mail(self.anna)], [m1])
        self.assertEqual(self.db.sent_mail(self.anna)[0]["to_handle"], "bob")
        self.assertIsNone(self.db.get_sent_mail(m1, self.bob))                          # fremde Post bleibt unsichtbar

    def test_retract_unread_removes_it_for_the_recipient(self):
        m = self.db.send_mail(self.anna, self.bob, "s", "b")
        self.assertEqual(self.db.delete_sent_mail(m, self.bob), "")                     # nur der Absender darf
        self.assertEqual(self.db.delete_sent_mail(m, self.anna), "retracted")
        self.assertEqual(self.db.inbox(self.bob), [])
        self.assertEqual(self.db.sent_mail(self.anna), [])
        self.assertEqual(self.db.delete_sent_mail(m, self.anna), "")

    def test_remove_read_mail_keeps_the_recipients_copy(self):
        m = self.db.send_mail(self.anna, self.bob, "s", "b")
        self.db.mark_mail_read(m)
        self.assertEqual(self.db.delete_sent_mail(m, self.anna), "removed")
        self.assertEqual(len(self.db.inbox(self.bob)), 1)
        self.assertEqual(self.db.sent_mail(self.anna), [])

    def test_removing_when_recipient_deleted_it_is_not_a_retraction(self):
        m = self.db.send_mail(self.anna, self.bob, "s", "b")
        self.db.delete_mail(m, self.bob)
        self.assertEqual(self.db.sent_mail(self.anna)[0]["deleted"], 1)
        self.assertEqual(self.db.delete_sent_mail(m, self.anna), "removed")

    def test_bank_stays_between_zero_and_cap(self):
        self.assertTrue(self.db.bank_move(self.anna, 50, 120))
        self.assertFalse(self.db.bank_move(self.anna, 80, 120))
        self.assertFalse(self.db.bank_move(self.anna, -60, 120))
        self.assertTrue(self.db.bank_move(self.anna, -50, 120))
        self.assertTrue(self.db.bank_move(self.anna, 70, 120))
        self.assertEqual(self.db.get_user(self.anna)["bank_minutes"], 70)
        self.assertFalse(self.db.bank_move(self.anna, 1, 0))                            # Time Bank aus: nichts geht hinein
        self.assertEqual(self.db.get_user(self.bob)["bank_minutes"], 0)


class ShowActionTests(unittest.IsolatedAsyncioTestCase):
    class Fake:
        def __init__(self, found):
            self.found, self.said, self.paused, self.shown = found, [], 0, []

        async def show(self, name):
            self.shown.append(name)
            return self.found

        async def say(self, key, **kw):
            self.said.append((key, kw))

        async def pause(self):
            self.paused += 1

    async def test_show_with_and_without_pause(self):
        s = self.Fake(True)
        await run_action(s, "show:rules")
        self.assertEqual((s.shown, s.paused), (["rules"], 1))
        s = self.Fake(True)
        await run_action(s, "show:rules,nopause")
        self.assertEqual((s.shown, s.paused), (["rules"], 0))

    async def test_missing_screen_is_reported(self):
        s = self.Fake(False)
        await run_action(s, "show:nothing")
        self.assertEqual(s.said[0][0], "show.missing")
        self.assertEqual(s.said[0][1]["name"], "nothing")
        self.assertEqual(s.paused, 1)
        s = self.Fake(False)
        await run_action(s, "show:" + "x" * 500)
        self.assertEqual(len(s.said[0][1]["name"]), 41)

    def test_screen_names_cannot_leave_the_screens_folder(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "secret.ans").write_text("geheim", encoding="utf-8")
            theme = Theme(Path(td), "default")
            self.assertIsNotNone(theme.screen("rules", "en"))
            self.assertIsNotNone(theme.screen("rules", "de"))
            for bad in ("../secret", "..", "/etc/passwd", "a/b", "a\\b", "", ".hidden", "x" * 80, "rules\x00", "ru les"):
                self.assertIsNone(theme.screen(bad, "en"), bad)


class Phase16FlowTests(test_phase2.Phase2Tests):
    async def goto(self, c, *keys):
        await self.to_main(c)
        for k in keys:
            c.send(k)
            await asyncio.sleep(0.25)

    async def write_msg(self, c, text="Hallo Test"):
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("Write the first message?")
        c.send("y")
        await c.expect("Subject: ")
        c.send("Betreff" + ENTER)
        await c.expect("01> ")
        c.send(text + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Message saved")

    def sess(self):
        return next(iter(self.server.nodes.values()))

    async def test_rules_screen_from_the_main_menu(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("R")
        await c.expect("House rules")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")

    async def test_signature_is_stored_cleaned_and_appended(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("S")
        await c.expect("You have no signature yet")
        await c.expect("Line 1: ")
        c.send("Alice |15 rocks" + ENTER)
        await c.expect("Line 2: ")
        c.send("zweite" + ENTER)
        await c.expect("Line 3: ")
        c.send(ENTER)
        await c.expect("Signature saved")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        self.assertEqual(self.db.get_user(self.alice)["signature"], "Alice /15 rocks\nzweite")
        c.send("Q")
        await c.expect("Main Menu")
        await self.write_msg(c)
        body = self.db.get_message(self.db.message_ids(1)[0])["body"]
        self.assertEqual(body, "Hallo Test\n\n-- \nAlice /15 rocks\nzweite")

    async def test_signature_is_added_to_private_mail_too_and_can_be_switched_off(self):
        self.db.update_user(self.alice, signature="Gruß Alice")
        c = await self.login("alice")
        await self.to_main(c)
        c.send("E")
        await c.expect("Number to read")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("bob" + ENTER)
        await c.expect("Subject: ")
        c.send("Hi" + ENTER)
        await c.expect("01> ")
        c.send("Text" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Mail sent")
        self.assertEqual(self.db.get_mail(self.db.inbox(self.bob)[0]["id"], self.bob)["body"], "Text\n\n-- \nGruß Alice")
        await c.expect("Number to read")
        c.send("q" + ENTER)
        await c.expect("Main Menu")
        self.server.config.signature_lines = 0
        await self.write_msg(c, "ohne")
        self.assertEqual(self.db.get_message(self.db.message_ids(1)[0])["body"], "ohne")

    async def test_signature_menu_when_switched_off_and_clearing(self):
        self.server.config.signature_lines = 0
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("S")
        await c.expect("switched off")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        self.server.config.signature_lines = 3
        self.db.update_user(self.alice, signature="alt")
        c.send("S")
        await c.expect("Line 1: ")
        c.send(ENTER)
        await c.expect("Remove your existing signature?")
        c.send("y")
        await c.expect("Signature removed")
        self.assertEqual(self.db.get_user(self.alice)["signature"], "")

    async def test_sent_mail_view_and_retract(self):
        m = self.db.send_mail(self.alice, self.bob, "Wichtig", "Inhalt der Post")
        c = await self.login("alice")
        await self.to_main(c)
        c.send("E")
        await c.expect("mailbox is empty")
        await c.expect("Number to read")
        c.send("s" + ENTER)
        await c.expect("Sent mail")
        await c.expect("Wichtig")
        await c.expect("unread")
        await c.expect("Number to read")
        c.send("1" + ENTER)
        await c.expect("Inhalt der Post")
        await c.expect("[D] delete/retract")
        c.send("D")
        await c.expect("Retract it?")
        c.send("y")
        await c.expect("Mail retracted")
        await c.expect("not sent any mail")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Number to read")
        self.assertEqual(self.db.inbox(self.bob), [])
        self.assertIsNone(self.db.get_sent_mail(m, self.alice))

    async def test_sent_mail_read_by_recipient_is_removed_only_from_the_senders_list(self):
        m = self.db.send_mail(self.alice, self.bob, "Gelesen", "x")
        self.db.mark_mail_read(m)
        c = await self.login("alice")
        await self.to_main(c)
        c.send("E")
        await c.expect("Number to read")
        c.send("s" + ENTER)
        await c.expect("read")
        await c.expect("Number to read")
        c.send("d1" + ENTER)
        await c.expect("Remove it from your list?")
        c.send("y")
        await c.expect("Removed from your list")
        self.assertEqual(len(self.db.inbox(self.bob)), 1)
        self.assertEqual(self.db.sent_mail(self.alice), [])

    async def test_sent_mail_rejects_bad_numbers(self):
        self.db.send_mail(self.alice, self.bob, "Eins", "x")
        c = await self.login("alice")
        await self.to_main(c)
        c.send("E")
        await c.expect("Number to read")
        c.send("s" + ENTER)
        await c.expect("Number to read")
        for bad in ("9", "d9", "xyz"):
            c.send(bad + ENTER)
            await c.expect("no such number")
            await c.expect("Number to read")
        c.send("q" + ENTER)
        await c.expect("Number to read")

    async def test_time_bank_deposit_and_withdraw(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("T")
        await c.expect("Balance: 0 of at most 120")
        await c.expect("deposit")
        c.send("d" + ENTER)
        await c.expect("How many minutes to deposit")
        c.send("30" + ENTER)
        await c.expect("Deposited 30")
        s = self.sess()
        self.assertEqual(self.db.get_user(self.alice)["bank_minutes"], 30)
        self.assertLess(s.time_left(), 120 * 60 - 30 * 60 + 5)
        self.assertGreater(s.time_left(), 120 * 60 - 30 * 60 - 60)
        await c.expect("Balance: 30")
        c.send("w" + ENTER)
        await c.expect("How many minutes to withdraw")
        c.send("10" + ENTER)
        await c.expect("Withdrew 10")
        self.assertEqual(self.db.get_user(self.alice)["bank_minutes"], 20)
        self.assertGreater(s.time_left(), 120 * 60 - 20 * 60 - 60)
        await c.expect("Balance: 20")
        c.send("q" + ENTER)
        await c.expect("My Profile")

    async def test_time_bank_validates_input_and_limits(self):
        self.server.config.daily_minutes = 10
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("T")
        await c.expect("deposit")
        for bad in ("0", "9", "abc", "-3", ""):
            c.send("d" + ENTER)
            await c.expect("How many minutes to deposit (1-8)")
            c.send(bad + ENTER)
            await c.expect("Not possible")
        c.send("w" + ENTER)
        await c.expect("Your balance is empty")
        c.send("d" + ENTER)
        await c.expect("(1-8)")
        c.send("8" + ENTER)
        await c.expect("Deposited 8")
        self.assertEqual(self.db.get_user(self.alice)["bank_minutes"], 8)
        c.send("d" + ENTER)
        await c.expect("Nothing left to deposit")                                       # eine Minute bleibt immer übrig

    async def test_time_bank_cap_unlimited_and_off(self):
        self.server.config.timebank_max_minutes = 5
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("T")
        await c.expect("deposit")
        c.send("d" + ENTER)
        await c.expect("(1-5)")
        c.send("5" + ENTER)
        await c.expect("Deposited 5")
        c.send("d" + ENTER)
        await c.expect("bank is full")
        c.send("q" + ENTER)
        await c.expect("My Profile")
        self.server.config.daily_minutes = 0
        c.send("T")
        await c.expect("unlimited")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        self.server.config.timebank_max_minutes = 0
        c.send("T")
        await c.expect("switched off")

    async def test_search_finds_messages_in_readable_areas_only(self):
        self.db.post_message(1, self.alice, "Greetings from Munich", "Das ist der Text")
        secret = self.db.create_area("sec", "Secret", "")
        self.db.update_area("m", secret, read_level=100)
        self.db.post_message(secret, self.alice, "Geheimnis", "Greetings in secret")
        c = await self.login("bob")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("F")
        await c.expect("Search text")
        c.send("greetings" + ENTER)
        await c.expect("1 hit(s)")
        await c.expect("Greetings from Munich")
        await c.expect("Number to read")
        c.send("1" + ENTER)
        await c.expect("Das ist der Text")
        await c.expect("[Q]uit")
        c.send("Q")
        await c.expect("Number to read")
        c.send(ENTER)
        await c.expect("Messages")
        self.assertEqual(self.db.lastread(self.bob, 1), 0)                              # Suchen verändert die Lesezeiger nicht

    async def test_search_edge_cases(self):
        c = await self.login("bob")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("F")
        await c.expect("Search text")
        c.send("a" + ENTER)
        await c.expect("at least 2 characters")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Messages")
        c.send("F")
        await c.expect("Search text")
        c.send("nichtda" + ENTER)
        await c.expect("Nothing found")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Messages")
        c.send("F")
        await c.expect("Search text")
        c.send(ENTER)
        await c.expect("Messages")

    async def test_search_result_reply_uses_the_signature_and_navigation(self):
        self.db.post_message(1, self.alice, "Erste findbar", "text eins")
        self.db.post_message(1, self.alice, "Zweite findbar", "text zwei")
        self.db.update_user(self.bob, signature="Bob")
        c = await self.login("bob")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("F")
        await c.expect("Search text")
        c.send("findbar" + ENTER)
        await c.expect("2 hit(s)")
        await c.expect("Number to read")
        c.send("1" + ENTER)
        await c.expect("text zwei")                                                     # neueste zuerst
        await c.expect("[Q]uit")
        c.send(ENTER)
        await c.expect("text eins")
        await c.expect("[Q]uit")
        c.send("R")
        await c.expect("Re: Erste findbar")
        await c.expect("Quote")
        c.send("n")
        await c.expect("01> ")
        c.send("Antwort" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Message saved")
        last = self.db.get_message(self.db.message_ids(1)[-1])
        self.assertEqual((last["subject"], last["body"]), ("Re: Erste findbar", "Antwort\n\n-- \nBob"))


class Phase16GuiTests(unittest.TestCase):
    def setUp(self):
        from test_gui_admin import make_instance
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Data(make_instance(self.tmp.name))
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")

    def tearDown(self):
        self.tmp.cleanup()

    def test_bank_minutes_are_validated_against_the_cap(self):
        self.d.user_update(self.alice, bank_minutes=60)
        self.assertEqual(self.d.user(self.alice)["bank_minutes"], 60)
        for bad in (-1, 121, "x", True):
            with self.assertRaises(ValueError):
                self.d.user_update(self.alice, bank_minutes=bad)

    def test_new_settings_validate(self):
        cfg = validate_config({"timebank_max_minutes": 90, "signature_lines": 2}, Config())
        self.assertEqual((cfg.timebank_max_minutes, cfg.signature_lines), (90, 2))
        with self.assertRaises(ValidationError) as cm:
            validate_config({"timebank_max_minutes": -1, "signature_lines": 99}, Config())
        self.assertEqual(set(cm.exception.errors), {"timebank_max_minutes", "signature_lines"})


for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:             # Phase-2-Tests nicht erneut laufen lassen
    setattr(Phase16FlowTests, _name, None)

if __name__ == "__main__":
    unittest.main()
