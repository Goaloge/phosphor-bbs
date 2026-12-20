# Registrierung mit Vor- und Nachname, weiteren Angaben und persönlichen Einstellungen.
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_phase2
from phosphor import profile
from phosphor.gui import validate_config
from test_phase2 import ENTER, Client


class RegistrationTests(test_phase2.Phase2Tests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.server.config.reg_fields = ["real_name", "zipcode", "mobile", "user_note", "hotkeys", "editor", "msg_index",
                                         "date_format", "screen", "protocol"]
        self.server.config.reg_required = ["real_name"]

    async def test_first_and_last_name_and_preferences_are_stored(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for wait, answer in (("Language", None), ("Choose", "3"), ("Handle", "NEW" + ENTER), ("Choose a handle", "carol" + ENTER),
                             ("Choose a password", "Secret1!x" + ENTER), ("Repeat password", "Secret1!x" + ENTER),
                             ("First name", ENTER), ("First name", "Carol" + ENTER), ("Last name", "Jones" + ENTER),
                             ("ZIP code", "12345" + ENTER), ("Mobile phone", "0170 1234" + ENTER), ("About you", "hi" + ENTER),
                             ("selection bar", "n"), ("full-screen editor", "n"), ("subject list", "n"), ("Date:", "2" + ENTER),
                             (":", "100" + ENTER), (":", "30" + ENTER), ("Transfer", "y" + ENTER)):
            await c.expect(wait)
            c.send(answer if answer is not None else "E")
        await c.expect("Account created")
        u = self.db.get_user_by_handle("carol")
        self.assertEqual((u["real_name"], u["zipcode"], u["mobile"], u["user_note"]), ("Carol Jones", "12345", "0170 1234", "hi"))
        self.assertEqual((u["menu_mode"], u["editor_mode"], u["msg_index"], u["date_format"], u["protocol"]),
                         ("hotkeys", "line", "off", "dmy", "Y"))
        self.db.anonymize_user(u["id"])
        u = self.db.get_user(u["id"])
        self.assertEqual((u["zipcode"], u["mobile"], u["user_note"], u["real_name"]), ("", "", "", ""))


class HelperTests(unittest.TestCase):
    def test_date_format_follows_the_caller(self):
        stamp = time.mktime((2026, 12, 31, 14, 5, 0, 0, 0, -1))
        token = profile.DATE_FORMAT.set("dmy")
        try:
            self.assertEqual(profile.format_time(stamp), "31.12.2026 14:05")
        finally:
            profile.DATE_FORMAT.reset(token)
        self.assertEqual(profile.format_time(stamp, False), "2026-12-31")

    def test_settings_accept_preferences_only_as_questions(self):
        import tempfile
        from phosphor.config import Config
        from phosphor.gui import ValidationError
        with tempfile.TemporaryDirectory() as d:
            validate_config({"reg_fields": "real_name,theme"}, Config(), Path(d))
            with self.assertRaises(ValidationError):
                validate_config({"reg_required": "theme"}, Config(), Path(d))


if __name__ == "__main__":
    unittest.main()
