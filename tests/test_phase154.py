"""ANSI-Bilder in Netznachrichten: Import behält die Folgen, die Anzeige rechnet sie zum Bild, Altnachrichten werden repariert."""
import asyncio
import unittest

from phosphor import files, ftn, messages, msgansi

# Zwei Zeilen Schriftzug, wie Mystic sie verschickt: jeder Umbruch wird mit „Cursor hoch“ zurückgenommen.
ART = "\x1b[0m\x1b[1;1HAAAA\n\x1b[A\x1b[4CBBBB\x1b[B\x1b[8D\x1b[1;30mchfbbs.net\n... Tagline |07 bleibt\n * Origin: x (64:500/1)"


class ImportTests(unittest.TestCase):
    def test_keeps_only_safe_sequences(self):
        m = ftn.Msg.__new__(ftn.Msg)
        m.msgid = m.reply = m.area = m.origin_addr = ""
        m.path, m.vias, m.seenby = [], [], []
        ftn._parse_text(m, b"\x01CHRS: CP437 2\rAREA:ANSI\r\x1b[1;31mrot\x1b]0;boese\x07\x1b[2J\x00\x1b[6n\r")
        self.assertEqual(m.body, ["\x1b[1;31mrot]0;boese\x1b[2J[6n"])


class RenderTests(unittest.TestCase):
    def test_picture(self):
        text = msgansi.plain(ART).split("\n")
        self.assertEqual(text[0], "AAAABBBB")
        self.assertEqual(text[1].strip(), "chfbbs.net")
        self.assertIn("|07 bleibt", text[2])
        rows = msgansi.render(ART)
        self.assertIn("|08", rows[1])
        self.assertIn("|PI07", rows[2])
        self.assertNotIn("\x1b", "".join(rows))

    def test_damaged_old_message(self):
        lost = ART.replace("\x1b", "") + "\n" + "[A[2Cx\n[B[3Dy"
        self.assertTrue(msgansi.is_art(lost))
        self.assertEqual(msgansi.plain(lost).split("\n")[0], "AAAABBBB")

    def test_normal_text_untouched(self):
        for body in ("[ANSI] Hallo [B]ob, siehe [1] und [DOVE-net]", "eins [2m lang\nzwei"):
            self.assertFalse(msgansi.is_art(body))
            self.assertEqual(msgansi.plain(body), body)
        self.assertEqual(messages.quotable("Hallo\n--- x"), "Hallo")


class ShowTests(unittest.TestCase):
    def show(self, ansi):
        out = []

        class Term:
            width, height = 80, 25

            async def send(self, text, ctx=None):
                out.append(text)

        class Session:
            term = Term()

        Session.term.ansi = ansi
        asyncio.run(messages._body(Session(), ART, 20))
        return "".join(out)

    def test_with_and_without_ansi(self):
        self.assertIn("chfbbs.net", self.show(True))
        self.assertIn("|08", self.show(True))
        self.assertIn("AAAABBBB", self.show(False))
        self.assertNotIn("|08", self.show(False))

    def test_colour_after_more_prompt(self):
        out = []

        class Term:
            width, height, ansi = 80, 25, True

            async def send(self, text, ctx=None):
                out.append(text)

            async def read_key(self):
                return " "

        class Session:
            term = Term()

            async def say(self, key, nl=True):
                out.append("|08-- weiter --")

        asyncio.run(messages._paged(Session(), ["eins", "zwei", "drei"], 2))
        self.assertIn("|07drei\n", out)

class RuleTests(unittest.TestCase):
    def line(self, text, width=80):
        out = []

        class Term:
            async def send(self, value, ctx=None):
                out.append(value)

        class Session:
            term = Term()

            def t(self, key):
                return text

        Session.term.width = width
        asyncio.run(messages._cmd_rule(Session()))
        return "".join(out)

    def test_rule(self):
        self.assertEqual(self.line("|04" + "-" * 79 + "|07", 40), "|04" + "-" * 39 + "|07\n")
        self.assertEqual(self.line("|12==="), "|12===|07\n")
        self.assertEqual(self.line(" "), "")

class FilePagerTests(unittest.TestCase):
    def test_prompt_is_removed(self):
        out = []

        class Term:
            ansi = True

            async def send(self, value, ctx=None):
                out.append(value)

            async def read_key(self):
                return " "

        class Session:
            term = Term()

            async def say(self, key, nl=True):
                out.append("WEITER")

        asyncio.run(files._paged_lines(Session(), ["a", "b", "c"], 2))
        self.assertEqual(out, ["a\n", "b\n", "WEITER", "|07\r\x1b[K", "c\n"])


if __name__ == "__main__":
    unittest.main()
