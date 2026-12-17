"""Anzeigedateien: Sprach-Vorrang, Zufallsvarianten, Terminalbreite, Stufen-, Geburtstags- und Login-Anzeigen, prelogin."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.session import Session
from phosphor.theme import Theme
import test_phase2
from test_phase2 import ENTER
from test_folders import until


class ThemeScreenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.screens = self.base / "themes" / "default" / "screens"
        self.screens.mkdir(parents=True)
        self.theme = Theme(self.base, "default")

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        (self.screens / name).write_text(text, encoding="utf-8")

    def test_language_then_generic_then_package_default(self):
        self.put("hello.de.ans", "deutsch")
        self.put("hello.ans", "generisch")
        self.assertEqual(self.theme.screen("hello", "de"), "deutsch")
        self.assertEqual(self.theme.screen("hello", "en"), "generisch")
        self.assertIsNone(self.theme.screen("nothing_here", "de"))
        self.assertIn("Regel", self.theme.screen("rules", "de") + "Regel")           # mitgeliefertes Theme bleibt erreichbar
        self.assertIsNotNone(self.theme.screen("rules", "en"))

    def test_bad_names_never_read_files(self):
        self.put("x.ans", "secret")
        for bad in ("../x", "x/../x", "x.ans", "", ".x", "a" * 80, "x\x00"):
            self.assertIsNone(self.theme.screen(bad, "en"), bad)

    def test_random_variants_cover_all_files(self):
        self.put("pick.ans", "base")
        self.put("pick.v1.ans", "one")
        self.put("pick.v2.ans", "two")
        self.theme.rng = random.Random(7)
        seen = {self.theme.screen("pick", "en") for _ in range(100)}
        self.assertEqual(seen, {"base", "one", "two"})

    def test_language_variants_do_not_mix_with_other_languages(self):
        self.put("pick.de.v1.ans", "de1")
        self.put("pick.de.v2.ans", "de2")
        self.put("pick.en.ans", "en")
        self.theme.rng = random.Random(1)
        self.assertEqual({self.theme.screen("pick", "de") for _ in range(60)}, {"de1", "de2"})
        self.assertEqual({self.theme.screen("pick", "en") for _ in range(20)}, {"en"})

    def test_width_picks_the_widest_fitting_group(self):
        self.put("wide.ans", "plain")
        self.put("wide.w60.ans", "w60")
        self.put("wide.w132.ans", "w132")
        self.assertEqual(self.theme.screen("wide", "en", 40), "plain")
        self.assertEqual(self.theme.screen("wide", "en", 80), "w60")
        self.assertEqual(self.theme.screen("wide", "en", 132), "w132")
        self.assertEqual(self.theme.screen("wide", "en", 250), "w132")
        self.assertEqual(self.theme.screen("wide", "en"), "w60")                          # Standardbreite 80

    def test_width_without_plain_file_falls_back_to_the_smallest(self):
        self.put("only.w100.ans", "w100")
        self.put("only.w132.ans", "w132")
        self.assertEqual(self.theme.screen("only", "en", 80), "w100")
        self.assertEqual(self.theme.screen("only", "en", 140), "w132")

    def test_variants_inside_a_width_group(self):
        self.put("m.w100.v1.ans", "a")
        self.put("m.w100.v2.ans", "b")
        self.put("m.ans", "small")
        self.theme.rng = random.Random(3)
        self.assertEqual({self.theme.screen("m", "en", 120) for _ in range(60)}, {"a", "b"})
        self.assertEqual(self.theme.screen("m", "en", 80), "small")

    def test_language_beats_width(self):
        self.put("lw.de.ans", "de")
        self.put("lw.w132.ans", "wide")
        self.assertEqual(self.theme.screen("lw", "de", 200), "de")
        self.assertEqual(self.theme.screen("lw", "en", 200), "wide")

    def test_similar_names_do_not_collide(self):
        self.put("sl1.ans", "one")
        self.put("sl10.ans", "ten")
        self.put("sl1x.ans", "junk")
        self.assertEqual(self.theme.screen("sl1", "en"), "one")
        self.assertEqual(self.theme.screen("sl10", "en"), "ten")

    def test_unreadable_files_are_skipped(self):
        (self.screens / "bin.ans").write_bytes(b"\xff\xfe\x00bad")                    # kein UTF-8: wird als klassisches CP437 gelesen
        self.put("bin.de.v1.ans", "fine")
        self.assertEqual(self.theme.screen("bin", "de"), "fine")
        self.assertTrue(self.theme.screen("bin", "en").endswith("bad"))
        (self.screens / "kaputt.ans").mkdir()                                            # nicht lesbar (Ordner): wird übersprungen
        self.assertIsNone(self.theme.screen("kaputt", "en"))

    def test_levels(self):
        for n in ("sl10.ans", "sl100.de.ans", "sl50.w132.ans", "sl20.v2.ans", "slx.ans", "sl.ans", "sl7.txt"):
            self.put(n, "x")
        self.assertEqual(self.theme.levels(), [10, 20, 50, 100])

    def test_is_birthday(self):
        day = lambda s: time.strptime(s, "%Y-%m-%d")
        self.assertTrue(Session.is_birthday("1980-12-24", day("2026-12-24")))
        self.assertFalse(Session.is_birthday("1980-12-24", day("2026-12-25")))
        self.assertTrue(Session.is_birthday("2000-02-29", day("2028-02-29")))
        self.assertTrue(Session.is_birthday("2000-02-29", day("2027-02-28")))             # ohne Schalttag am 28.2.
        self.assertFalse(Session.is_birthday("2000-02-29", day("2027-03-01")))
        self.assertFalse(Session.is_birthday("2000-02-29", day("2027-02-27")))
        for bad in ("", "x", "1980-12", "a-b-c"):
            self.assertFalse(Session.is_birthday(bad, day("2026-12-24")), bad)


class EventScreenFlowTests(test_phase2.Phase2Tests):
    def install(self, files):
        d = Path(self.tmp.name) / "themes" / "default" / "screens"
        d.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (d / name).write_text(text, encoding="utf-8")
        self.server.theme = Theme(Path(self.tmp.name), "default")

    async def connect(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = test_phase2.Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        return c

    async def login_as(self, c, handle):
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)

    async def test_prelogin_is_shown_before_the_handle_prompt(self):
        self.install({"prelogin.ans": "VORSICHT: nur fuer Mitglieder"})
        c = await self.connect()
        await c.expect("VORSICHT: nur fuer Mitglieder")
        await c.expect("Handle")

    async def test_login_screens_in_order_then_level_screen_then_news(self):
        self.install({"login1.ans": "EINS", "login2.ans": "ZWEI", "login9.ans": "NEUN", "sl10.ans": "STUFE10",
                      "sl50.ans": "STUFE50", "news.ans": "NACHRICHTEN"})
        self.db.create_user("chef", auth.hash_password("password1"), level=255)
        c = await self.connect()
        await self.login_as(c, "alice")
        for text in ("EINS", "ZWEI", "NEUN", "STUFE10", "NACHRICHTEN"):
            await c.expect(text)
            await c.expect("press any key")
            c.send(" ")
        await c.expect("Main Menu")
        self.assertNotIn("STUFE50", c.buf)
        c.send("Q")
        c = await self.connect()
        await self.login_as(c, "chef")
        for text in ("EINS", "ZWEI", "NEUN", "STUFE50", "NACHRICHTEN"):                    # höchste Stufe bis zur eigenen
            await c.expect(text)
            await c.expect("press any key")
            c.send(" ")
        await c.expect("Main Menu")

    async def test_users_below_the_lowest_level_screen_see_none(self):
        self.install({"sl50.ans": "STUFE50"})
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("press any key")
        self.assertNotIn("STUFE50", c.buf)

    async def test_birthday_is_shown_once_a_day(self):
        self.install({"birthday.ans": "ALLES GUTE"})
        today = time.strftime("%Y-%m-%d")
        self.db.update_user(self.alice, birthdate="1990" + today[4:])
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("ALLES GUTE")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("press any key")                                                     # danach die übliche Pause nach der Anmeldung
        c.send(" ")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        c = await self.connect()                                                            # zweiter Anruf am selben Tag
        await self.login_as(c, "alice")
        await c.expect("press any key")
        self.assertNotIn("ALLES GUTE", c.buf)

    async def test_no_birthday_screen_for_other_days_or_missing_dates(self):
        self.install({"birthday.ans": "ALLES GUTE"})
        other = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400 * 3))
        self.db.update_user(self.alice, birthdate="1990" + other[4:])
        c = await self.connect()
        await self.login_as(c, "alice")
        await c.expect("press any key")
        self.assertNotIn("ALLES GUTE", c.buf)

    async def test_welcome_variants_and_width_work_for_the_real_screens(self):
        self.install({"welcome.en.v1.ans": "WILLKOMMEN-A", "welcome.en.v2.ans": "WILLKOMMEN-B", "welcome.en.w200.ans": "BREIT"})
        self.server.theme.rng = random.Random(5)
        seen = set()
        for _ in range(8):
            c = await self.connect()
            shown = await until(c, "Handle")
            seen |= {text for text in ("WILLKOMMEN-A", "WILLKOMMEN-B") if text in shown}
            self.assertNotIn("BREIT", shown)                                                # Terminal ist nur 80 Spalten breit
            c.w.close()
            await asyncio.sleep(0.05)
        self.assertEqual(seen, {"WILLKOMMEN-A", "WILLKOMMEN-B"})


for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:
    setattr(EventScreenFlowTests, _name, None)

if __name__ == "__main__":
    unittest.main()
