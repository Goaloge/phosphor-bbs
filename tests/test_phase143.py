"""Oberste Ordner sortieren und mit Trennzeilen versehen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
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


if __name__ == "__main__":
    unittest.main()
