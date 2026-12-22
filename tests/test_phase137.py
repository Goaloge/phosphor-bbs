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

    async def test_simple_pages_get_the_head_art_with_ansi_only(self):
        a = await self.login("alice", "1")
        for key, title in (("w", "W H O ' S   O N L I N E"), ("l", "L A S T   C A L L E R S"), ("t", "H A L L   O F   F A M E")):
            a.send(key)
            await a.expect(title)                      # head_who / head_callers / head_toplists (Standard-Theme)
            a.send(" ")                                # Pause beenden
            await a.expect("Log off")                  # das Menü ist wieder da
        b = await self.login("sysop", "3")
        b.send("w")
        await b.expect("=== Who's online ===")        # ohne ANSI bleibt die Titelzeile
        b.send(" ")
        await b.expect("Main Menu")

    def test_every_head_used_in_the_code_exists_in_default_and_gehirn_generator(self):
        import re
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        used = set()
        for f in (root / "phosphor").glob("*.py"):
            used.update(re.findall(r's\.head\("(head_[a-z]+)"', f.read_text(encoding="utf-8")))
        import sys
        sys.path.insert(0, str(root / "tools"))
        import page_heads
        self.assertTrue(used)
        own = {"head_bbslist", "head_messages", "head_files"}      # kommen aus den Listen-Generatoren
        self.assertEqual(sorted(used - own - set(page_heads.PAGES)), [])
        self.assertEqual(sorted(used - own - set(page_heads.GEHIRN)), [])
        for name in used - own:
            for lang in ("de", "en"):
                self.assertTrue((root / "phosphor" / "themes" / "default" / "screens" / ("%s.%s.ans" % (name, lang))).exists(), name)

    async def test_mail_page_has_a_head_with_ansi(self):
        a = await self.login("alice", "1")
        a.send("e")
        await a.expect("P R I V A T E   M A I L")


if __name__ == "__main__":
    unittest.main()
