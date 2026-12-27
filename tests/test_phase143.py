"""Oberste Ordner sortieren und mit Trennzeilen versehen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor import listview, pluginpkg
from phosphor.pluginapi import Call
from types import SimpleNamespace
from phosphor.telnet import TelnetStream
from test_phase5a import Base, ENTER
from test_phosphor import Client
from test_phase5a import Base, ENTER
from test_phosphor import Client


class FolderOrderTests(unittest.TestCase):
    def test_order_and_headings_of_top_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "data").mkdir()
            db = Database(Path(tmp) / "data" / "bbs.db")
            win, dos, fido = (db.create_folder("f", None, n) for n in ("Windows", "MS-Dos", "FidoNet"))
            sub = db.create_folder("f", win, "Unter")
            db.conn.commit()
            Data(Path(tmp)).arrange("f", [], [{"heading": "Netze"}, {"folder": fido}, {"heading": "Systeme"}, {"folder": dos}, {"folder": win}])
            tops = [f["name"] for f in db.list_folders("f") if f["parent_id"] is None]
            self.assertEqual(tops, ["FidoNet", "MS-Dos", "Windows"])
            heads = db.folder_headings("f")
            self.assertEqual((heads[fido], heads[dos], heads[win], heads[sub]), ("Netze", "Systeme", "Systeme", ""))
            with self.assertRaises(ValueError):
                Data(Path(tmp)).arrange("f", [], [{"folder": sub}])
            db.close()


class DosCharsetTests(unittest.TestCase):
    def test_arrows_and_quotes_are_not_question_marks(self):
        stream = TelnetStream(None, None, telnet=False)
        stream.charset = "cp437"
        data = stream.encode("↑↓ wählen · Bild↑↓ „so“ … ─")
        self.assertEqual(data.decode("cp437"), '^v wählen · Bild^v "so" ... ─')


class HubListTests(unittest.TestCase):
    def test_list_of_the_hub_per_network_and_robot(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "config").mkdir()
            net = base / "data" / "ftn" / "nets" / "retro"
            net.mkdir(parents=True)
            link = lambda a: {"name": "Hub", "address": a, "host": "x"}
            (base / "config" / "ftn.json").write_text(json.dumps({"enabled": True, "address": "2:240/1", "links": [link("2:240/8001")],
                "networks": [{"name": "retro", "address": "80:49/1", "links": [link("80:49/0")]}]}))
            (net / "auto_areas.json").write_text(json.dumps({"desc": {"f": {"NODELIST": "Nodelist"}, "m": {"RN_TALK": "Talk"}}}))
            data = Data(base)
            self.assertEqual(data.hub_list("80:49/0", "FileFix")["items"], [{"tag": "NODELIST", "desc": "Nodelist", "state": ""}])
            self.assertEqual(data.hub_list("80:49/0")["items"][0]["tag"], "RN_TALK")
            self.assertEqual(data.hub_list("2:240/8001", "FileFix")["items"], [])

    def test_hub_list_marks_ordered_and_set_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "config").mkdir()
            net = base / "data" / "ftn"
            net.mkdir(parents=True)
            (base / "config" / "ftn.json").write_text(json.dumps({"enabled": True, "address": "2:240/1",
                "links": [{"name": "Hub", "address": "2:240/8001", "host": "x"}]}))
            (net / "auto_areas.json").write_text(json.dumps({"areas": {"A": "a"}, "files": {"F": "f"},
                "desc": {"m": {"A": "1", "B": "2", "C": "3"}, "f": {"F": "1", "G": "2"}}}))
            db = Database(base / "data" / "bbs.db")
            uid = db.create_user("Sysop", "geheim123") if hasattr(db, "create_user") else 1
            db.add_netmail_out(uid, "AreaFix", "2:240/8001", "x", "+A\n+B\n+C")
            db.add_netmail_out(uid, "AreaFix", "2:240/8001", "x", "-C")
            db.add_netmail_out(uid, "FileFix", "2:240/8001", "x", "+G")
            db.conn.commit()
            db.close()
            state = lambda robot: {i["tag"]: i["state"] for i in Data(base).hub_list("2:240/8001", robot)["items"]}
            self.assertEqual(state("AreaFix"), {"A": "done", "B": "ordered", "C": ""})
            self.assertEqual(state("FileFix"), {"F": "done", "G": "ordered"})


class GalleryBarTests(Base):
    async def test_gallery_with_lightbar(self):
        folder = Path(self.server.base_dir) / "gallery"
        folder.mkdir(exist_ok=True)
        (folder / "a.asc").write_bytes(b"ERSTES-BILD\r\n")
        (folder / "b.asc").write_bytes(b"ZWEITES-BILD\r\n")
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for prompt, answer in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER)):
            await c.expect(prompt)
            c.send(answer)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("A")
        await c.expect("Enter shows the picture")
        c.send("\x1b[B" + ENTER)
        await c.expect("ZWEITES-BILD")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Enter shows the picture")
        c.send("Q")
        await c.expect("Main Menu")


class PeekTests(unittest.TestCase):
    def test_next_entry_shows_partly_when_there_is_room(self):
        lines = lambda i: ["x"] * (9 if i == 0 else 12)
        win = listview.fit(2, 0, 20, lines)
        self.assertEqual(win, [(0, 9)])
        self.assertEqual(listview.peek(2, win, 20, lines), [(1, 11)])
        self.assertEqual(listview.peek(2, win, 10, lines), [])
        self.assertEqual(listview.peek(1, win, 20, lines), [])


class PluginScreenTests(unittest.IsolatedAsyncioTestCase):
    async def test_theme_copy_of_a_plugin_picture_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "plugins" / "demo"
            (folder / "screens").mkdir(parents=True)
            (folder / "plugin.json").write_text(json.dumps({"name": "demo", "api": 1}))
            (folder / "screens" / "head.ans").write_bytes(b"ORIGINAL")
            self.assertEqual(pluginpkg.screens(Path(tmp))["demo-head.ans"], folder / "screens" / "head.ans")
            sent, edited = [], {}

            async def send(text, ctx=None):
                sent.append(text)

            theme = SimpleNamespace(screen=lambda name, lang, width=80: edited.get(name), fallback=lambda lang: "en")
            session = SimpleNamespace(theme=theme, lang="de", term=SimpleNamespace(send=send, columns=80, width=80, ansi=True),
                                      ctx=lambda: {})
            call = Call(session, SimpleNamespace(name="demo", path=folder))
            self.assertTrue(await call.screen("head"))
            edited["demo-head"] = "GEAENDERT"
            self.assertTrue(await call.screen("head"))
            self.assertIn("ORIGINAL", sent[0])
            self.assertIn("GEAENDERT", sent[1])


if __name__ == "__main__":
    unittest.main()
