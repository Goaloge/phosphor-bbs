"""0.72.0: Lauftexte in Anzeigedateien."""
import asyncio
import tempfile
import unittest
from pathlib import Path

from phosphor import ansiart, ticker
from phosphor.menus import _key_mark, fit_art
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.terminal import Terminal, esc


class Stream:
    width, height, charset = 80, 25, "utf-8"

    def __init__(self):
        self.out, self.key = "", None

    def write(self, text):
        self.out += text

    async def drain(self):
        pass

    async def read_key(self):
        await asyncio.sleep(0.6)
        return "x"


class TickerTests(unittest.TestCase):
    def test_editor_round_trip(self):
        t = {"row": 3, "col": 5, "width": 20, "speed": 8, "fg": 14, "bg": 1, "text": "Hallo |UN"}
        saved = ansiart.to_pipe([{"c": "AB", "f": "77", "b": "00"}], 80, True, [t])
        art = ansiart.parse(saved)
        self.assertEqual(art["tickers"], [t])
        self.assertEqual(art["rows"][0]["c"], "AB")

    def test_editor_saves_through_the_panel(self):
        with tempfile.TemporaryDirectory() as tmp:
            Config().save(Path(tmp) / "config" / "bbs.json")
            data = Data(Path(tmp))
            data.write("art_save", {"name": "lauf.ans", "rows": [{"c": "A", "f": "7", "b": "0"}], "tickers": [{"text": "Hallo"}]})
            self.assertEqual(data.read("art_load", {"name": "lauf.ans"})["tickers"][0]["text"], "Hallo")

    def test_runs_while_waiting_and_stops_on_clear(self):
        async def run():
            stream = Stream()
            term = Terminal(stream)
            term.ansi = True
            await term.send("|CL{{TICKER 2,3,6,20,15,0:Hallo |UN}}Bild", {"UN": "Anna"})
            self.assertNotIn("TICKER", stream.out)
            self.assertIn("\x1b[2;3H", stream.out)
            first = len(stream.out)
            self.assertEqual(await term.animate(term.read_key()), "x")
            self.assertGreater(stream.out[first:].count("\x1b[2;3H"), 3)
            await term.send("|CLneu")
            self.assertFalse(term._tickers)
        asyncio.run(run())

    def test_pipe_command_places_text_where_it_stands(self):
        async def run():
            stream = Stream()
            term = Terminal(stream)
            term.ansi = True
            await term.send("|CL|07Titel\nab |14|TK[12,20:Hallo |UN] x\n", {"UN": "Anna"})
            self.assertNotIn("|TK", stream.out)
            self.assertIn("Hallo Anna  ", stream.out)
            first = len(stream.out)
            await term.animate(term.read_key())
            self.assertIn("\x1b[2;4H", stream.out[first:])
            await term.send("|CLText\n" + esc("|TK[nein] {{TICKER 1,1,9,9,9,0:nein}}"))
            self.assertFalse(term._tickers)
            term.stop_tickers()
            await term.send("oben |TK[Lauf]\n")               # ohne Löschen: vom Cursor aus gezählt
            await term.send("Taste ")
            first = len(stream.out)
            await term.animate(term.read_key())
            self.assertIn("\x1b[1A\r\x1b[5C", stream.out[first:])
        asyncio.run(run())

    def test_full_width_lines_leave_no_blank_line(self):
        async def run():
            stream = Stream()
            term = Terminal(stream)
            term.ansi = True
            await term.send("|12" + "x" * 80 + "|07\n|12a|07" + " " * 78 + "b\nkurz\n")
            self.assertEqual(stream.out.count("\n"), 1)
            self.assertEqual(stream.out.count(" \r"), 2)
        asyncio.run(run())

    def test_tall_menu_picture_fits_the_screen(self):
        rows = ["|04+" + "-" * 78 + "+"] + ["|||"[0:1] + " " * 78 + "|" for _ in range(23)] + ["+" + "-" * 78 + "+|16|07"]
        art = "\n".join(rows) + "\n"
        fitted = fit_art(art, 24, keep=5)
        lines = fitted.split("\n")
        self.assertEqual(len(lines), 24)
        self.assertIn("+---", lines[0])
        self.assertIn("+---", lines[-1])
        self.assertTrue(lines[-1].startswith("\x1b[?7l"))
        self.assertEqual(fit_art(art, 40), art)

    def test_key_look(self):
        self.assertEqual(_key_mark({"key": "N"}), ("[N]", "[N]"))
        self.assertEqual(_key_mark({"key": "N", "look": "|08(|12%K|08)"}), ("|08(|12N|08)", "(N)"))

    def test_window_wraps(self):
        self.assertEqual(ticker.window("abc", 8, 2), "c   abc ")


if __name__ == "__main__":
    unittest.main()
