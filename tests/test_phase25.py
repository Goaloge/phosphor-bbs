"""E-Mail-Bestätigung: Code per Mail, Stufe nach Bestätigung, Grenzen (Fehlversuche, Ablauf, pro Tag, Wartezeit), GUI."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_gui_admin
import test_phase2
from phosphor import auth, profile, verify
from phosphor.config import Config
from phosphor.db import MIGRATIONS, Database
from phosphor.gui import ValidationError, validate_config
from phosphor.gui_admin import Data
from phosphor.theme import Theme
from test_phase2 import ENTER, Client

CODE_RE = re.compile(r"\b(\d{6})\b")


def relay_config(**kw):
    return Config(email_verify=True, relay_host="mail.test", relay_from="bbs@example.org", bbs_name="Testbox",
                  verify_level=5, new_user_level=10, **kw)


class FakeRelay:
    """Ersetzt `verify.send_via_relay`: sammelt Mails, kann scheitern."""

    def __init__(self):
        self.mails, self.fail = [], False

    def __call__(self, cfg, to_addr, subject, body, reply_to, sender_name, bare=False):
        if self.fail:
            raise OSError("relay down")
        self.mails.append({"to": to_addr, "subject": subject, "body": body, "bare": bare})

    def code(self, n=-1):
        return CODE_RE.search(self.mails[n]["body"]).group(1)


class HelperTests(unittest.TestCase):
    def test_active_needs_switch_and_relay(self):
        self.assertTrue(verify.active(relay_config()))
        self.assertFalse(verify.active(Config(email_verify=True)))                                  # ohne Relay nicht
        self.assertFalse(verify.active(Config(email_verify=True, relay_host="h")))                  # ohne Absender nicht
        self.assertFalse(verify.active(Config(relay_host="h", relay_from="a@b.de")))                # ausgeschaltet

    def test_email_becomes_required_only_when_verification_is_active(self):
        on, off = relay_config(reg_fields=["real_name"]), Config(reg_fields=["real_name"])
        self.assertIn("email", profile.active_fields(on))
        self.assertIn("email", profile.required_fields(on))
        self.assertNotIn("email", profile.active_fields(off))
        self.assertNotIn("email", profile.required_fields(off))

    def test_codes_are_six_digits_and_vary(self):
        codes = {verify.new_code() for _ in range(50)}
        self.assertTrue(all(re.fullmatch(r"\d{6}", c) for c in codes))
        self.assertGreater(len(codes), 30)


class DbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.uid = self.db.create_user("neu", "h", level=5, email="a@example.org")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def row(self):
        return self.db.get_user(self.uid)

    def test_new_accounts_start_unverified(self):
        self.assertEqual(self.row()["email_verified"], 0)

    def test_correct_code_verifies_and_is_single_use(self):
        self.db.set_verify_code(self.uid, "123456", int(time.time()) + 600)
        self.assertEqual(self.db.check_verify_code(self.uid, " 123456 "), "ok")               # Leerzeichen am Rand stören nicht
        self.assertEqual(self.row()["email_verified"], 1)
        self.assertEqual(self.db.check_verify_code(self.uid, "123456"), "none")               # nur einmal verwendbar

    def test_code_is_stored_only_as_a_hash(self):
        self.db.set_verify_code(self.uid, "424242", int(time.time()) + 600)
        stored = self.row()["verify_hash"]
        self.assertNotIn("424242", stored)
        self.assertEqual(len(stored), 64)
        other = self.db.create_user("zwei", "h", level=5)
        self.db.set_verify_code(other, "424242", int(time.time()) + 600)
        self.assertNotEqual(stored, self.db.get_user(other)["verify_hash"])                    # an das Konto gebunden

    def test_a_code_does_not_work_for_another_account(self):
        other = self.db.create_user("zwei", "h", level=5)
        self.db.set_verify_code(self.uid, "111111", int(time.time()) + 600)
        self.db.set_verify_code(other, "222222", int(time.time()) + 600)
        self.assertEqual(self.db.check_verify_code(other, "111111"), "bad")
        self.assertEqual(self.db.get_user(other)["email_verified"], 0)

    def test_wrong_codes_count_and_lock_after_five(self):
        self.db.set_verify_code(self.uid, "123456", int(time.time()) + 600)
        for i in range(4):
            self.assertEqual(self.db.check_verify_code(self.uid, "000000"), "bad", i)
        self.assertEqual(self.db.check_verify_code(self.uid, "000000"), "locked")              # der fünfte falsche
        self.assertEqual(self.db.check_verify_code(self.uid, "123456"), "none")                # der richtige Code ist verfallen
        self.assertEqual(self.row()["email_verified"], 0)

    def test_expired_code(self):
        self.db.set_verify_code(self.uid, "123456", 1000)
        self.assertEqual(self.db.check_verify_code(self.uid, "123456", now=2000), "expired")
        self.assertEqual(self.db.check_verify_code(self.uid, "123456", now=500), "none")        # und ist danach weg

    def test_no_code_means_none(self):
        self.assertEqual(self.db.check_verify_code(self.uid, "123456"), "none")
        self.assertEqual(self.db.check_verify_code(self.uid, ""), "none")
        self.assertEqual(self.db.check_verify_code(99999, "123456"), "none")

    def test_new_code_replaces_the_old_one_and_resets_the_counter(self):
        self.db.set_verify_code(self.uid, "111111", int(time.time()) + 600)
        self.db.check_verify_code(self.uid, "000000")
        self.db.set_verify_code(self.uid, "222222", int(time.time()) + 600)
        self.assertEqual(self.row()["verify_tries"], 0)
        self.assertEqual(self.db.check_verify_code(self.uid, "111111"), "bad")
        self.assertEqual(self.db.check_verify_code(self.uid, "222222"), "ok")

    def test_deleting_an_account_clears_the_state(self):
        self.db.set_verify_code(self.uid, "123456", int(time.time()) + 600)
        self.db.update_user(self.uid, email_verified=1)
        self.db.anonymize_user(self.uid)
        r = self.row()
        self.assertEqual((r["email_verified"], r["verify_hash"], r["verify_expires"], r["email"]), (0, "", 0, ""))


class MigrationTests(unittest.TestCase):
    def test_migration_16_marks_existing_accounts_as_verified(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = sqlite3.connect(str(path), isolation_level=None)
            for sql in MIGRATIONS[:15]:
                con.executescript(sql)
            con.execute("INSERT INTO users (handle, pw_hash, created) VALUES ('alt', 'h', 1)")
            con.execute("PRAGMA user_version=15")
            con.close()
            db = Database(path)
            try:
                self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
                self.assertGreaterEqual(len(MIGRATIONS), 16)
                self.assertEqual(db.get_user_by_handle("alt")["email_verified"], 1)               # niemand wird ausgesperrt
                self.assertEqual(db.get_user(db.create_user("neu", "h"))["email_verified"], 0)
            finally:
                db.close()


class SendCodeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.cfg = relay_config(verify_daily=3, verify_minutes=15)
        self.relay = FakeRelay()
        self._orig = verify.send_via_relay
        verify.send_via_relay = self.relay
        self.uid = self.db.create_user("neu", "h", level=5, email="neu@example.org", lang="de")
        server = SimpleNamespace(config=self.cfg, db=self.db, theme=Theme(Path(self.tmp.name), "default"))
        self.s = SimpleNamespace(server=server)

    def tearDown(self):
        verify.send_via_relay = self._orig
        self.db.close()
        self.tmp.cleanup()

    def user(self):
        return self.db.get_user(self.uid)

    def reset_cooldown(self):
        self.db.kv_set("verify", "u%d:last" % self.uid, "0")

    async def test_sends_one_plain_mail_with_the_code(self):
        self.assertEqual(await verify.send_code(self.s, self.user()), "sent")
        mail = self.relay.mails[0]
        self.assertEqual(mail["to"], "neu@example.org")
        self.assertTrue(mail["bare"])
        self.assertIn("Testbox", mail["subject"])
        self.assertIn("15 Minuten", mail["body"])                                           # Gültigkeit steht in der Mail (Sprache de)
        self.assertEqual(self.db.check_verify_code(self.uid, self.relay.code()), "ok")

    async def test_mail_language_follows_the_account(self):
        self.db.update_user(self.uid, lang="en")
        await verify.send_code(self.s, self.user())
        self.assertIn("valid for 15 minutes", self.relay.mails[0]["body"])

    async def test_cooldown_between_codes(self):
        self.assertEqual(await verify.send_code(self.s, self.user()), "sent")
        self.assertEqual(await verify.send_code(self.s, self.user()), "wait")
        self.assertEqual(len(self.relay.mails), 1)
        first = self.relay.code()
        self.assertEqual(self.db.check_verify_code(self.uid, first), "ok")                  # der erste Code blieb gültig

    async def test_daily_limit(self):
        for _ in range(3):
            self.reset_cooldown()
            self.assertEqual(await verify.send_code(self.s, self.user()), "sent")
        self.reset_cooldown()
        self.assertEqual(await verify.send_code(self.s, self.user()), "limit")
        self.assertEqual(len(self.relay.mails), 3)

    async def test_failed_sends_count_and_leave_no_code(self):
        self.relay.fail = True
        for _ in range(3):
            self.reset_cooldown()
            self.assertEqual(await verify.send_code(self.s, self.user()), "fail")
            self.assertEqual(self.user()["verify_hash"], "")
        self.reset_cooldown()
        self.relay.fail = False
        self.assertEqual(await verify.send_code(self.s, self.user()), "limit")               # Fehlschläge zählen mit

    async def test_failure_log_never_contains_the_code(self):
        self.relay.fail = True
        with self.assertLogs("phosphor.verify", level="INFO") as cm:
            await verify.send_code(self.s, self.user())
        self.assertIn("OSError", "\n".join(cm.output))
        self.assertNotRegex("\n".join(cm.output), r"\b\d{6}\b")
        self.relay.fail = False
        self.reset_cooldown()
        with self.assertLogs("phosphor.verify", level="INFO") as cm:
            await verify.send_code(self.s, self.user())
        self.assertNotIn(self.relay.code(), "\n".join(cm.output))

    async def test_bad_or_missing_address_sends_nothing(self):
        for bad in ("", "kein-at", "a@b", "x@example.org\nBcc: v@example.org", "a b@example.org", "x@example.org, y@example.org"):
            self.db.update_user(self.uid, email=bad)
            self.reset_cooldown()
            self.assertEqual(await verify.send_code(self.s, self.user()), "noaddr", repr(bad))
        self.assertEqual(self.relay.mails, [])


class FlowTests(test_phase2.Phase2Tests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        c = self.server.config
        c.email_verify, c.relay_host, c.relay_from, c.bbs_name = True, "mail.test", "bbs@example.org", "Testbox"
        c.verify_level, c.new_user_level = 5, 10
        self.relay = FakeRelay()
        self._orig = verify.send_via_relay
        verify.send_via_relay = self.relay

    async def asyncTearDown(self):
        verify.send_via_relay = self._orig
        await super().asyncTearDown()

    async def register(self, handle, email="neu@example.org", pw="Secret1!x"):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("Choose a handle")
        c.send(handle + ENTER)
        await c.expect("Choose a password")
        c.send(pw + ENTER)
        await c.expect("Repeat password")
        c.send(pw + ENTER)
        await c.expect("First name")
        c.send(ENTER)
        await c.expect("E-mail (required)")                                   # Pflichtfeld, nicht „optional“
        c.send(email + ENTER)
        await c.expect("Location")
        c.send(ENTER)
        await c.expect("Account created")
        return c

    def user(self, handle):
        return self.db.get_user_by_handle(handle)

    async def test_registration_gives_the_start_level_until_the_code_is_entered(self):
        c = await self.register("newbie")
        await c.expect("Sending a verification code to neu@example.org")
        await c.expect("Code sent")
        await c.expect("Enter code")
        self.assertEqual(self.user("newbie")["level"], 5)                      # noch das eingeschränkte Konto
        c.send(self.relay.code() + ENTER)
        await c.expect("E-mail verified. Your account is now level 10.")
        u = self.user("newbie")
        self.assertEqual((u["level"], u["email_verified"], u["verify_hash"]), (10, 1, ""))
        self.assertEqual(len(self.relay.mails), 1)

    async def test_wrong_code_then_the_right_one(self):
        c = await self.register("newbie")
        await c.expect("Enter code")
        c.send("000000" + ENTER)
        await c.expect("Wrong code.")
        await c.expect("Enter code")
        c.send(self.relay.code() + ENTER)
        await c.expect("E-mail verified")
        self.assertEqual(self.user("newbie")["level"], 10)

    async def test_five_wrong_codes_lock_the_code(self):
        c = await self.register("newbie")
        for _ in range(2):                                                    # nach den Eingaben endet die Frage und bleibt gesperrt
            await c.expect("Enter code")
            c.send("000000" + ENTER)
            await c.expect("Wrong code.")
        await c.expect("Enter code")
        c.send("000000" + ENTER)
        await c.expect("Wrong code.")
        self.db.set_verify_code(self.user("newbie")["id"], self.relay.code(), int(time.time()) + 600)
        self.db.conn.execute("UPDATE users SET verify_tries=4 WHERE handle='newbie'")
        await c.expect("Enter code")
        c.send("000000" + ENTER)
        await c.expect("Too many wrong tries")
        self.assertEqual(self.user("newbie")["level"], 5)
        self.assertEqual(self.user("newbie")["verify_hash"], "")

    async def test_enter_postpones_and_the_login_reminds(self):
        c = await self.register("newbie")
        await c.expect("Enter code")
        c.send(ENTER)
        await c.expect("You can verify later in your profile (B).")
        await c.expect("Your e-mail address is not verified yet. Profile, key B.")
        self.assertEqual((self.user("newbie")["level"], self.user("newbie")["email_verified"]), (5, 0))

    async def test_profile_key_b_completes_the_verification_later(self):
        uid = self.db.create_user("spaet", auth.hash_password("password1"), level=5, email="spaet@example.org")
        c = await self.login("spaet", before="not verified yet")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("B")
        await c.expect("Sending a verification code to spaet@example.org")
        await c.expect("Enter code")
        c.send(self.relay.code() + ENTER)
        await c.expect("E-mail verified. Your account is now level 10.")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        c.send("B")
        await c.expect("already verified")
        self.assertEqual(self.db.get_user(uid)["level"], 10)

    async def test_r_asks_for_a_new_code_but_respects_the_wait(self):
        c = await self.register("newbie")
        await c.expect("Enter code")
        c.send("R" + ENTER)
        await c.expect("Please wait a moment before asking for a new code.")
        self.assertEqual(len(self.relay.mails), 1)
        self.db.kv_set("verify", "u%d:last" % self.user("newbie")["id"], "0")
        c = await self.register("zweiter", email="z@example.org")
        await c.expect("Enter code")
        self.db.kv_set("verify", "u%d:last" % self.user("zweiter")["id"], "0")
        c.send("R" + ENTER)
        await c.expect("Code sent")
        await c.expect("Enter code")
        c.send(self.relay.code() + ENTER)                                     # der neue Code gilt, der alte nicht mehr
        await c.expect("E-mail verified")
        self.assertEqual(len(self.relay.mails), 3)

    async def test_mail_failure_is_reported_and_registration_survives(self):
        self.relay.fail = True
        c = await self.register("newbie")
        await c.expect("The mail could not be sent.")
        self.assertEqual((self.user("newbie")["level"], self.user("newbie")["verify_hash"]), (5, ""))
        self.assertIsNotNone(self.user("newbie"))

    async def test_a_higher_level_account_is_not_changed_by_verifying(self):
        uid = self.db.create_user("vip", auth.hash_password("password1"), level=50, email="vip@example.org")
        c = await self.login("vip", before="not verified yet")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("B")
        await c.expect("Enter code")
        c.send(self.relay.code() + ENTER)
        await c.expect("E-mail verified. Your account is now level 50.")
        self.assertEqual(self.db.get_user(uid)["level"], 50)

    async def test_changing_the_address_needs_a_new_verification(self):
        self.db.update_user(self.alice, email="alt@example.org", email_verified=1)
        c = await self.login("alice")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("E")
        await c.expect("Number")
        c.send("2" + ENTER)                                                  # in der Liste: E-Mail
        await c.expect("E-mail")
        c.send("neu@example.org" + ENTER)
        await c.expect("New address: it must be verified again")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Number")
        c.send(ENTER)
        await c.expect("My Profile")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["email"], u["email_verified"]), ("neu@example.org", 0))

    async def test_same_address_keeps_the_verification(self):
        self.db.update_user(self.alice, email="alt@example.org", email_verified=1)
        c = await self.login("alice")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("E")
        await c.expect("Number")
        c.send("2" + ENTER)
        await c.expect("E-mail")
        c.send("ALT@example.org" + ENTER)                                    # nur andere Schreibweise
        await c.expect("Number")
        c.send(ENTER)
        await c.expect("My Profile")
        self.assertEqual(self.db.get_user(self.alice)["email_verified"], 1)

    async def test_profile_shows_the_status(self):
        self.db.update_user(self.alice, email_verified=1)
        c = await self.login("alice")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("I")
        await c.expect("E-mail status")
        await c.expect("verified")

    async def test_nothing_changes_when_the_feature_is_off(self):
        self.server.config.email_verify = False
        c = await self.register_plain("frei")
        await c.expect("Account created")
        self.assertEqual((self.user("frei")["level"], self.relay.mails), (10, []))
        c.send(" ")

    async def register_plain(self, handle):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("Choose a handle")
        c.send(handle + ENTER)
        await c.expect("Choose a password")
        c.send("Secret1!x" + ENTER)
        await c.expect("Repeat password")
        c.send("Secret1!x" + ENTER)
        await c.expect("First name (optional)")                                 # ohne Bestätigung bleibt die Adresse freiwillig
        c.send(ENTER)
        await c.expect("E-mail (optional)")
        c.send(ENTER)
        await c.expect("Location")
        c.send(ENTER)
        return c

    async def test_b_says_off_without_relay(self):
        self.server.config.relay_host = ""
        c = await self.login("alice")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")
        c.send("B")
        await c.expect("not enabled on this BBS")

    async def test_required_email_cannot_be_skipped(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("NEW" + ENTER)
        await c.expect("Choose a handle")
        c.send("ohnemail" + ENTER)
        await c.expect("Choose a password")
        c.send("Secret1!x" + ENTER)
        await c.expect("Repeat password")
        c.send("Secret1!x" + ENTER)
        await c.expect("First name")
        c.send(ENTER)
        for _ in range(3):
            await c.expect("E-mail (required)")
            c.send(ENTER)
        self.assertIsNone(self.user("ohnemail"))                              # drei leere Antworten: abgebrochen

    async def test_menu_texts_exist_in_both_languages(self):
        for lang in ("de", "en"):
            for key in ("menu.profile.verify", "verify.mail.subject", "verify.mail.body", "verify.sending", "verify.send.sent",
                        "verify.send.limit", "verify.send.wait", "verify.send.noaddr", "verify.send.fail", "verify.ask",
                        "verify.later", "verify.code.bad", "verify.code.expired", "verify.code.locked", "verify.code.none",
                        "verify.ok", "verify.hint", "verify.off", "verify.already", "verify.pending", "verify.changed",
                        "verify.status", "verify.status.yes", "verify.status.no", "reg.email.req", "reg.realname.req"):
                self.assertNotEqual(self.server.theme.t(lang, key), key, (lang, key))


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = test_gui_admin.make_instance(self.tmp.name)
        self.d = Data(self.base)
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sysop_sets_and_clears_the_flag(self):
        self.assertFalse(self.d.user(self.alice)["email_verified"])
        db = Database(self.base / "data" / "bbs.db")
        db.set_verify_code(self.alice, "123456", int(time.time()) + 600)
        db.close()
        self.d.user_update(self.alice, email_verified=True)
        self.assertTrue(self.d.user(self.alice)["email_verified"])
        db = Database(self.base / "data" / "bbs.db")
        self.assertEqual(db.get_user(self.alice)["verify_hash"], "")                  # offener Code ist dann überflüssig
        db.close()
        self.d.user_update(self.alice, email_verified=False)
        self.assertFalse(self.d.user(self.alice)["email_verified"])

    def test_flag_is_validated_and_audited(self):
        with self.assertRaises(ValueError):
            self.d.user_update(self.alice, email_verified="vielleicht")
        self.d.write("user_update", {"id": self.alice, "email_verified": True})
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] set email_verified of alice to 1", log)

    def test_settings_validate(self):
        base = Config()
        cfg = validate_config({"email_verify": True, "verify_level": 3, "verify_minutes": 10, "verify_daily": 2}, base)
        self.assertEqual((cfg.email_verify, cfg.verify_level, cfg.verify_minutes, cfg.verify_daily), (True, 3, 10, 2))
        for bad in ({"verify_minutes": 0}, {"verify_minutes": 5000}, {"verify_daily": 0}, {"verify_level": 300}, {"verify_level": -1}):
            with self.assertRaises(ValidationError, msg=str(bad)):
                validate_config(bad, base)

    def test_page_has_the_checkbox(self):
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for needle in ("E-Mail bestätigt", "email_verified: verified.checked"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
