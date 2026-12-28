"""Bildfolgen und Blinken: in Texten (|AN, |BL), in Anzeigedateien ({{ANIM}}) und im ANSI-Editor."""
import asyncio
import unittest

from phosphor import ansiart, ticker
from phosphor.terminal import Terminal, esc


class Stream:
    width, height = 80, 25

    def __init__(self):
        self.out = ""

    def write(self, text):
        self.out += text

    async def drain(self):
        pass


def terminal():
    t = Terminal(Stream())
    t.ansi = True
    return t


class FileTests(unittest.TestCase):
    def test_round_trip(self):
        text = ansiart.to_pipe([{"c": "x", "f": "7", "b": "0"}], 80, False,
                               [{"row": 2, "col": 3, "speed": 4, "fg": 14, "bg": 0, "frames": ["-", "\\", "|", "/"]},
                                {"row": 1, "col": 1, "speed": 2, "fg": 12, "bg": 0, "frames": ["NEU!", ""]}])
        found = ansiart.parse(text)["tickers"]
        self.assertEqual(found[0]["frames"], ["-", "\\", "|", "/"])
        self.assertEqual(found[1]["frames"], ["NEU!", "    "])
        self.assertEqual(found[1]["width"], 4)

    def test_user_text_cannot_start_one(self):
        self.assertEqual(ticker.extract(esc("{{ANIM 1,1,2,7,0:a,b}}"))[1], [])
        self.assertNotIn("|BL[", esc("|BL[x]"))


class TextTests(unittest.TestCase):
    def test_inline(self):
        t = terminal()
        asyncio.run(t.send("|CL|14Dreh |AN[4:-,+] und |12|BL[NEU]!"))
        self.assertEqual([a["shown"] for a in t._tickers], [["-", "+"], ["NEU", "   "]])
        self.assertIn("Dreh ", t.stream.out)
        self.assertNotIn("|AN", t.stream.out)
        self.assertIn("+", t._frames(0.3))
        self.assertIn("   ", t._frames(0.6))

    def test_screen_token(self):
        t = terminal()
        asyncio.run(t.send("|CL{{ANIM 2,3,2,14,0:AB,CD}}Hallo"))
        self.assertIn("\x1b[2;3H", t.stream.out)
        self.assertIn("AB", t.stream.out)
        self.assertIn("CD", t._frames(0.6))

    def test_scrolling_text_still_works(self):
        t = terminal()
        asyncio.run(t.send("|CL|TK[10,5:Lauftext]"))
        self.assertEqual(t._tickers[0]["shown"], "Lauftext")

    def test_preview_frames(self):
        self.assertEqual(ticker.at_time("a |AN[4:-,+] |BL[x]", 0), "a - x")
        self.assertEqual(ticker.at_time("a |AN[4:-,+] |BL[x]", 0.5), "a -  ")


if __name__ == "__main__":
    unittest.main()
