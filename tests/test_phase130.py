"""Frage beim Login, ob neue private Post gelesen werden soll."""
import asyncio_quiet  # noqa: F401
import asyncio
import unittest

from test_phase2 import Phase2Tests
from test_phosphor import Client

ENTER = "\r"


class LoginMailTests(Phase2Tests):
    async def start(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("bob" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("Read your new mail")
        return c

    async def test_reads_new_mail_in_order(self):
        self.db.send_mail(self.alice, self.bob, "Erste", "hallo eins", created=1000)
        self.db.send_mail(self.alice, self.bob, "Zweite", "hallo zwei", created=2000)
        c = await self.start()
        c.send("y")
        await c.expect("hallo eins")
        c.send("n")
        await c.expect("hallo zwei")
        c.send("n")
        await c.expect("press any key")
        self.assertEqual(self.db.unread_mail(self.bob), 0)

    async def test_no_keeps_mail_unread(self):
        self.db.send_mail(self.alice, self.bob, "Erste", "hallo eins")
        c = await self.start()
        c.send("n")
        await c.expect("press any key")
        self.assertEqual(self.db.unread_mail(self.bob), 1)


for _name in [n for n in dir(Phase2Tests) if n.startswith("test_")]:     # die geerbten Tests laufen in ihrer eigenen Datei
    setattr(LoginMailTests, _name, None)
del Phase2Tests

if __name__ == "__main__":
    unittest.main()
