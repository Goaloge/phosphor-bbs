"""Oberste Ordner sortieren und mit Trennzeilen versehen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.telnet import TelnetStream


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
            self.assertEqual(data.hub_list("80:49/0", "FileFix")["items"], [{"tag": "NODELIST", "desc": "Nodelist"}])
            self.assertEqual(data.hub_list("80:49/0")["items"][0]["tag"], "RN_TALK")
            self.assertEqual(data.hub_list("2:240/8001", "FileFix")["items"], [])


if __name__ == "__main__":
    unittest.main()
