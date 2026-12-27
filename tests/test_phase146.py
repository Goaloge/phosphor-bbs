"""0.100.0: Werbetext in Bretter verteilen."""
import tempfile
import unittest
from pathlib import Path

from phosphor import advert
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui import validate_config


class AdvertTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        (base / "data").mkdir()
        db = Database(base / "data" / "bbs.db")
        self.addCleanup(db.close)
        db.create_user("Sysop", "x", level=255)
        db.create_area("ads", "Werbung", "")
        self.area = db.area_by_tag("ads")["id"]
        cfg = Config(bbs_name="Testbox", sysop_name="Sysop", ad_days=7, ad_boards=["ads", "gibtsnicht"],
                     ad_text="Komm zu {bbs}!\nGruss, {sysop}")
        self.log = []
        self.server = type("S", (), {"config": cfg, "db": db, "base_dir": base, "audit": lambda _s, t: self.log.append(t)})()

    def messages(self):
        return self.server.db.conn.execute("SELECT subject, body FROM messages WHERE area_id=?", (self.area,)).fetchall()

    def test_posts_once_per_interval(self):
        self.assertEqual(advert.tick(self.server, 1000000), "advert: posted in 1 boards")
        self.assertIsNone(advert.tick(self.server, 1000000 + 6 * 86400))
        self.assertIsNotNone(advert.tick(self.server, 1000000 + 7 * 86400))
        self.assertEqual([tuple(r) for r in self.messages()], [("Testbox", "Komm zu Testbox!\nGruss, Sysop")] * 2)

    def test_text_setting_keeps_line_breaks(self):
        cfg = validate_config({"ad_text": "eins\r\nzwei\n\n"}, Config())
        self.assertEqual(cfg.ad_text, "eins\nzwei")

    def test_off_or_empty_posts_nothing(self):
        for change in ({"ad_days": 0}, {"ad_text": "  "}, {"ad_boards": []}):
            saved = {k: getattr(self.server.config, k) for k in change}
            self.server.config.__dict__.update(change)
            self.assertIsNone(advert.tick(self.server, 1000000), change)
            self.server.config.__dict__.update(saved)
        self.assertEqual(self.messages(), [])


if __name__ == "__main__":
    unittest.main()
