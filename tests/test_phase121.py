"""0.71.4: ESC führt in Untermenüs zurück."""
import asyncio
import unittest
from unittest import mock

from phosphor import menus

from test_phase5a import Base


class Term:
    width = columns = 80
    height = 25
    ansi = False

    def __init__(self, keys):
        self.keys = list(keys)

    async def send(self, *a):
        pass

    async def read_key(self):
        return self.keys.pop(0)


class Session:
    user, level, lang, menu_depth = None, 0, "de", 0

    def __init__(self, table, keys):
        self.term, self.visited = Term(keys), []
        self.theme = type("T", (), {"menus": lambda _: table, "screen": lambda *a: None})()

    def t(self, key, **kw):
        return key

    def ctx(self):
        return {}

    async def enforce_limits(self):
        pass

    async def say(self, *a, **kw):
        pass


class EscTests(unittest.TestCase):
    def test_esc_returns_to_the_previous_menu_but_not_out_of_the_first(self):
        table = {"main": {"title": "m", "items": [{"key": "N", "text": "n", "action": "goto:neu", "level": 0},
                                                  {"key": "Q", "text": "q", "action": "back", "level": 0}]},
                 "neu": {"title": "n", "items": [{"key": "X", "text": "x", "action": "goto:main", "level": 0}]}}
        s = Session(table, ["ESC", "N", "ESC", "ESC", "Q"])     # das erste ESC im Hauptmenü tut nichts
        async def nothing(*a, **kw):
            return 1
        with mock.patch.object(menus, "_draw", nothing), mock.patch.object(menus, "_paint", nothing), \
                mock.patch.object(menus, "_mouse", nothing), mock.patch.object(menus, "_art", lambda *a: None):
            asyncio.run(menus.run_menu(s, "main"))
        self.assertEqual(s.term.keys, [])
        self.assertEqual(s.menu_depth, 0)


if __name__ == "__main__":
    unittest.main()
