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


if __name__ == "__main__":
    unittest.main()
