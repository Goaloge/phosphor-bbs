"""BBS-Liste mit ANSI: Lightbar im Rahmen mit Kopfbild des Themes und Karte je Eintrag (bearbeitbare Bilder)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import unittest

from test_phase5a import Base
from test_phosphor import Client
from test_phase5a import ENTER


class BbsListArtTests(Base):
    async def login(self, handle, term):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send(term)
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.db.add_bbs("Retro Castle", "castle.example.org", 2323, "Hugo", "Mystic", "Eine Burg", self.alice, "ok")
        self.db.add_bbs("Neon Harbor", "harbor.example.org", 23, "Ina", "Phosphor", "Hafen", self.alice, "ok")

    async def test_framed_list_and_detail_card(self):
        a = await self.login("alice", "1")
        a.send("b")
        await a.expect("B B S   L I S T")             # Kopfbild head_bbslist.en.ans
        await a.expect("2 entries")
        await a.expect("Neon Harbor")
        await a.expect("Enter = details")
        a.send(ENTER)                                  # erster Eintrag (alphabetisch)
        await a.expect("B B S   E N T R Y")            # Karte bbs_detail.en.ans
        await a.expect("harbor.example.org")
        await a.expect("Phosphor")
        a.send(" ")
        a.send("q")
        await a.expect("Main Menu")

    async def test_plain_terminal_keeps_the_classic_list(self):
        a = await self.login("alice", "3")
        a.send("b")
        await a.expect("=== BBS list ===")
        await a.expect("Retro Castle")
        a.send("1" + ENTER)
        await a.expect("Address:")
        a.send(" ")
        a.send("q" + ENTER)
        await a.expect("Main Menu")

    async def test_search_narrows_the_list(self):
        a = await self.login("alice", "1")
        a.send("b")
        await a.expect("2 entries")
        a.send("s")
        await a.expect("Search for:")
        a.send("castle" + ENTER)
        await a.expect("1 entries")
        await a.expect(", search: ")


if __name__ == "__main__":
    unittest.main()
