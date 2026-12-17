"""Zentraler Dateiordner und automatisches „Re:“ bei Antworten."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.messages import reply_subject
from phosphor.storage import Storage, StorageError
from phosphor.db import Database


class ReplySubjectTests(unittest.TestCase):
    def test_exactly_one_re(self):
        for given in ("Hallo", "Re: Hallo", "RE:re:  Hallo"):
            self.assertEqual(reply_subject(given), "Re: Hallo")
        self.assertEqual(len(reply_subject("x" * 80)), 60)


class CentralFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        (self.base / "data").mkdir(parents=True)
        self.central = Path(self.tmp.name) / "platte"
        self.db = Database(self.base / "data" / "bbs.db")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_areas_get_a_subfolder_and_files_go_there(self):
        storage = Storage(self.base, self.db, [], str(self.central))
        area = self.db.create_file_area("neu", "Neu")
        src = Path(self.tmp.name) / "a.txt"
        src.write_bytes(b"x")
        uid = self.db.create_user("u", "!", level=10)
        fid = self.db.add_file(area, "a.txt", "", 1, "h", uid)
        storage.place(fid, src, area, "a.txt")
        self.assertEqual((self.central / "neu" / "a.txt").read_bytes(), b"x")
        self.assertTrue(storage.available(self.db.get_file(fid)))
        with self.assertRaises(StorageError):
            storage.check_area_path(str(self.central))

    def test_empty_or_too_wide_setting_keeps_the_default(self):
        for value in ("", self.tmp.name, "/"):
            self.assertEqual(Storage(self.base, self.db, [], value).default_dir("x"), Storage(self.base, self.db).default_dir("x"))


if __name__ == "__main__":
    unittest.main()
