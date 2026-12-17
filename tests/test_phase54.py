"""Eingebautes Handbuch und Versionsnummer."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import __version__, auth, manual
from phosphor.config import Config
from phosphor.gui import GROUPS
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r"


class ManualTests(unittest.TestCase):
    def test_every_page_renders(self):
        ids = [p["id"] for p in manual.pages("de")]
        self.assertEqual(ids, [p["id"] for p in manual.pages("en")])      # beide Sprachen haben dieselben Seiten
        self.assertEqual(ids[-1], "CHANGELOG")
        for lang in manual.LANGS:
            for page_id in ids:
                self.assertIn("<h1>", manual.to_html(manual.page(page_id, lang)), (lang, page_id))

    def test_every_menu_command_is_described(self):
        from phosphor import session  # noqa: F401  (meldet alle Aktionen an)
        from phosphor.docs_commands import GROUPS as COMMANDS
        from phosphor.menus import ACTIONS
        described = [name for group in COMMANDS for name in group[2]]
        self.assertEqual(sorted(described), sorted(a for a in ACTIONS if a in described or not a.startswith("x_")))

    def test_reference_pages_are_complete(self):
        settings = manual.page("a2-einstellungen")
        for _title, fields in GROUPS:
            for field in fields:
                self.assertIn("(`%s`)" % field[0], settings)
        for word in ("help_manual", "toplists", "msg_quickscan"):
            self.assertIn(word, manual.page("a0-menue-referenz"))
        self.assertIn("## wiki", manual.page("a3-befehle"))

    def test_html_is_escaped_and_paths_are_refused(self):
        out = manual.to_html("# <b>x</b>\n`<script>`\n```\n<img>\n```")
        self.assertNotIn("<script>", out)
        self.assertNotIn("<img>", out)
        self.assertNotIn("<b>", out)
        with self.assertRaises(ValueError):
            manual.page("../../README")

    def test_search_callers_and_export(self):
        self.assertIn("94-alltag", [p["id"] for p in manual.search("Rundmail")])
        self.assertEqual(manual.search("   "), [])
        self.assertEqual([p["id"] for p in manual.pages("en", callers_only=True)], ["20-anrufer"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(manual.export(Path(d)), 2 * len(manual.pages()))
            self.assertTrue((Path(d) / "index.html").exists())

    def test_version_is_consistent(self):
        self.assertIn('version = "%s"' % __version__, (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        for lang in manual.LANGS:
            first = re.search(r"^## (\S+)", manual.page("CHANGELOG", lang), re.M).group(1)
            self.assertEqual(first, __version__)


class CallerHelpTests(unittest.IsolatedAsyncioTestCase):
    async def test_help_in_the_bbs(self):
        await self._help(10, [("1" + ENTER, "CONNECTING AND LOGGING IN")])

    async def test_sysop_picks_a_section_first(self):
        await self._help(255, [("1" + ENTER, "Overview and first steps"), ("1" + ENTER, "THE TERMS IN TWO MINUTES")])

    async def _help(self, level, steps):
        with tempfile.TemporaryDirectory() as d:
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False))
            server.db.create_user("alice", auth.hash_password("secret1"), level=level)
            await server.start()
            r, w = await asyncio.open_connection("127.0.0.1", server.port)
            c = Client(r, w)
            try:
                for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", "alice" + ENTER), ("Password", "secret1" + ENTER)):
                    await c.expect(wait)
                    c.send(key)
                for _ in range(6):
                    await asyncio.sleep(0.3)
                    c.send(" ")
                await c.expect("Main Menu")
                c.send("H")
                await c.expect("Chapter")
                for keys, wanted in steps:
                    c.send(keys)
                    await c.expect(wanted)
            finally:
                w.close()
                await asyncio.sleep(0.5)        # die Sitzung zu Ende kommen lassen
                await server.stop()
                server.db.close()                   # sonst sperrt Windows die Datei beim Aufräumen


if __name__ == "__main__":
    unittest.main()
