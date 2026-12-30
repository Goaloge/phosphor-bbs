"""Schreiben ist in Brettliste und Nachrichtenliste sichtbar (Taste W)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import unittest
from pathlib import Path

from test_phase5a import Base, ENTER
from test_phosphor import Client

LANG = Path(__file__).resolve().parent.parent / "phosphor" / "themes" / "default" / "lang"


class WriteHintTests(unittest.TestCase):
    def test_both_lists_name_the_write_key_and_fit_80_columns(self):
        for lang in ("de", "en"):
            table = json.loads((LANG / (lang + ".json")).read_text(encoding="utf-8"))
            for key in ("tree.hint.sub", "msg.list.hint"):
                self.assertIn("W ", table[key], (lang, key))
                self.assertLess(len(table[key]), 80, (lang, key))


class LightbarTests(Base):
    async def areas(self):
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for wait, keys in (("Language", "E"), ("Choose", "2"), ("Handle", "sysop" + ENTER), ("Password", "password1" + ENTER),
                           ("press any key", ENTER), ("Messages", "M"), ("Message areas", "A")):
            await c.expect(wait)
            c.buf = ""
            c.send(keys)
        await c.expect("W write")
        return c

    async def test_w_writes_into_the_marked_board(self):
        c = await self.areas()
        c.buf = ""
        c.send("W")
        await c.expect("Subject")

    async def test_the_note_of_an_empty_board_starts_on_a_clean_screen(self):
        c = await self.areas()
        c.buf = ""
        c.send(ENTER)
        await c.expect("\x1b[2J")                 # erst leeren, dann die Meldung
        await c.expect("No messages")


if __name__ == "__main__":
    unittest.main()
