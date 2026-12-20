"""Tests: Rendering, Passwörter, Datenbank und ein kompletter Telnet-Durchlauf."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import tempfile
import unittest
from pathlib import Path

from phosphor import auth
from phosphor.config import Config
from phosphor.db import Database
from phosphor.server import BBSServer
from phosphor.terminal import clean_text, render
from phosphor.telnet import TelnetStream


class RenderTests(unittest.TestCase):
    def test_colors_and_mci(self):
        out = render("|15Hi |UN|07", {"UN": "Bob"}, ansi=True)
        self.assertEqual(out, "\x1b[1;37mHi Bob\x1b[22;37m")

    def test_plain_strips_colors(self):
        self.assertEqual(render("|12Err|07 |BN", {"BN": "X"}, ansi=False), "Err X")

    def test_unknown_code_left_alone(self):
        self.assertEqual(render("a |ZZ b", {}, ansi=True), "a |ZZ b")

    def test_user_input_cannot_inject(self):
        self.assertEqual(clean_text("a\x1b[31m|15b"), "a[31m/15b")

    def test_ascii_fallback(self):
        s = TelnetStream(None, None)
        self.assertEqual(s.encode("Grüße ═"), b"Gruesse =")


class AuthDbTests(unittest.TestCase):
    def test_password(self):
        h = auth.hash_password("geheim123")
        self.assertTrue(auth.verify_password("geheim123", h))
        self.assertFalse(auth.verify_password("falsch", h))
        self.assertFalse(auth.verify_password("x", "kaputt"))

    def test_db(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "t.db")
            uid = db.create_user("Anna", "h", level=10)
            self.assertEqual(db.get_user_by_handle("anna")["id"], uid)   # NOCASE
            db.log_call(uid, "1.2.3.4")
            self.assertEqual(db.get_user(uid)["call_count"], 1)
            with self.assertRaises(ValueError):
                db.update_user(uid, handle="x")
            db.close()


class Client:
    def __init__(self, reader, writer):
        self.r, self.w, self.buf = reader, writer, ""

    async def expect(self, text, timeout=12):
        end = asyncio.get_running_loop().time() + timeout
        while text not in self.buf:
            left = end - asyncio.get_running_loop().time()
            if left <= 0:
                raise AssertionError("nicht gesehen: %r in %r" % (text, self.buf[-400:]))
            data = await asyncio.wait_for(self.r.read(4096), left)
            if not data:
                raise AssertionError("Verbindung zu: %r" % text)
            self.buf += data.decode("latin-1")
        self.buf = self.buf.split(text, 1)[1]

    def send(self, s):
        self.w.write(s.encode())


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = Config(host="127.0.0.1", port=0, min_password=6)
        self.server = BBSServer(Path(self.tmp.name), cfg)
        await self.server.start()

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    async def connect(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        return Client(r, w)

    async def to_login(self, c, lang="E"):
        await c.expect("Language")
        c.send(lang)
        await c.expect("Choose" if lang == "E" else "Auswahl")
        c.send("3")                                   # ASCII
        await c.expect("Handle" if lang == "E" else "Handle")

    async def test_register_login_menu_logout(self):
        c = await self.connect()
        await self.to_login(c)
        c.send("NEW\r\0")
        await c.expect("Choose a handle")
        c.send("tester\r\0")
        await c.expect("Choose a password")
        c.send("secret123\r\0")
        await c.expect("Repeat password")
        c.send("secret123\r\0")
        for answer in ("x y", "x@example.org", "x"):    # Name, E-Mail (wird jetzt geprüft), Ort
            await c.expect("(optional): ")
            c.send(answer + "\r\n")
        await c.expect("Account created")
        await c.expect("first call")
        await c.expect("Read your new mail")           # die Willkommens-Post
        c.send("n")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")

        # zweiter Anruf: Login, Who's online, Auflegen
        c = await self.connect()
        await self.to_login(c, "D")                    # Deutsch
        c.send("tester\r\0")
        await c.expect("Passwort")
        c.send("secret123\r\0")
        await c.expect("Willkommen zur")
        await c.expect("jetzt lesen?")                 # die Willkommens-Post ist noch ungelesen
        c.send("n")
        c.send(" ")
        await c.expect("Hauptmen")
        c.send("W")
        await c.expect("tester")
        c.send(" ")
        await c.expect("Hauptmen")
        c.send("S")                                    # Sysop-Menü darf Stufe 10 nicht öffnen
        c.send("Q")
        await c.expect("Danke f")

    async def test_wrong_password_and_lockout(self):
        self.server.db.create_user("bob", auth.hash_password("rightpass"), level=10)
        c = await self.connect()
        await self.to_login(c)
        for _ in range(3):
            c.send("bob\r\0")
            await c.expect("Password")
            c.send("nope\r\0")
            await c.expect("Wrong handle or password")
        await c.expect("Too many failed attempts")


if __name__ == "__main__":
    unittest.main()
