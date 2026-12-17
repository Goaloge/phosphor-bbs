"""Mehrere Entwürfe."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from phosphor import messages
from phosphor.db import Database
from test_phase57 import session


class ManyDraftTests(unittest.IsolatedAsyncioTestCase):
    async def test_park_pick_and_limit(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            uid = db.create_user("alice", "x")
            self.assertIsNone(await messages.edit_text(session(db, uid, ["eins", "/e"]), "A"))
            self.assertIsNone(await messages.edit_text(session(db, uid, ["zwei", "/e"], answer=False), "B"))
            self.assertEqual([x["subject"] for x in db.drafts(uid)], ["B", "A"])

            s = session(db, uid, ["/s"])

            async def pick(*a, **k):
                return "2"
            s.prompt = pick
            self.assertEqual(await messages.edit_text(s, "C"), "eins")
            self.assertEqual([x["subject"] for x in db.drafts(uid)], ["B"])     # nur der übernommene ist weg
            for n in range(9):
                db.save_draft(uid, str(n), "t")
            self.assertEqual(len(db.drafts(uid)), 5)
            db.close()


if __name__ == "__main__":
    unittest.main()
