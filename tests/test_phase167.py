"""Werbetext mit ANSI-Bild."""
import base64
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import advert
from phosphor.config import Config
from phosphor.db import Database


class PictureTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        db = Database(self.base / "bbs.db")
        db.create_user("Sysop", "geheim123", level=255)
        for tag in ("ads", "pics"):
            db.create_area(tag, tag, "")
        cfg = Config(bbs_name="Testbox", sysop_name="Sysop", ad_days=7, ad_boards=["ads"], ad_art_boards=["pics"],
                     ad_art="advert.ans", ad_text="Komm zu {bbs}!")
        self.server = type("S", (), {"config": cfg, "db": db, "base_dir": self.base, "audit": lambda _s, t: None})()

    def body(self, tag):
        db = self.server.db
        return db.conn.execute("SELECT body FROM messages WHERE area_id=? ORDER BY id DESC",
                               (db.area_by_tag(tag)["id"],)).fetchone()[0]

    def test_picture_only_in_picture_boards(self):
        self.assertEqual(advert.post(self.server), "advert: posted in 2 boards")
        self.assertEqual(self.body("ads"), "Komm zu Testbox!")
        pictured = self.body("pics")
        self.assertIn("\x1b[", pictured)
        self.assertIn("Testbox", pictured)
        self.assertNotIn("{bbs}", pictured)
        self.assertTrue(pictured.endswith("Komm zu Testbox!"))

    def test_mark_sets_the_place(self):
        self.server.config.ad_text = "oben\n[ANSI]\nunten"
        advert.post(self.server)
        self.assertEqual(self.body("ads"), "oben\n\nunten")
        self.assertTrue(self.body("pics").startswith("oben\n\x1b["))
        self.assertTrue(self.body("pics").endswith("\nunten"))

    def test_own_picture_and_no_paths(self):
        (self.base / "gallery").mkdir()
        (self.base / "gallery" / "werbung.ans").write_bytes(b"\x1b[1;35mHALLO\x1b[0m\r\n")
        self.assertEqual(advert.pictures(self.base), ["werbung.ans", "advert.ans"])
        self.server.config.ad_art = "../gallery/werbung.ans"                 # zählt nur der Dateiname
        advert.post(self.server)
        self.assertIn("HALLO", self.body("pics"))
        self.server.config.ad_art = "fehlt.ans"
        advert.post(self.server)
        self.assertEqual(self.body("pics"), "Komm zu Testbox!")

    def test_upload_into_the_gallery(self):
        from phosphor.gui_admin import Data
        data = Data(self.base)
        pic = base64.b64encode(b"\x1b[35mNEU").decode()
        self.assertEqual(data.gallery_upload("../Mein Bild.ans", pic)["name"], "Mein_Bild.ans")
        self.assertTrue(data.gallery_upload("Mein Bild.ans", pic)["exists"])
        self.assertTrue(data.gallery_upload("Mein Bild.ans", pic, True)["ok"])
        with self.assertRaises(ValueError):
            data.gallery_upload("x.ans", "")


if __name__ == "__main__":
    unittest.main()
