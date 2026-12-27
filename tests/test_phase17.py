"""Anmeldung: Registrierung sperren, Passwort-Richtlinie und -Ablauf, Fragen, Mitteilungen, Mehrfach-Login, unsichtbar."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, banlist, profile
from phosphor.config import Config
from phosphor.db import MIGRATIONS, Database
from phosphor.gui import ValidationError, validate_banlist, validate_config
from phosphor.gui_admin import Data
from phosphor.theme import Theme
import test_phase2
from test_phase2 import ENTER, Client
from test_folders import until

DAY = 86400


class PolicyAndHelperTests(unittest.TestCase):
    def test_password_policy(self):
        cfg = Config(min_password=6, pw_require_upper=True, pw_require_digit=True, pw_require_symbol=True)
        self.assertEqual(auth.password_problem(cfg, "Ab1!")[0], "reg.pw.short")
        self.assertEqual(auth.password_problem(cfg, "abcdef1!")[0], "pw.need.upper")
        self.assertEqual(auth.password_problem(cfg, "ABCDEF1!")[0], "pw.need.upper")           # auch Kleinbuchstaben nötig
        self.assertEqual(auth.password_problem(cfg, "Abcdefg!")[0], "pw.need.digit")
        self.assertEqual(auth.password_problem(cfg, "Abcdefg1")[0], "pw.need.symbol")
        self.assertEqual(auth.password_problem(cfg, "Abcdef1 "[0:7])[0], "pw.need.symbol")      # Leerzeichen zählt nicht als Symbol
        self.assertIsNone(auth.password_problem(cfg, "Abcdef1!"))
        self.assertIsNone(auth.password_problem(Config(min_password=6), "simple"))              # ohne Richtlinie nur die Länge
        self.assertEqual(auth.password_problem(Config(min_password=6, pw_require_upper=True), "ÄÖÜäöü"), None)

    def test_profile_normalize(self):
        n = profile.normalize
        self.assertEqual(n("birthdate", "24.12.1980"), ("1980-12-24", None))
        self.assertEqual(n("birthdate", "1980-2-3"), ("1980-02-03", None))
        for bad in ("2099-01-01", "1980-02-30", "31.04.1990", "abc", "1899-01-01", "12/24/1980"):
            self.assertEqual(n("birthdate", bad), ("", "reg.birthdate.bad"), bad)
        self.assertEqual(n("gender", "Weiblich"), ("f", None))
        self.assertEqual(n("gender", "d"), ("x", None))
        self.assertEqual(n("gender", "robot"), ("", "reg.gender.bad"))
        self.assertEqual(n("phone", "+49 (30) 123-45"), ("+49 (30) 123-45", None))
        self.assertEqual(n("phone", "call me"), ("", "reg.phone.bad"))
        self.assertEqual(n("email", "a@b.de"), ("a@b.de", None))
        for bad in ("a b@c.de", "a@b", "@b.de", "a@@b.de"):
            self.assertEqual(n("email", bad), ("", "reg.email.bad"), bad)
        self.assertEqual(n("location", "Ber|lin\x07"), ("Ber/lin", None))
        self.assertEqual(n("address", "   "), ("", None))                                        # leer ist kein Fehler
        self.assertEqual(len(n("address", "x" * 500)[0]), 60)

    def test_age_years(self):
        today = time.strptime("2026-06-15", "%Y-%m-%d")
        self.assertEqual(profile.age_years("2008-06-15", today), 18)
        self.assertEqual(profile.age_years("2008-06-16", today), 17)
        self.assertEqual(profile.age_years("2000-02-29", today), 26)

    def test_active_and_required_fields(self):
        cfg = Config(reg_fields=["email", "bogus", "email", "phone"], reg_required=["email", "x"])
        self.assertEqual(profile.active_fields(cfg), ["email", "phone"])
        self.assertEqual(profile.required_fields(cfg), {"email"})
        cfg = Config(reg_fields=["email"], min_age=16)
        self.assertEqual(profile.active_fields(cfg), ["email", "birthdate"])                     # Mindestalter braucht das Geburtsdatum
        self.assertIn("birthdate", profile.required_fields(cfg))


class BanListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bans = banlist.BanLists(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, which, text):
        (self.dir / banlist.NAMES[which]).write_text(text, encoding="utf-8")
        self.bans._refresh(force=True)

    def test_no_files_means_nothing_is_banned(self):
        self.assertFalse(self.bans.name_banned("anyone"))
        self.assertFalse(self.bans.email_banned("a@b.de"))

    def test_patterns_are_case_insensitive_and_use_wildcards(self):
        self.write("names", "# Kommentar\nsysop*\n*admin*   # mittendrin\nr?ot\n")
        for name in ("Sysop", "SYSOP2", "xAdMiNx", "root", "RAOT"):
            self.assertTrue(self.bans.name_banned(name), name)
        for name in ("alice", "sys", "roott"):
            self.assertFalse(self.bans.name_banned(name), name)
        self.write("emails", "*@mailinator.com\nspam@*\n")
        self.assertTrue(self.bans.email_banned("Foo@Mailinator.COM"))
        self.assertTrue(self.bans.email_banned("spam@x.de"))
        self.assertFalse(self.bans.email_banned("ok@x.de"))

    def test_dangerous_patterns_are_ignored(self):
        self.write("names", "*\n**\n\n" + "x" * 300 + "\nok*\n")
        self.assertFalse(self.bans.name_banned("anybody"))                                      # `*` allein sperrt nicht alle
        self.assertTrue(self.bans.name_banned("okay"))

    def test_changes_are_picked_up(self):
        self.write("names", "aaa*\n")
        self.assertTrue(self.bans.name_banned("aaab"))
        p = self.dir / banlist.NAMES["names"]
        p.write_text("bbb*\n", encoding="utf-8")
        import os
        os.utime(str(p), (time.time() + 5, time.time() + 5))
        self.bans._checked = float("-inf")
        self.assertFalse(self.bans.name_banned("aaab"))
        self.assertTrue(self.bans.name_banned("bbbx"))
        p.unlink()
        self.bans._checked = float("-inf")
        self.assertFalse(self.bans.name_banned("bbbx"))

    def test_validate_banlist_for_the_gui(self):
        self.assertEqual(validate_banlist("# c\r\nsysop*\r\n\r\n*@x.de # m\r\n").count("\n"), 4)
        for bad, where in (("ok\n***\n", "Zeile 2"), ("a\n" + "y" * 200 + "\n", "Zeile 2")):
            with self.assertRaises(ValueError) as cm:
                validate_banlist(bad)
            self.assertIn(where, str(cm.exception))


class DbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_migration_12_upgrades_an_existing_database(self):
        path = Path(self.tmp.name) / "old.db"
        con = sqlite3.connect(str(path), isolation_level=None)
        for sql in MIGRATIONS[:11]:
            con.executescript(sql)
        con.execute("PRAGMA user_version=11")
        con.close()
        db = Database(path)
        try:
            self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            u = db.get_user(db.create_user("neu", "h", level=10))
            self.assertEqual((u["address"], u["phone"], u["birthdate"], u["gender"], u["note"]), ("", "", "", "", ""))
            self.assertEqual((u["invisible"], u["failed_logins"], u["pw_changed"]), (0, 0, None))
        finally:
            db.close()

    def test_password_expiry_rules(self):
        now = 2_000_000_000
        uid = self.db.create_user("anna", "h", level=10)
        self.db.conn.execute("UPDATE users SET created=? WHERE id=?", (now - 100 * DAY, uid))
        u = self.db.get_user(uid)
        self.assertFalse(self.db.password_expired(u, 0, now))                                    # aus
        self.assertTrue(self.db.password_expired(u, 30, now))                                    # ohne Datum zählt „angelegt“
        self.assertFalse(self.db.password_expired(u, 365, now))
        self.db.set_password(uid, "neu")
        u = self.db.get_user(uid)
        self.assertEqual(u["pw_hash"], "neu")
        self.assertFalse(self.db.password_expired(u, 30))
        self.db.set_password(uid, "vomsysop", forced=True)
        self.assertTrue(self.db.password_expired(self.db.get_user(uid), 30))                     # vom Sysop gesetzt = abgelaufen
        self.assertFalse(self.db.password_expired(self.db.get_user(uid), 0))
        self.db.anonymize_user(uid)
        self.assertFalse(self.db.password_expired(self.db.get_user(uid), 30))                    # gelöschte Konten ignorieren

    def test_anonymize_clears_the_new_personal_fields(self):
        uid = self.db.create_user("anna", "h", level=10, address="Weg 1", phone="123", birthdate="1980-01-01", gender="f")
        self.db.update_user(uid, note="vorsicht", signature="sig", invisible=1)
        self.db.anonymize_user(uid)
        u = self.db.get_user(uid)
        self.assertEqual((u["address"], u["phone"], u["birthdate"], u["gender"], u["note"], u["signature"], u["invisible"]),
                         ("", "", "", "", "", "", 0))


class LoginFlowTests(test_phase2.Phase2Tests):
    async def connect(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        return c

    async def start_registration(self, c, handle, pw="Secret1!x", upto="repeat"):
        """Registrierung bis zu einem Schritt vorantreiben: "handle", "password" oder "repeat" (danach kommen die Fragen)."""
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("Choose a handle")
        c.send(handle + ENTER)
        if upto == "handle":
            return
        await c.expect("Choose a password")
        c.send(pw + ENTER)
        if upto == "password":
            return
        await c.expect("Repeat password")
        c.send(pw + ENTER)

    async def login_as(self, c, handle, pw="password1"):
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send(pw + ENTER)

    def sysop(self):
        return self.db.create_user("chef", auth.hash_password("password1"), level=255)

    # --- Registrierung sperren ----------------------------------------------------------
    async def test_closed_registration_shows_the_closed_screen_or_the_default_text(self):
        self.server.config.allow_new_users = False
        c = await self.connect()
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("New registrations are closed")
        await c.expect("Handle")
        d = Path(self.tmp.name) / "themes" / "default" / "screens"
        d.mkdir(parents=True)
        (d / "closed.ans").write_text("Wir sind voll bis Mai", encoding="utf-8")
        self.server.theme = Theme(Path(self.tmp.name), "default")                              # gilt für neue Anrufe
        c2 = await self.connect()
        await c2.expect("Handle")
        c2.send("NEW" + ENTER)
        await c2.expect("Wir sind voll bis Mai")
        self.assertIsNone(self.db.get_user_by_handle("x"))

    async def test_newuser_password(self):
        self.server.config.newuser_password = "open sesame"
        c = await self.connect()
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("New user password")
        c.send("falsch" + ENTER)
        await c.expect("Wrong password")
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("New user password")
        c.send("open sesame" + ENTER)
        await c.expect("Choose a handle")

    async def test_system_password(self):
        self.server.config.system_password = "geheim"
        c = await self.connect()
        await c.expect("System password")
        c.send("nein" + ENTER)
        await c.expect("Wrong system password")
        await c.expect("System password")
        c.send("geheim" + ENTER)
        await self.login_as(c, "alice")
        await c.expect("press any key")

    async def test_system_password_fails_after_three_tries(self):
        self.server.config.system_password = "geheim"
        c = await self.connect()
        for _ in range(3):
            await c.expect("System password")
            c.send("nein" + ENTER)
        await asyncio.sleep(0.3)
        self.assertEqual(self.server.nodes, {})

    async def test_matrix_menu(self):
        self.server.config.matrix_login = True
        c = await self.connect()
        await c.expect("New user")
        c.send("L")
        await self.login_as(c, "alice")
        await c.expect("press any key")
        c2 = await self.connect()
        await c2.expect("New user")
        c2.send("N")
        await c2.expect("Choose a handle")
        c2.send(ENTER)
        await c2.expect("New user")                                                              # zurück im Menü
        c2.send("Q")
        await c2.expect("Thanks for calling")

    # --- Namen und E-Mail sperren -----------------------------------------------------------
    async def test_banned_names_and_emails(self):
        cfg_dir = Path(self.tmp.name) / "config"
        cfg_dir.mkdir(exist_ok=True)
        (cfg_dir / "banned_names.txt").write_text("*admin*\n", encoding="utf-8")
        (cfg_dir / "banned_emails.txt").write_text("*@mailinator.com\n", encoding="utf-8")
        self.server.banlists._refresh(force=True)
        c = await self.connect()
        await self.start_registration(c, "SuperAdmin1", upto="handle")
        await c.expect("This name is not allowed")
        self.assertIsNone(self.db.get_user_by_handle("SuperAdmin1"))
        await self.start_registration(c, "anna2")
        await c.expect("First name")
        c.send(ENTER)
        await c.expect("E-mail")
        c.send("wegwerf@mailinator.com" + ENTER)
        await c.expect("This e-mail address is not allowed")
        await c.expect("E-mail")
        c.send("anna@example.org" + ENTER)
        await c.expect("Location")
        c.send(ENTER)
        await c.expect("Account created")
        self.assertEqual(self.db.get_user_by_handle("anna2")["email"], "anna@example.org")

    # --- Passwort-Richtlinie -------------------------------------------------------------
    async def test_password_policy_at_registration(self):
        cfg = self.server.config
        cfg.pw_require_upper = cfg.pw_require_digit = cfg.pw_require_symbol = True
        c = await self.connect()                                                                 # eine Verbindung (max_per_ip)
        await self.start_registration(c, "poltest", pw="alllowercase", upto="password")          # nur einmal Handle
        await c.expect("upper and lower")
        for weak, text in (("Abcdefgh!", "digit"), ("Abcdefg1", "symbol")):
            await c.expect("Choose a password")
            c.send(weak + ENTER)
            await c.expect(text)
            self.assertIsNone(self.db.get_user_by_handle("poltest"))
        await c.expect("Choose a password")
        c.send("Abcdef1!" + ENTER)
        await c.expect("Repeat password")
        c.send("vertippt" + ENTER)
        await c.expect("Choose a password")
        c.send("Abcdef1!" + ENTER)
        await c.expect("Repeat password")
        c.send("Abcdef1!" + ENTER)
        await c.expect("First name")
        self.assertIsNone(self.db.get_user_by_handle("poltest"))
        c.send(ENTER)
        await c.expect("E-mail")
        c.send(ENTER)
        await c.expect("Location")
        c.send(ENTER)
        await c.expect("Account created")
        u = self.db.get_user_by_handle("poltest")
        self.assertTrue(auth.verify_password("Abcdef1!", u["pw_hash"]))
        self.assertLess(abs(u["pw_changed"] - time.time()), 60)

    async def test_password_policy_for_password_change(self):
        self.server.config.pw_require_digit = True
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("P")
        await c.expect("Current password")
        c.send("password1" + ENTER)
        await c.expect("New password")
        c.send("keinezifferx" + ENTER)
        await c.expect("at least one digit")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        self.assertTrue(auth.verify_password("password1", self.db.get_user(self.alice)["pw_hash"]))

    async def test_expired_password_forces_a_change(self):
        self.server.config.pw_max_age_days = 30
        self.db.conn.execute("UPDATE users SET pw_changed=? WHERE id=?", (int(time.time()) - 40 * DAY, self.alice))
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("password has expired")
        await c.expect("New password")
        c.send("abc" + ENTER)
        await c.expect("at least")
        await c.expect("New password")
        c.send("password1" + ENTER)
        await c.expect("must differ")
        await c.expect("New password")
        c.send("brandnew77" + ENTER)
        await c.expect("Repeat")
        c.send("brandnew77" + ENTER)
        await c.expect("Password changed")
        await c.expect("press any key")
        u = self.db.get_user(self.alice)
        self.assertTrue(auth.verify_password("brandnew77", u["pw_hash"]))
        self.assertLess(abs(u["pw_changed"] - time.time()), 60)

    async def test_expired_password_without_a_new_one_ends_the_call(self):
        self.server.config.pw_max_age_days = 30
        self.db.conn.execute("UPDATE users SET pw_changed=1 WHERE id=?", (self.alice,))
        c = await self.connect()
        await self.login_as(c, "alice")
        for _ in range(3):
            await c.expect("New password")
            c.send("x" + ENTER)
        await c.expect("No new password chosen")
        self.assertTrue(auth.verify_password("password1", self.db.get_user(self.alice)["pw_hash"]))

    async def test_fresh_passwords_do_not_expire(self):
        self.server.config.pw_max_age_days = 30
        self.db.set_password(self.alice, auth.hash_password("password1"))
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("press any key")

    # --- Fragen -------------------------------------------------------------------------
    async def test_configurable_questions_required_fields_and_normalisation(self):
        cfg = self.server.config
        cfg.reg_fields = ["real_name", "email", "phone", "birthdate", "gender"]
        cfg.reg_required = ["email", "birthdate"]
        c = await self.connect()
        await self.start_registration(c, "fragen")
        await c.expect("First name")
        c.send("Frieda Fragen" + ENTER)
        await c.expect("E-mail")
        c.send(ENTER)
        await c.expect("answer is required")
        await c.expect("E-mail")
        c.send("frieda@example.org" + ENTER)
        await c.expect("Phone")
        c.send("call me" + ENTER)
        await c.expect("only digits")
        await c.expect("Phone")
        c.send("+49 30 12345" + ENTER)
        await c.expect("Birth date")
        c.send("32.13.1990" + ENTER)
        await c.expect("valid date")
        await c.expect("Birth date")
        c.send("24.12.1980" + ENTER)
        await c.expect("Gender")
        c.send("Weiblich" + ENTER)
        await c.expect("Account created")
        u = self.db.get_user_by_handle("fragen")
        self.assertEqual((u["real_name"], u["email"], u["phone"], u["birthdate"], u["gender"], u["location"]),
                         ("Frieda Fragen", "frieda@example.org", "+49 30 12345", "1980-12-24", "f", ""))

    async def test_required_field_answered_wrongly_three_times_cancels(self):
        cfg = self.server.config
        cfg.reg_fields = ["email"]
        cfg.reg_required = ["email"]
        c = await self.connect()
        await self.start_registration(c, "abbruch")
        for _ in range(3):
            await c.expect("E-mail")
            c.send("nope" + ENTER)
        await c.expect("Registration cancelled")
        self.assertIsNone(self.db.get_user_by_handle("abbruch"))

    async def test_minimum_age(self):
        cfg = self.server.config
        cfg.reg_fields = ["real_name"]
        cfg.min_age = 18
        young = time.strftime("%Y-%m-%d", time.localtime(time.time() - 10 * 365 * DAY))
        old = time.strftime("%Y-%m-%d", time.localtime(time.time() - 40 * 365 * DAY))
        c = await self.connect()
        await self.start_registration(c, "jung")
        await c.expect("First name")
        c.send(ENTER)
        await c.expect("Birth date")
        c.send(young + ENTER)
        await c.expect("at least 18")
        self.assertIsNone(self.db.get_user_by_handle("jung"))
        await self.start_registration(c, "alt")
        await c.expect("First name")
        c.send(ENTER)
        await c.expect("Birth date")
        c.send(old + ENTER)
        await c.expect("Account created")
        self.assertEqual(self.db.get_user_by_handle("alt")["birthdate"], old)

    async def test_profile_edit_uses_the_same_fields(self):
        self.server.config.reg_fields = ["real_name", "email", "phone"]
        self.db.update_user(self.alice, email="alt@example.org")
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        await c.expect("My Profile")
        c.send("E")
        await c.expect("Number")
        c.send("1" + ENTER)
        await c.expect("First name")
        c.send("Alice A" + ENTER)
        await c.expect("Number")
        c.send("2" + ENTER)
        await c.expect("E-mail")
        c.send("kaputt" + ENTER)
        await c.expect("not a valid")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Number")
        c.send("3" + ENTER)
        await c.expect("Phone")
        c.send("+49 1234" + ENTER)
        await c.expect("Number")
        c.send(ENTER)
        await c.expect("My Profile")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["real_name"], u["email"], u["phone"]), ("Alice A", "alt@example.org", "+49 1234"))

    # --- Mitteilungen ----------------------------------------------------------------------
    async def finish_registration(self, c):
        for label in ("First name", "E-mail", "Location"):
            await c.expect(label)
            c.send({"First name": "Max Muster", "E-mail": "n@example.org"}.get(label, "x") + ENTER)
        await c.expect("Account created")

    async def test_sysop_notification_and_welcome_mail(self):
        chef = self.sysop()
        c = await self.connect()
        await self.start_registration(c, "frisch")
        await self.finish_registration(c)
        await c.expect("Private mail: 1 new")
        new = self.db.get_user_by_handle("frisch")
        mails = self.db.inbox(chef)
        self.assertEqual([m["subject"] for m in mails], ["New user: frisch"])
        body = self.db.get_mail(mails[0]["id"], chef)
        self.assertEqual(body["from_handle"], "Phosphor BBS")
        self.assertIn("n@example.org", body["body"])
        self.assertIn("telnet from 127.0.0.1", body["body"])
        self.assertEqual(self.db.sent_mail(new["id"]), [])                                       # erscheint nicht in „Gesendet“
        welcome = self.db.inbox(new["id"])
        self.assertEqual([m["subject"] for m in welcome], ["Welcome to Phosphor BBS"])
        self.assertEqual(self.db.get_mail(welcome[0]["id"], new["id"])["from_handle"], "Phosphor BBS")

    async def test_notifications_can_be_switched_off_and_never_block_registration(self):
        chef = self.sysop()
        self.server.config.notify_sysop_new_user = False
        self.server.config.welcome_mail = False
        c = await self.connect()
        await self.start_registration(c, "still")
        await self.finish_registration(c)
        self.assertEqual(self.db.inbox(chef), [])
        self.assertEqual(self.db.inbox(self.db.get_user_by_handle("still")["id"]), [])

    async def test_welcome_mail_without_any_sysop_comes_from_the_box(self):
        c = await self.connect()
        await self.start_registration(c, "allein")
        await self.finish_registration(c)
        new = self.db.get_user_by_handle("allein")
        self.assertEqual(len(self.db.inbox(new["id"])), 1)

    # --- Mehrfach-Login, Warnung, unsichtbar -----------------------------------------------------
    async def test_only_one_login_per_account(self):
        self.server.config.max_logins_per_user = 1
        a = await self.login("alice")
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("already logged in")
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.server.nodes), 1)
        b = await self.login("bob")
        self.assertEqual(len(self.server.nodes), 2)                                              # andere Konten gehen
        self.assertTrue(a and b)

    async def test_sysops_may_log_in_twice(self):
        self.sysop()
        self.server.config.max_logins_per_user = 1
        first = await self.login("chef")
        second = await self.login("chef")
        self.assertEqual(len(self.server.nodes), 2)
        self.assertTrue(first and second)

    async def test_warning_about_failed_logins(self):
        c = await self.connect()
        for _ in range(2):
            await self.login_as(c, "alice", pw="falsch")
            await c.expect("Wrong handle or password")
        await self.login_as(c, "alice")
        await c.expect("2 failed login attempt(s)")
        self.assertEqual(self.db.get_user(self.alice)["failed_logins"], 0)
        c2 = await self.connect()
        await self.login_as(c2, "alice")
        await c2.expect("press any key")
        self.assertNotIn("failed login", c2.buf)

    async def test_invisible_sysop_is_hidden_from_normal_users(self):
        chef = self.sysop()
        boss = await self.login("chef")
        await self.to_main(boss)
        boss.send("P")
        await boss.expect("My Profile")
        boss.send("V")
        await boss.expect("invisible to normal users")
        await boss.expect("press any key")
        boss.send(" ")
        await boss.expect("My Profile")
        self.assertEqual(self.db.get_user(chef)["invisible"], 1)
        boss.send("Q")
        await boss.expect("Main Menu")
        a = await self.login("alice")
        await self.to_main(a)
        a.send("W")
        screen = await until(a, "press any key")
        self.assertIn("alice", screen)
        self.assertNotIn("chef", screen)
        boss.send("W")
        screen = await until(boss, "press any key")
        self.assertIn("chef", screen)
        self.assertIn("(hidden)", screen)
        self.assertIn("alice", screen)

    async def test_normal_users_do_not_see_the_invisible_menu_item(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("P")
        screen = await until(c, "My Profile")
        c.send("V")
        await asyncio.sleep(0.4)
        self.assertEqual(self.db.get_user(self.alice)["invisible"], 0)


class GuiTests(unittest.TestCase):
    def setUp(self):
        from test_gui_admin import make_instance
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.d = Data(self.base)
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_user_fields(self):
        self.d.user_update(self.alice, address="Weg 1", phone="+49 30 1", birthdate="24.12.1980", gender="Weiblich",
                           note="Vorsicht", invisible=True)
        u = self.d.user(self.alice)
        self.assertEqual((u["address"], u["phone"], u["birthdate"], u["gender"], u["note"], u["invisible"]),
                         ("Weg 1", "+49 30 1", "1980-12-24", "f", "Vorsicht", True))
        self.d.user_update(self.alice, phone="", birthdate="", gender="")
        self.assertEqual(self.d.user(self.alice)["phone"], "")
        for bad in ({"phone": "abc"}, {"birthdate": "morgen"}, {"gender": "robot"}, {"note": "x" * 300}, {"invisible": "ja"},
                    {"note": "a\x07b"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.d.user_update(self.alice, **bad)

    def test_settings_are_validated(self):
        cfg = validate_config({"reg_fields": "real_name, email, phone", "reg_required": ["email"], "min_age": 16,
                               "pw_max_age_days": 90, "max_logins_per_user": 1, "system_password": "x y"}, Config())
        self.assertEqual((cfg.reg_fields, cfg.min_age, cfg.pw_max_age_days), (["real_name", "email", "phone"], 16, 90))
        with self.assertRaises(ValidationError) as cm:
            validate_config({"reg_fields": "email, shoe_size", "min_age": 500, "pw_max_age_days": -1}, Config())
        self.assertEqual(set(cm.exception.errors), {"reg_fields", "min_age", "pw_max_age_days"})

    def test_default_ban_files_are_valid_comments_only(self):
        from phosphor import gui
        for text in (gui.BAN_DEFAULT_NAMES, gui.BAN_DEFAULT_EMAILS):
            self.assertEqual(validate_banlist(text), text)
            self.assertEqual(banlist.parse_text(text), ([], 0))


for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:             # Phase-2-Tests nicht erneut laufen lassen
    setattr(LoginFlowTests, _name, None)

if __name__ == "__main__":
    unittest.main()
