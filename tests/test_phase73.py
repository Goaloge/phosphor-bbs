"""Top-Listen als Datei."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.__main__ import main
from phosphor.db import Database


class TopListFileTests(unittest.TestCase):
    def test_command_writes_public_lists(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data").mkdir()
            db = Database(Path(d) / "data" / "bbs.db")
            uid = db.create_user("a|lice", "x")
            db.update_user(uid, call_count=3)
            db.close()
            out = Path(d) / "t.ans"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["toplists", "--dir", d, "--out", str(out), "--lang", "en"]), 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("lice", text)
            self.assertIn("     3|07", text)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["toplists", "--dir", d + "/weg"]), 1)


if __name__ == "__main__":
    unittest.main()
