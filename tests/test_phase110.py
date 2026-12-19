"""0.63.0: Netze mit Echtnamenpflicht."""
import asyncio_quiet  # noqa: F401
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.db import Database, RealNameMissing, real_name_of


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "bbs.db")
        self.area = self.db.create_area("m", "net", "Netz") if hasattr(self.db, "create_area") else None
        if self.area is None:
            self.area = self.db.conn.execute("INSERT INTO msg_areas (tag,name,echotag) VALUES ('net','Netz','FIDO.TEST')").lastrowid
        else:
            self.db.set_echotag(self.area, "FIDO.TEST")
        self.uid = self.db.create_user("Brainsucker", "x", level=10)
        self.db.real_name_check = lambda tag: tag == "FIDO.TEST"

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_real_name_is_required_and_used(self):
        with self.assertRaises(RealNameMissing):
            self.db.post_message(self.area, self.uid, "s", "b")
        self.db.update_user(self.uid, real_name="Max  Muster")
        mid = self.db.post_message(self.area, self.uid, "s", "b")
        self.assertEqual(self.db.get_message(mid)["from_handle"], "Max Muster")
        self.assertEqual(self.db.get_user_by_real_name("max  muster".replace("  ", " ")), None)
        self.db.update_user(self.uid, real_name="Max Muster")
        self.assertEqual(self.db.get_user_by_real_name("max muster")["id"], self.uid)

    def test_other_boards_keep_the_handle(self):
        self.db.real_name_check = lambda tag: False
        mid = self.db.post_message(self.area, self.uid, "s", "b")
        self.assertEqual(self.db.get_message(mid)["from_handle"], "Brainsucker")
        self.assertEqual(real_name_of({"real_name": "Max"}), "")


if __name__ == "__main__":
    unittest.main()
