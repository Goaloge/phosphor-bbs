"""Entwürfe unterbrochener Nachrichten."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import fsedit, messages
from phosphor.db import Database
from phosphor.telnet import Disconnected


class Term:
    ansi, width, height = False, 80, 24

    def __init__(self, lines):
        self.lines = list(lines)

    async def read_line(self, n):
        if not self.lines:
            raise Disconnected()
        return self.lines.pop(0)

    async def send(self, text):
        pass


def session(db, uid, lines, answer=True):
    async def nothing(*a, **k):
        pass

    async def confirm(*a, **k):
        return answer
    return SimpleNamespace(server=SimpleNamespace(db=db, config=SimpleNamespace(fse_enabled=False)), user={"id": uid}, term=Term(lines), say=nothing, confirm=confirm)


class DraftTests(unittest.IsolatedAsyncioTestCase):
    async def test_keep_restore_and_delete(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            uid = db.create_user("alice", "x")
            with self.assertRaises(Disconnected):
                await messages.edit_text(session(db, uid, ["erste", "zweite"]), "Betreff")
            self.assertEqual(db.draft(uid)["body"], "erste\nzweite")
            self.assertIsNone(await messages.edit_text(session(db, uid, ["/a"], answer=False), "x"))
            self.assertIsNotNone(db.draft(uid))                       # abgelehnt: bleibt liegen
            self.assertEqual(await messages.edit_text(session(db, uid, ["dritte", "/s"]), "Neu"), "erste\nzweite\ndritte")
            self.assertIsNone(db.draft(uid))

    async def test_private_text_is_not_offered_for_a_public_board(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            uid = db.create_user("alice", "x")
            with self.assertRaises(Disconnected):
                await messages.edit_text(session(db, uid, ["geheim"]), "Post", private=True)
            self.assertEqual(await messages.edit_text(session(db, uid, ["neu", "/s"]), "Brett"), "neu")
            self.assertEqual(await messages.edit_text(session(db, uid, ["/s"]), "Post", private=True), "geheim")

    def test_buffer_wraps_long_draft(self):
        buf = fsedit.Buffer(10, 5)
        buf.load("eins zwei drei vier")
        self.assertEqual(buf.text(), "eins zwei\ndrei vier")
        self.assertEqual((buf.row, buf.col), (1, 9))


if __name__ == "__main__":
    unittest.main()
