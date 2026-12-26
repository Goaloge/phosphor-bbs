"""Neue Dateien melden: Abstand, Bretter, Sichtbarkeit und Netzversand."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from test_phase5a import Base
from phosphor import filenews
from phosphor.files import write_file_list_zip


class FileNewsTests(Base):
    def setup_areas(self):
        db = self.server.db
        db.create_file_area("public", "Offen", "", read_level=0, download_level=10, upload_level=10)
        db.create_file_area("secret", "Geheim", "", read_level=200, download_level=200, upload_level=200)
        db.create_area("news", "Neuigkeiten", "")
        db.create_area("net", "Netz", "")
        db.set_echotag(db.area_by_tag("net")["id"], "MY.ECHO")
        for tag, name in (("public", "GUT.ZIP"), ("secret", "GEHEIM.ZIP")):
            area = db.file_area_by_tag(tag)
            db.conn.execute("INSERT INTO files (area_id,name,description,size,sha256,uploader_id,uploaded,status,stored) "
                            "VALUES (?,?,?,?,?,?,?,'ok',?)", (area["id"], name, "Beschreibung", 2048, name, db.get_user_by_handle("sysop")["id"], int(time.time()), name))
        cfg = self.server.config
        cfg.sysop_name, cfg.filenews_days, cfg.filenews_boards = "sysop", 7, ["news", "MY.ECHO", "gibtsnicht"]
        return db

    def messages(self, tag):
        db = self.server.db
        return db.conn.execute("SELECT subject,body,net_status FROM messages WHERE area_id=?", (db.area_by_tag(tag)["id"],)).fetchall()

    async def test_announces_public_files_once_per_interval(self):
        self.setup_areas()
        now = int(time.time()) + 5
        self.assertIn("1 files announced in 2 boards", filenews.tick(self.server, now))
        (subject, body, status), = self.messages("net")
        self.assertIn("GUT.ZIP", body)
        self.assertNotIn("GEHEIM", body)
        self.assertEqual(status, "pending")                               # geht beim nächsten Abruf ins Netz
        self.assertIsNone(filenews.tick(self.server, now + 6 * 86400))    # noch nicht fällig
        self.assertEqual(filenews.tick(self.server, now + 8 * 86400), "filenews: nothing new")
        self.assertEqual(len(self.messages("news")), 1)

    async def test_off_by_default(self):
        db = self.setup_areas()
        self.server.config.filenews_days = 0
        self.assertIsNone(filenews.tick(self.server))
        self.assertEqual(len(self.messages("news")), 0)


class FileListZipTests(unittest.TestCase):
    def test_one_text_file_per_area(self):
        row = lambda area, tag, name, i: {"area_id": i, "area_name": area, "area_tag": tag, "name": name, "size": 10,
                                          "uploaded": 0, "description": "Text zu " + name}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "FILES.ZIP"
            write_file_list_zip(path, [row("Spiele", "games", "A.ZIP", 1), row("Werkzeug", "tools", "B.ZIP", 2)], "BBS")
            with zipfile.ZipFile(str(path)) as z:
                self.assertEqual(sorted(z.namelist()), ["FILES.TXT", "games.TXT", "tools.TXT"])
                games = z.read("games.TXT").decode("cp437")
        self.assertIn("A.ZIP", games)
        self.assertNotIn("B.ZIP", games)


if __name__ == "__main__":
    unittest.main()
