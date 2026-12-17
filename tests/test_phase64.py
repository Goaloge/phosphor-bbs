"""Lesezeiger, Weiterleiten, private Antwort und Editor-Komfort."""
import asyncio
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from phosphor import auth, fsedit, messages
from phosphor.config import Config
from phosphor.db import Database
from phosphor.server import BBSServer
from test_phosphor import Client


class BufferTests(unittest.TestCase):
    def test_reflow_keeps_quotes_and_blank_lines(self):
        buf = fsedit.Buffer(10, 20)
        buf.lines, buf.soft = ["> zitat", "a", "bb cc", "dd ee ff", "", "g"], [False] * 6
        buf.row = 2
        buf.reflow()
        self.assertEqual(buf.lines, ["> zitat", "a bb cc dd", "ee ff", "", "g"])
        self.assertEqual((buf.row, buf.col), (2, 5))

    def test_cut_and_paste(self):
        buf = fsedit.Buffer(20, 3)
        buf.lines, buf.soft, buf.row = ["eins", "zwei", "drei"], [False] * 3, 0
        cut = [buf.cut_line(), buf.cut_line()]
        self.assertEqual(buf.lines, ["drei"])
        self.assertTrue(buf.paste(cut))
        self.assertEqual(buf.lines, ["eins", "zwei", "drei"])
        self.assertFalse(buf.paste(cut))                      # kein Platz: nichts halb einfügen
        self.assertEqual(len(buf.lines), 3)

    def test_words(self):
        buf = fsedit.Buffer(40, 3)
        buf.load("eins  zwei drei")
        buf.word_left()
        self.assertEqual(buf.col, 11)
        buf.delete_word()
        self.assertEqual(buf.text(), "eins  drei")
        buf.col = 0
        buf.word_right()
        self.assertEqual(buf.col, 6)


class EditorKeyTests(unittest.IsolatedAsyncioTestCase):
    async def test_control_keys(self):
        keys = list("eins") + ["ENTER"] + list("zwei") + ["UP", "CTRL_K", "CTRL_K", "CTRL_U", "CTRL_U", "CTRL_Z"]

        async def send(*a):
            pass

        async def read_key():
            return keys.pop(0)
        term = SimpleNamespace(width=80, height=24, send=send, read_key=read_key)
        s = SimpleNamespace(term=term, t=lambda key, **kw: key)
        body = await fsedit.Editor(s, "x", None, 50, 1000, 72).run()
        self.assertEqual(body, "eins\nzwei\neins\nzwei")


class PointerTests(unittest.TestCase):
    def test_set_back_and_forward(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            uid, other = db.create_user("alice", "x"), db.create_user("bob", "x")
            area = db.areas(255, uid)[0]["id"]
            old = db.post_message(area, other, "alt", "a", created=1000)
            new = db.post_message(area, other, "neu", "b", created=int(time.time()))
            db.reset_lastread(uid, area)
            self.assertEqual(db.lastread(uid, area), new)
            db.reset_lastread(uid, area, messages.parse_date("2000-01-01"))
            self.assertEqual(db.lastread(uid, area), new - 1)
            self.assertGreaterEqual(db.lastread(uid, area), old)
            db.reset_lastread(uid, area, int(time.time()) + 86400)
            self.assertEqual(db.lastread(uid, area), new)
        self.assertIsNone(messages.parse_date("31.02.x"))
        self.assertEqual(messages.parse_date("01.02.2026"), messages.parse_date("2026-02-01"))


class ReaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_forward_and_mail_reply(self):
        with tempfile.TemporaryDirectory() as d:
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False, fse_enabled=False))
            await server.start()
            try:
                db = server.db
                db.create_user("alice", auth.hash_password("secret123"))
                bob = db.create_user("bob", auth.hash_password("secret123"))
                first, second = db.areas(10, bob)[:2]
                db.post_message(first["id"], bob, "Hallo", "Inhalt")
                c = Client(*await asyncio.open_connection("127.0.0.1", server.port))
                await c.expect("Language"); c.send("E")
                await c.expect("Choose"); c.send("3")
                await c.expect("Handle"); c.send("alice\r\0")
                await c.expect("assword"); c.send("secret123\r\0")
                for _ in range(5):
                    try:
                        await c.expect("ress any key", timeout=2); c.send(" ")
                    except (AssertionError, asyncio.TimeoutError):
                        break
                c.send("M"); c.send("N")
                await c.expect("[F]orward")
                c.send("F")
                await c.expect("Forward to"); c.send("1\r\0")
                await c.expect("Forwarded to")
                copy = db.get_message(db.message_ids(second["id"])[-1])
                self.assertEqual(copy["subject"], "Fwd: Hallo")
                self.assertIn("from bob", copy["body"])
                await c.expect("[F]orward"); c.send("M")
                await c.expect("Re: Hallo")
                c.send("danke\r\0/s\r\0")
                await c.expect("Mail sent")
                self.assertEqual(db.inbox(bob)[0]["subject"], "Re: Hallo")
                c.w.close()
                await asyncio.sleep(0.5)
            finally:
                await server.stop()
                server.db.close()


if __name__ == "__main__":
    unittest.main()
