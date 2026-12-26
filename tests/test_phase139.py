"""Feiertagsbilder: Berechnung der Tage, eigene Regeln, Bilder und Anzeige nach der Anmeldung."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import datetime as dt
import unittest
from pathlib import Path
from unittest import mock

from test_phase5a import Base, ENTER
from test_phosphor import Client
from phosphor import holidays

ROOT = Path(__file__).resolve().parent.parent
D = dt.date


class CalendarTests(unittest.TestCase):
    def test_moving_days(self):
        for year, day in ((2024, D(2024, 3, 31)), (2026, D(2026, 4, 5)), (2027, D(2027, 3, 28)), (2038, D(2038, 4, 25))):
            self.assertEqual(holidays.easter(year), day)
        self.assertEqual(holidays.advent(2023, 4), D(2023, 12, 24))        # vierter Advent fällt auf Heiligabend
        self.assertEqual(holidays.advent(2026, 1), D(2026, 11, 29))
        self.assertEqual(holidays.today_names(D(2026, 5, 14)), ["ascension"])
        self.assertEqual(holidays.today_names(D(2026, 5, 24)), ["whitsun"])
        self.assertEqual(holidays.today_names(D(2023, 12, 24)), ["advent4", "xmaseve"])
        self.assertEqual(holidays.today_names(D(2026, 7, 7)), [])

    def test_own_rules_and_ranges_over_new_year(self):
        rules = ["23.05 = bbsgeburtstag", "27.12-02.01 = winter", "31.2 = gibtsnicht", "quatsch", "1.4 = Nein Danke"]
        self.assertEqual(holidays.today_names(D(2027, 5, 23), rules), ["bbsgeburtstag"])
        self.assertEqual(holidays.today_names(D(2027, 1, 1), rules), ["winter", "newyear"])
        self.assertEqual(holidays.today_names(D(2026, 12, 28), rules), ["winter"])
        self.assertEqual(holidays.today_names(D(2027, 1, 3), rules), [])
        self.assertIsNone(holidays.parse_rule("31.2 = gibtsnicht"))

    def test_every_holiday_has_a_picture_in_both_languages(self):
        screens = ROOT / "phosphor" / "themes" / "default" / "screens"
        for name in holidays.NAMES:
            for lang in ("de", "en"):
                self.assertTrue((screens / ("holiday_%s.%s.ans" % (name, lang))).exists(), (name, lang))


class ShownAfterLoginTests(Base):
    async def login(self, term="1"):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send(term)
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        return c

    async def test_picture_on_the_holiday_once_a_day(self):
        with mock.patch("phosphor.holidays.for_login", return_value=["xmas"]):
            c = await self.login()
            await c.expect("M E R R Y")
            c.send(" ")
            await c.expect("press any key")
            c.send(" ")
            await c.expect("Main Menu")
            c.w.close()
            second = await self.login()                      # zweiter Anruf am selben Tag: kein Bild mehr
            await second.expect("press any key")
            second.send(" ")
            await second.expect("Main Menu")
            self.assertNotIn("M E R R Y", second.buf)

    async def test_switched_off(self):
        self.server.config.holiday_screens = False
        with mock.patch("phosphor.holidays.for_login", return_value=["xmas"]):
            c = await self.login()
            await c.expect("press any key")
            c.send(" ")
            await c.expect("Main Menu")
            self.assertNotIn("M E R R Y", c.buf)


if __name__ == "__main__":
    unittest.main()
