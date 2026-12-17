"""Gerahmtes, scrollbares ANSI-Layout der Bretter-, Nachrichten- und Dateilisten."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.listview import clip, pad, plain_title, thumb, visible_len
from test_phase24 import raw_until
from test_phase5a import Base, ENTER
from test_phosphor import Client


class HelperTests(unittest.TestCase):
    def test_clip_and_pad_keep_colour_codes_and_literal_bars(self):
        self.assertEqual(clip("|15ab|11cd", 3), "|15ab|11c")
        self.assertEqual(clip("a|PIb", 2), "a|PI")
        self.assertEqual(visible_len(pad("|09x|PI", 6)), 6)
        self.assertEqual(plain_title("|11=== Dateibereiche ==="), "Dateibereiche")

    def test_thumb_reaches_both_ends(self):
        self.assertEqual(thumb(100, 0, 10, 10)[0], 0)
        at, size = thumb(100, 90, 10, 10)
        self.assertEqual(at + size, 10)


class FrameTests(Base):
    async def open_areas(self, screen_head=None):
        for n in range(40):
            self.db.create_area("x%d" % n, "Brett %02d" % n, "")
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for expect, answer in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER), ("press any key", " ")):
            await c.expect(expect)
            c.send(answer)
        await c.expect("Main Menu")
        c.send("M")
        await c.expect("Message")
        c.send("A")
        return c

    async def test_board_list_is_framed_and_scrolls(self):
        c = await self.open_areas()
        first = await raw_until(c, "1/43")
        for char in ("\xe2\x95\x94", "\xe2\x96\x88", "\xe2\x96\x91"):                 # ╔ █ ░ als UTF-8-Bytes
            self.assertIn(char, first + c.buf)
        c.send("\x1b[F")                                                             # Ende
        await raw_until(c, "43/43")


if __name__ == "__main__":
    unittest.main()
