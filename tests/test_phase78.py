"""Lightbar in Auswahlzeilen und im Door-Menü."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import choice


def session(keys, ansi=True, height=24):
    sent, queue = [], list(keys)

    async def send(text, ctx=None):
        sent.append(text)

    async def read_key():
        return queue.pop(0)
    term = SimpleNamespace(ansi=ansi, width=80, height=height, send=send, read_key=read_key)
    return SimpleNamespace(term=term, user={"menu_mode": ""}, ctx=lambda: {}), sent


BAR = "|08[Enter] weiter  [P] zurück  [Q] Ende|11 > "


class ChoiceTests(unittest.IsolatedAsyncioTestCase):
    def test_options(self):
        found = choice.options(BAR)
        self.assertEqual([o.key for o in found], ["ENTER", "P", "Q"])
        self.assertEqual(BAR[found[2].start:found[2].end], "[Q] Ende")
        self.assertIn("|17|15[P] zurück|16|08", choice.highlight(BAR, found[1]))
        self.assertEqual([o.key for o in choice.options("[|15L|11] Anmelden   [|15Q|11] Ende > ")], ["L", "Q"])

    async def test_keys_stay_and_arrows_move(self):
        s, _ = session(["ENTER"])
        self.assertEqual(await choice.ask(s, BAR), "ENTER")            # wie bisher
        s, sent = session(["RIGHT", "ENTER"])
        self.assertEqual(await choice.ask(s, BAR), "P")
        self.assertIn("|17|15[P]", sent[-1])
        s, _ = session(["p"])
        self.assertEqual(await choice.ask(s, BAR), "p")
        s, _ = session(["UP"])
        self.assertEqual(await choice.ask(s, BAR), "UP")               # oben/unten bleibt dem Aufrufer
        s, _ = session(["DOWN", "DOWN", "ENTER"])
        self.assertEqual(await choice.ask(s, "[A] eins\n[B] zwei\n[C] drei\n> ", default="A", vertical=True), "C")
        s, _ = session(["ENTER"])
        self.assertEqual(await choice.ask(s, "[D]Laden [A]Queue (andere Taste = zurück) > "), "ENTER")

    async def test_without_ansi_plain(self):
        s, sent = session(["RIGHT"], ansi=False)
        self.assertEqual(await choice.ask(s, BAR), "RIGHT")
        self.assertEqual(sent, [BAR])


class DoorArtTests(unittest.IsolatedAsyncioTestCase):
    """Auf einem Fenster mit 24 Zeilen schob ein Zeilenumbruch in der letzten Zeile das ganze Bild hoch; die Einträge
    wurden danach an falschen Stellen neu gezeichnet (doppelte Zeilen, zwei Balken)."""

    def fake(self, art_lines, height=24):
        sent = []

        async def send(text, ctx=None):
            sent.append(text)
        art = "\n".join("x" * 10 for _ in range(art_lines)) + "\n"
        term = SimpleNamespace(ansi=True, width=80, columns=80, height=height, send=send,
                               goto=lambda x, y: "\x1b[%d;%dH" % (y, x))
        s = SimpleNamespace(term=term, user={"menu_mode": ""}, lang="de", ctx=lambda: {},
                            theme=SimpleNamespace(screen=lambda *a: art), t=lambda k, **kw: "\n|07Door wählen: ")
        return s, sent

    async def test_prompt_stays_in_the_last_row_without_newline(self):
        from phosphor import doors
        s, sent = self.fake(22)
        games = [{"key": "A", "name": "Alpha"}, {"key": "B", "name": "Beta"}]
        self.assertTrue(await doors._door_screen(s, games, 0))
        text = sent[0]
        self.assertTrue(text.endswith("\x1b[24;1H\x1b[K|07Door wählen: "), repr(text[-60:]))
        self.assertNotIn("Door wählen: \n", text)
        self.assertEqual(doors._art_prompt(s)[1], "\x1b[24;14H")      # Schreibmarke hinter der Eingabezeile

    async def test_art_without_a_free_row_falls_back_to_the_list(self):
        from phosphor import doors
        s, _ = self.fake(24)
        self.assertFalse(await doors._door_screen(s, [{"key": "A", "name": "Alpha"}], 0))


if __name__ == "__main__":
    unittest.main()
