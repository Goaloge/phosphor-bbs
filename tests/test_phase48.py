"""Sicherung der Door-Ordner."""
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from phosphor import backup
from phosphor.db import Database


class DoorBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "data").mkdir()
        self.db = Database(self.base / "data" / "bbs.db")
        self.game = self.base / "doors" / "spiel"
        (self.game / "SAVE").mkdir(parents=True)
        (self.game / "SAVE" / "P1.DAT").write_bytes(b"alt")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_roundtrip_keeps_later_doors(self):
        archive = backup.create_backup(self.base, self.db)
        (self.game / "SAVE" / "P1.DAT").write_bytes(b"neu")
        (self.game / "extra.tmp").write_bytes(b"x")
        later = self.base / "doors" / "spaeter"
        later.mkdir()
        self.db.close()
        backup.restore_backup(archive, self.base)
        self.assertEqual((self.game / "SAVE" / "P1.DAT").read_bytes(), b"alt")
        self.assertFalse((self.game / "extra.tmp").exists())
        self.assertTrue(later.is_dir())

    def test_links_are_skipped_and_hardlinks_stored_as_files(self):
        try:
            os.symlink(self.base / "data", self.game / "dirlink")
            os.symlink(self.game / "SAVE" / "P1.DAT", self.game / "filelink")
            os.link(self.game / "SAVE" / "P1.DAT", self.game / "hard")
        except OSError:
            self.skipTest("keine Links möglich")
        archive = backup.create_backup(self.base, self.db)
        with tarfile.open(archive) as tar:
            members = {m.name: m for m in tar.getmembers()}
        self.assertNotIn("doors/spiel/dirlink", members)
        self.assertNotIn("doors/spiel/filelink", members)
        self.assertTrue(members["doors/spiel/hard"].isfile())
        self.db.close()
        backup.restore_backup(archive, self.base)
        self.assertEqual((self.game / "hard").read_bytes(), b"alt")


if __name__ == "__main__":
    unittest.main()
