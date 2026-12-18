"""Nachrichtenbereiche (0.56.0): Zitat in Antworten wie bei E-Mail, Betreff-Liste mit Lightbar beim Öffnen eines Bretts."""
import asyncio_quiet  # noqa: F401
import asyncio
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import messages
from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client

ESC = "\x1b"


class FakeSession:
    def t(self, key, **kw):
        return "{name} schrieb am {date}:".format(**kw) if key == "msg.quote.attr" else key


class QuoteTests(unittest.TestCase):
    def test_signature_tearline_origin_and_tagline_are_not_quoted(self):
        body = "Hallo Welt\n\nzweiter Absatz\n\n-- \nMein Name\n\n... Ein Spruch\n--- Phosphor\n * Origin: Irgendwo (2:240/1)\nSEEN-BY: 1/2"
        self.assertEqual(messages.quotable(body), "Hallo Welt\n\nzweiter Absatz")
        self.assertEqual(messages.quotable("Text\n\n... Nur der Spruch"), "Text")
        self.assertEqual(messages.quotable("... Ein Satz, der so anfängt"), "... Ein Satz, der so anfängt")      # der einzige Text bleibt

    def test_block_has_attribution_quote_and_a_blank_line_to_write_on(self):
        msg = {"body": "erste Zeile\nzweite Zeile\n\n-- \nSig", "from_handle": "Bob", "created": 0}
        block = messages.quote_block(FakeSession(), msg, 40)
        self.assertTrue(re.match(r"^Bob schrieb am 19\d\d-\d\d-\d\d \d\d:\d\d:$", block[0]), block[0])
        self.assertEqual(block[1:], ["> erste Zeile", "> zweite Zeile", ""])

    def test_long_lines_are_wrapped_and_the_quote_is_capped(self):
        msg = {"body": "wort " * 30, "from_handle": "Bob", "created": 0}
        self.assertTrue(all(len(x) <= 30 for x in messages.quote_block(FakeSession(), msg, 30)[1:]))
        many = {"body": "\n".join("Zeile %d" % i for i in range(200)), "from_handle": "Bob", "created": 0}
        self.assertEqual(len(messages.quote_block(FakeSession(), many, 76)), 1 + messages.QUOTE_MAX + 1)

    def test_nothing_to_quote_gives_no_block(self):
        self.assertEqual(messages.quote_block(FakeSession(), {"body": "-- \nnur Signatur", "from_handle": "x", "created": 0}), [])


class ListFirstTests(Base):
    async def login(self, mode=""):
        self.db.update_user(self.alice, menu_mode=mode)
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for expect, answer in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER), ("press any key", " ")):
            await c.expect(expect)
            c.send(answer)
        await c.expect("Main Menu")
        return c

    def board(self):
        self.db.conn.execute("UPDATE msg_areas SET read_level=255")        # nur das eigene Brett ist für alice sichtbar
        area = self.db.create_area("lst", "Liste")
        for i, subj in enumerate(("Erste Frage", "Zweite Frage", "Dritte Frage")):
            self.db.post_message(area, self.sysop, subj, "Text %d" % i)
        return area

    async def test_a_board_opens_with_the_subject_list_and_q_goes_back_from_a_message_to_the_list(self):
        self.board()
        c = await self.login("")
        c.send("M")
        await raw_until(c, "Messages")
        c.send("A")
        await raw_until(c, "Liste")
        c.send(ENTER)                                      # das Brett
        shown = await raw_until(c, "Zweite Frage")         # Betreffzeilen statt gleich die erste Nachricht
        self.assertIn("Erste Frage", shown)
        self.assertNotIn("Text 0", shown)
        c.send(ENTER)                                      # die erste markierte Zeile öffnen
        await raw_until(c, "Text 0")
        c.send("q")                                        # Q im Lesen: zurück in die Liste
        await raw_until(c, "Dritte Frage")
        c.send("q")                                        # Q in der Liste: zurück zu den Brettern
        await raw_until(c, "Liste")

    async def test_without_lightbar_the_board_reads_directly(self):
        self.board()
        c = await self.login("hotkeys")
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Liste")
        c.send("1" + ENTER)
        await c.expect("Erste Frage")                      # Kopf der Nachricht, nicht die Liste
        await c.expect("[R]eply")


if __name__ == "__main__":
    unittest.main()
