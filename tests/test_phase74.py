"""Ausnahme von der Leerlaufgrenze."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.db import Database
from phosphor.session import Session


class NoIdleTests(unittest.TestCase):
    def test_flag_raises_the_limit(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            uid = db.create_user("alice", "x")
            server = SimpleNamespace(theme_names=lambda: [])
            for flag, expected in ((0, 900), (1, 86400)):
                db.update_user(uid, no_idle=flag)
                s = SimpleNamespace(user=db.get_user(uid), server=server, term=SimpleNamespace(idle_timeout=900))
                Session.apply_prefs(s)
                self.assertEqual(s.term.idle_timeout, expected)
            db.close()


if __name__ == "__main__":
    unittest.main()
