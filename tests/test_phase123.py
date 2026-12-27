"""0.73.0: Homepage des Web-Zugangs."""
import asyncio
import base64
import tempfile
import unittest
from pathlib import Path

from phosphor import homepage
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.web import HTTPError, WebServer


class HomepageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.cfg = Config()
        self.cfg.save(self.base / "config" / "bbs.json")
        (self.base / "data").mkdir(exist_ok=True)
        self.db = Database(self.base / "data" / "bbs.db")
        self.data = Data(self.base)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def get(self, path):
        web = WebServer(type("B", (), {"config": self.cfg, "db": self.db, "base_dir": self.base})())
        status, ctype, body, _ = asyncio.run(web._route("GET", path, {}, b"", "127.0.0.1"))
        return ctype, body.decode("utf-8", "replace")

    def test_off_by_default_then_on(self):
        self.assertIn("term.js", self.get("/")[1])
        with self.assertRaises(HTTPError):
            self.get("/home.css")
        self.data.write("homepage_save", {"settings": {"enabled": True, "title": "<b>Box</b>", "news": "Hallo"}})
        page = self.get("/")[1]
        self.assertIn("&lt;b&gt;Box&lt;/b&gt;", page)
        self.assertNotIn("<b>Box</b>", page)
        self.assertNotIn(" style=", page)               # die Richtlinie der Seite erlaubt kein CSS in der Seite
        self.assertIn("<svg", page)
        self.assertIn("term.js", self.get("/terminal")[1])
        self.assertIn(":root{", self.get("/home.css")[1])

    def test_terminal_inside_the_page_only_on_request(self):
        from phosphor import web
        self.assertNotIn("<iframe", homepage.render(self.base, Config(), self.db, dict(homepage.settings(self.base))))
        conf = dict(homepage.settings(self.base), embed_terminal=True)
        page = homepage.render(self.base, Config(), self.db, conf)
        self.assertIn('target="bbsterm"', page)
        self.assertIn('<iframe class="term" name="bbsterm"', page)
        self.assertEqual(page.split('<div class="frame">', 1)[1].count("<svg"), 2)     # Kopf und Sockel des Themes
        self.assertNotIn("src=", page.split("<iframe", 1)[1].split(">", 1)[0])      # verbindet erst beim Klick
        self.assertIn("frame-ancestors 'self'", web.EMBEDDABLE["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", web.SECURITY["Content-Security-Policy"])

    def test_private_areas_stay_private(self):
        uid = self.db.conn.execute("INSERT INTO users (handle,pw_hash,level,created) VALUES ('a','x',10,0)").lastrowid
        for tag, level, name in (("open", 0, "frei.zip"), ("closed", 50, "geheim.zip")):
            area = self.db.create_file_area(tag, tag, read_level=level)
            self.db.add_file(area, name, "", 10, name, uid)
        self.data.write("homepage_save", {"settings": {"enabled": True}})
        page = self.get("/")[1]
        self.assertIn("frei.zip", page)
        self.assertNotIn("geheim.zip", page)

    def test_look_is_written_into_the_instance_and_checked(self):
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nxx").decode()
        self.data.write("homepage_look", {"design": "mein", "colors": {"accent": "#ff0000", "bg": "url(x)"}, "logo": png, "logo_type": "png"})
        look = homepage.look(self.base, "mein")
        self.assertEqual(look["colors"]["accent"], "#ff0000")
        self.assertEqual(look["colors"]["bg"], homepage.COLORS["bg"])
        self.assertEqual(look["logo"].name, "logo.png")
        self.data.write("homepage_look", {"design": "mein", "colors": dict(homepage.COLORS), "css": ""})
        self.assertFalse((self.base / "themes" / "mein" / "web" / "web.json").exists())
        with self.assertRaises(ValueError):
            self.data.write("homepage_look", {"design": "mein", "logo": base64.b64encode(b"<svg>").decode(), "logo_type": "png"})
        with self.assertRaises(ValueError):
            self.data.write("homepage_look", {"design": "../x"})


if __name__ == "__main__":
    unittest.main()
