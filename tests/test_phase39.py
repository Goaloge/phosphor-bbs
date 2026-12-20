"""Vollbild-Editor: Textpuffer, Zitatzeilen und der Weg über Telnet (ANSI) mit Zitatfenster."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.fsedit import Buffer, quote_lines
from test_phase5a import Base, ENTER
from test_phosphor import Client

ESC = "\x1b"


def typed(text, width=20, max_lines=10):
    b = Buffer(width, max_lines)
    for ch in text:
        b.enter() if ch == "\n" else b.insert(ch)
    return b


class BufferTests(unittest.TestCase):
    def test_word_wrap_keeps_words_and_cursor(self):
        b = typed("eins zwei drei vier fuenf sechs")
        self.assertEqual(b.lines, ["eins zwei drei vier", "fuenf sechs"])
        self.assertEqual((b.row, b.col), (1, 11))
        self.assertEqual(typed("x" * 45).lines, ["x" * 20, "x" * 20, "x" * 5])

    def test_insert_in_the_middle_pushes_into_the_soft_line(self):
        b = typed("eins zwei drei vier fuenf")
        b.row, b.col = 0, 0
        for ch in "null ":
            b.insert(ch)
        self.assertEqual(b.lines, ["null eins zwei drei", "vier fuenf"])
        self.assertEqual((b.row, b.col), (0, 5))

    def test_enter_backspace_delete(self):
        b = typed("ab\ncd")
        b.col = 0
        b.backspace()
        self.assertEqual((b.lines, b.row, b.col), (["abcd"], 0, 2))
        b.delete()
        self.assertEqual(b.lines, ["abd"])
        b = typed("ab\n")
        b.backspace()
        self.assertEqual((b.lines, b.row, b.col), (["ab"], 0, 2))
        b.delete_line()
        self.assertEqual((b.lines, b.row, b.col), ([""], 0, 0))

    def test_line_limit(self):
        b = typed("a\nb", max_lines=2)
        self.assertFalse(b.enter())
        self.assertFalse(b.paste_line("> x"))
        for ch in "y" * 40:
            b.insert(ch)
        self.assertEqual(len(b.lines), 2)
        self.assertLessEqual(max(map(len, b.lines)), 20)

    def test_paste_and_move(self):
        b = typed("hallo")
        b.col = 0
        b.paste_line("> alt")
        self.assertEqual((b.lines, b.row), (["> alt", "hallo"], 1))
        b.move("LEFT", 5)
        self.assertEqual((b.row, b.col), (0, 5))
        b.move("PGDN", 5)
        b.move("END", 5)
        self.assertEqual((b.row, b.col), (1, 5))

    def test_quote_lines_wrap_and_drop_control_characters(self):
        q = quote_lines("\x1b[31mrot\x07\n\n" + "wort " * 12 + "\n\n", 20)
        self.assertEqual(q[0], "> [31mrot")
        self.assertEqual(q[1], "> ")
        self.assertTrue(all(x.startswith("> ") and len(x) <= 20 for x in q))
        self.assertNotEqual(q[-1], "> ")


class TelnetTests(Base):
    async def ansi_login(self, handle):
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for expect, answer in (("Language", "E"), ("Choose", "1"), ("Handle", handle + ENTER), ("Password", "password1" + ENTER), ("press any key", " ")):
            if expect == "press any key":
                while expect not in c.buf and "Read your new mail" not in c.buf:     # Frage bei ungelesener Post
                    c.buf += (await asyncio.wait_for(c.r.read(4096), 12)).decode("latin-1") or expect
                if "Read your new mail" in c.buf:
                    c.send("n")
            await c.expect(expect)
            c.send(answer)
        await c.expect("Main Menu")
        return c

    async def keys(self, c, *keys):
        for k in keys:
            c.send(k)
            await c.w.drain()
            await asyncio.sleep(0.25 if k == ESC else 0.02)

    async def test_write_mail_full_screen(self):
        c = await self.ansi_login("alice")
        c.send("E")
        await c.expect("= back")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("sysop" + ENTER)
        await c.expect("Subject")
        c.send("Hallo" + ENTER)
        await c.expect("ESC commands")
        await self.keys(c, "Zeile eins", "\r\0", "zwei |15 bleibt", ESC + "[A", ESC + "[F", "!", "\x1a")
        await c.expect("Mail sent")
        m = self.db.get_mail(self.db.inbox(self.sysop)[0]["id"], self.sysop)
        self.assertEqual(m["body"], "Zeile eins!\nzwei |15 bleibt")

    async def test_reply_has_the_quote_in_the_text_like_an_email(self):
        self.db.send_mail(self.sysop, self.alice, "Frage", "erste Zeile\nzweite Zeile")
        c = await self.ansi_login("alice")
        c.send("E")
        await c.expect("= back")
        c.send("1" + ENTER)
        await c.expect("[R]eply")
        c.send("r")
        await c.expect("Re: Frage")
        await c.expect("ESC commands")
        await asyncio.sleep(0.3)
        await self.keys(c, "ok", ESC, "s")               # der Cursor steht hinter dem Zitat, auf der Leerzeile
        await c.expect("Mail sent")
        m = self.db.get_mail(self.db.inbox(self.sysop)[0]["id"], self.sysop)
        self.assertRegex(m["body"], r"^On \d{4}-\d\d-\d\d \d\d:\d\d, sysop wrote:\n> erste Zeile\n> zweite Zeile\n\nok$")


class LineEditorStillThere(Base):
    config_kw = {"fse_enabled": False}

    async def test_setting_switches_back(self):
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for expect, answer in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER), ("press any key", " ")):
            if expect == "press any key":
                while expect not in c.buf and "Read your new mail" not in c.buf:     # Frage bei ungelesener Post
                    c.buf += (await asyncio.wait_for(c.r.read(4096), 12)).decode("latin-1") or expect
                if "Read your new mail" in c.buf:
                    c.send("n")
            await c.expect(expect)
            c.send(answer)
        await c.expect("Main Menu")
        c.send("E")
        await c.expect("= back")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("sysop" + ENTER)
        await c.expect("Subject")
        c.send("Hallo" + ENTER)
        await c.expect("01")
        c.send("text" + ENTER + "/s" + ENTER)
        await c.expect("Mail sent")


if __name__ == "__main__":
    unittest.main()
