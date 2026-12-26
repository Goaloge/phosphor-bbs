"""Posteingang mit Lightbar: auswählen, lesen, löschen, verlassen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import unittest

from test_phase5a import Base, ENTER
from test_phosphor import Client


class MailBarTests(Base):
    async def test_pick_with_arrows_read_delete_and_leave(self):
        db = self.server.db
        alice = db.get_user_by_handle("alice")
        c = Client(*await asyncio.open_connection("127.0.0.1", self.server.port))
        for prompt, answer in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER)):
            await c.expect(prompt)
            c.send(answer)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        for subject in ("Erste Post", "Zweite Post"):
            db.send_mail(alice["id"], alice["id"], subject, "Inhalt von " + subject)
        newest, older = [m["subject"] for m in db.inbox(alice["id"])]
        c.send("E")
        await c.expect("Enter = read")
        c.send("\x1b[B" + ENTER)                                        # Balken eine Zeile tiefer
        await c.expect("Inhalt von " + older)
        c.send("Q")
        await c.expect("Enter = read")
        c.send("D")
        await c.expect("Delete message")
        c.send("Y")
        await c.expect("Enter = read")
        self.assertEqual(len(db.inbox(alice["id"])), 1)
        c.send("Q")
        await c.expect("Main Menu")


if __name__ == "__main__":
    unittest.main()
