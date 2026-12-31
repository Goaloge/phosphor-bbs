"""Phase 165: eine Zeile [ANSI] setzt ein Bild in die Nachricht."""
import asyncio_quiet  # noqa: F401
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import msgansi, msgart
import test_phase2
from test_phase2 import ENTER


class ConvertTests(unittest.TestCase):
    def test_picture_becomes_safe_narrow_ansi(self):
        art = msgart.to_ansi("\n\x1b[1;31mHallo\x1b[0m\n|14" + "#" * 80 + "\n\n")
        lines = art.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertTrue(msgansi.is_art(art))
        self.assertNotIn("\x07", art)
        self.assertEqual(msgansi.plain(art).split("\n"), ["Hallo", "#" * 79])

    def test_mark_is_replaced_once(self):
        self.assertTrue(msgart.wanted("a\n [ansi] \nb"))
        self.assertFalse(msgart.wanted("see [ANSI] art"))
        self.assertEqual(msgart.insert("a\n[ANSI]\nb\n[ANSI]", "X"), "a\nX\nb")
        self.assertEqual(msgart.insert("[ANSI]", ""), "")


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_pick_preview_and_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "gallery").mkdir()
            (Path(tmp) / "gallery" / "bild.ans").write_bytes(b"\x1b[1;32mGRUEN\x1b[0m\r\n")
            s = mock.MagicMock()
            s.server.base_dir, s.theme.dirs, s.term.height, s.term.ansi, s.term.width = tmp, [], 25, True, 80
            s.say, s.term.send, s.term.read_key = mock.AsyncMock(), mock.AsyncMock(), mock.AsyncMock(return_value="")
            s.t = lambda key, **kw: key
            s.prompt, s.confirm = mock.AsyncMock(return_value="1"), mock.AsyncMock(return_value=True)
            with mock.patch.object(msgart.listview, "enabled", return_value=False):
                body = await msgart.apply(s, "Oben\n[ANSI]\nUnten", True)
            self.assertEqual(msgansi.plain(body).split("\n"), ["Oben", "GRUEN", "Unten"])
            s.say.assert_any_await("msg.art.netnote")


class SessionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_phase2.Phase2Tests.asyncSetUp
    asyncTearDown = test_phase2.Phase2Tests.asyncTearDown
    login = test_phase2.Phase2Tests.login
    to_main = test_phase2.Phase2Tests.to_main

    async def test_sysop_posts_a_picture(self):
        gallery = Path(self.server.base_dir) / "gallery"
        gallery.mkdir(exist_ok=True)
        for old in gallery.glob("*.ans"):
            old.unlink()
        (gallery / "000.ans").write_bytes(b"\x1b[1;32mGRUENES BILD\x1b[0m\r\n")
        self.db.update_user(self.db.get_user_by_handle("alice")["id"], level=255)
        ansi = mock.patch.object(msgart, "allowed", lambda s: s.user["level"] >= 200)    # die Testsitzung läuft ohne ANSI
        ansi.start()
        self.addCleanup(ansi.stop)
        c = await self.login("alice")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("Write the first message?")
        c.send("y")
        await c.expect("picture there")
        await c.expect("Subject: ")
        c.send("Bild" + ENTER)
        await c.expect("01> ")
        c.send("[ANSI]" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Choose ANSI picture")
        c.send("1" + ENTER)
        await c.expect("GRUENES BILD")
        await c.expect("Insert this picture?")
        c.send("y")
        await c.expect("Save the message like this?")
        c.send("y")
        await c.expect("Message saved")
        body = self.db.conn.execute("SELECT body FROM messages ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("\x1b[", body)
        self.assertEqual(msgansi.plain(body).split("\n")[0], "GRUENES BILD")


if __name__ == "__main__":
    unittest.main()
