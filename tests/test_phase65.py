"""ANSI-Galerie."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from phosphor import ansiart, auth, backup, gallery
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client


class DoorScreenTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless((Path(__file__).resolve().parent.parent / "phosphor" / "themes" / "gehirn").is_dir(), "privates Theme fehlt")
    async def test_list_is_written_into_the_theme_picture(self):
        from types import SimpleNamespace
        from phosphor import doors
        from phosphor.theme import Theme
        sent = []

        async def send(text):
            sent.append(text)
        with tempfile.TemporaryDirectory() as d:
            term = SimpleNamespace(ansi=True, height=24, columns=80, send=send,
                                   goto=lambda x, y: "\x1b[%d;%dH" % (y, x))
            s = SimpleNamespace(term=term, lang="de", theme=Theme(Path(d), "gehirn"),
                                t=lambda key, **kw: "\n|07Door wählen: ")
            games = [{"key": "d", "name": "Darkness"}]
            self.assertTrue(await doors._door_screen(s, games))
            self.assertIn("\x1b[5;4H|12[D] |07Darkness", sent[0])
            self.assertFalse(await doors._door_screen(s, games * 11))
            s.theme = Theme(Path(d), "default")
            self.assertFalse(await doors._door_screen(s, games))


class GalleryTests(unittest.IsolatedAsyncioTestCase):
    def test_sauce_and_listing(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "a.ans").write_bytes(ansiart.to_ans([{"c": "Hallo", "f": "ccccc", "b": "00000"}], 40, title="Mein Bild"))
            (folder / "b.asc").write_bytes(b"nur Text\r\n")
            (folder / "c.txt").write_bytes(b"nicht dabei")
            found = gallery.pictures(folder)
            self.assertEqual([p["title"] for p in found], ["Mein Bild", "b"])
            self.assertEqual(found[0]["width"], 40)
            self.assertIn("Hallo", gallery.lines(found[0]["path"].read_bytes(), 40)[0])
        self.assertEqual(gallery.pictures(Path(d) / "weg"), [])
        self.assertEqual(gallery.sauce(b"kurz"), {})

    async def test_view_in_session_and_backup(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "gallery").mkdir()
            (Path(d) / "gallery" / "x.asc").write_bytes(b"KUNSTWERK\r\n")
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False))
            await server.start()
            try:
                server.db.create_user("alice", auth.hash_password("secret123"))
                c = Client(*await asyncio.open_connection("127.0.0.1", server.port))
                await c.expect("Language"); c.send("E")
                await c.expect("Choose"); c.send("3")
                await c.expect("Handle"); c.send("alice\r\0")
                await c.expect("assword"); c.send("secret123\r\0")
                await c.expect("press any key"); c.send(" ")
                await c.expect("Main Menu"); c.send("A")
                await c.expect("Number to view"); c.send("1\r\0")
                await c.expect("KUNSTWERK")
                await c.expect("press any key"); c.send(" ")
                await c.expect("Number to view"); c.send("\r\0")
                await c.expect("Main Menu")
                c.w.close()
                await asyncio.sleep(0.5)
                packed = backup.create_backup(Path(d), server.db)
            finally:
                await server.stop()
                server.db.close()
            (Path(d) / "gallery" / "x.asc").unlink()
            backup.restore_backup(packed, Path(d))
            self.assertTrue((Path(d) / "gallery" / "x.asc").is_file())


if __name__ == "__main__":
    unittest.main()
