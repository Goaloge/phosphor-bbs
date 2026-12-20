"""Phase 2: Nachrichtenbereiche, private Post, One-Liner."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import tempfile
import unittest
from pathlib import Path

from phosphor import auth
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r\0"


class Phase2Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = BBSServer(Path(self.tmp.name), Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.alice = self.db.create_user("alice", h, level=10)
        self.bob = self.db.create_user("bob", h, level=10)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def login(self, handle, before=None):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        if before:
            await c.expect(before)
        while "press any key" not in c.buf and "Read your new mail" not in c.buf:     # Frage bei ungelesener Post
            c.buf += (await asyncio.wait_for(c.r.read(4096), 12)).decode("latin-1") or "press any key"
        if "Read your new mail" in c.buf:
            c.send("n")
        await c.expect("press any key")
        return c

    async def to_main(self, c):
        c.send(" ")
        await c.expect("Main Menu")

    async def test_write_and_read_message_with_pipes(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("No messages in this area yet")
        await c.expect("Write the first message?")
        c.send("y")
        await c.expect("Subject: ")
        c.send("Hello World" + ENTER)
        await c.expect("01> ")
        c.send("First |11 line" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Message saved")
        await c.expect("First |11 line")            # Pipes bleiben Text, kein Farbcode
        await c.expect("[Q]uit")
        c.send("Q")
        await c.expect("Area number")
        c.send(ENTER)
        await c.expect("Messages")
        c.send("Q")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        self.assertEqual(len(self.db.message_ids(1)), 1)

    async def test_unread_summary_and_newscan(self):
        mid = self.db.post_message(1, self.alice, "News", "Body text", None)
        c = await self.login("bob", "You have 1 new message(s) and 0 new mail(s)")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("N")
        await c.expect("Body text")
        await c.expect("[Q]uit")
        c.send(ENTER)                                 # letzte Nachricht -> Scan beendet
        await c.expect("Scan complete")
        self.assertEqual(self.db.lastread(self.bob, 1), mid)
        self.assertEqual(self.db.unread_total(self.bob, 10), 0)
        self.assertEqual(self.db.unread_total(self.alice, 10), 0)   # eigene zählen nicht

    async def test_private_mail(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("E")
        await c.expect("mailbox is empty")
        await c.expect("Number to read")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("nobody" + ENTER)
        await c.expect("No such user")
        await c.expect("Number to read")
        c.send("w" + ENTER)
        await c.expect("Send to")
        c.send("bob" + ENTER)
        await c.expect("Subject: ")
        c.send("Hallo" + ENTER)
        await c.expect("01> ")
        c.send("Hi Bob" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Mail sent to bob")
        await c.expect("Number to read")
        c.send("q" + ENTER)
        await c.expect("Main Menu")
        c.send("Q")

        c = await self.login("bob", "0 new message(s) and 1 new mail(s)")
        await self.to_main(c)
        c.send("E")
        await c.expect("Hallo")
        await c.expect("Number to read")
        c.send("1" + ENTER)
        await c.expect("Hi Bob")
        await c.expect("[Q]uit")
        c.send("D")
        await c.expect("Mail deleted")
        await c.expect("Number to read")
        c.send("q" + ENTER)
        await c.expect("Main Menu")
        self.assertEqual(self.db.inbox(self.bob), [])

    async def test_oneliner(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("O")
        await c.expect("No one-liners yet")
        await c.expect("Add yours?")
        c.send("y")
        await c.expect("Your line")
        c.send("hi |15 there" + ENTER)
        await c.expect("Added")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("O")
        await c.expect("alice: hi |15 there")
        self.assertEqual(self.db.recent_oneliners()[0]["text"], "hi |15 there")

    async def test_access_levels(self):
        area = self.db.create_area("staff", "Staff", "", read_level=0, write_level=50)
        self.db.post_message(area, self.bob, "Rules", "Be nice", None)
        c = await self.login("alice")
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Staff")
        await c.expect("Area number")
        c.send("4" + ENTER)
        await c.expect("Be nice")
        await c.expect("[Q]uit")
        c.send("W")                                   # Stufe 10 < Schreibstufe 50
        await c.expect("not allowed")


if __name__ == "__main__":
    unittest.main()
