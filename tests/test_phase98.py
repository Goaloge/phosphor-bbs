"""Antworten auf Netmail gehen als Netmail zurück; Netmail ist im Postfach gekennzeichnet (0.50.0)."""
import asyncio_quiet  # noqa: F401
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn, messages
from test_phase5a import ENTER
from test_phase6 import FtnBase, HUB, ME


class SenderTests(unittest.TestCase):
    def test_netmail_is_recognised(self):
        got = ftn.netmail_sender({"origin": "2:240/8001", "from_handle": "Fido Friend (2:240/8001)"})
        self.assertEqual((got[0], str(got[1])), ("Fido Friend", "2:240/8001"))
        got = ftn.netmail_sender({"origin": "2:240/8001.5", "from_handle": "Pete (2:240/8001.5)"})
        self.assertEqual((got[0], str(got[1])), ("Pete", "2:240/8001.5"))

    def test_other_mail_is_not(self):
        for mail in ({"origin": None, "from_handle": "alice"}, {"origin": "smtp:1.2.3.4", "from_handle": "x"},
                     {"origin": "unsinn", "from_handle": "x"}, {}):
            self.assertIsNone(ftn.netmail_sender(mail))

    def test_name_falls_back_when_format_is_odd(self):
        got = ftn.netmail_sender({"origin": "2:240/1", "from_handle": "ohne Adresse"})
        self.assertEqual((got[0], str(got[1])), ("Sysop", "2:240/1"))


class ReplyFlowTests(FtnBase):
    async def deliver(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        body = ftn.format_message("Hello over there", ["INTL %s %s" % (ME, HUB), "MSGID: 2:240/1 dddd0001"], [], [], tear="x")
        (self.mgr.inbound / "n.pkt").write_bytes(self.packet([(a, b, 1, "alice", "Fido Friend", "Question", body)]))
        res = await self.mgr.toss()
        self.assertEqual(res["netmail"], 1)

    async def test_reply_goes_out_as_netmail(self):
        await self.deliver()
        c = await self.telnet_login("alice")
        c.send("E")
        await c.expect("Private mail")
        await c.expect("Fido Friend")
        c.send("1" + ENTER)
        await c.expect("Hello over there")
        c.send("R")
        await c.expect("Re: Question")
        await c.expect("Quote the original")
        c.send("n")
        await c.expect("01> ")
        c.send("Thanks, got it" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Netmail queued")
        row = self.db.pending_netmail()[0]
        self.assertEqual((row["to_name"], row["to_addr"], row["subject"], row["from_handle"]),
                         ("Fido Friend", HUB, "Re: Question", "alice"))
        self.assertIn("Thanks, got it", row["body"])

    async def test_the_editor_head_gets_subject_and_recipient(self):
        await self.deliver()
        seen = []

        async def fake(s, subject="", reply=None, private=False, where=""):
            seen.append((subject, where))
            return "Text"

        with mock.patch.object(messages, "edit_text", fake):
            c = await self.telnet_login("alice")
            c.send("E")
            await c.expect("Private mail")
            c.send("1" + ENTER)
            await c.expect("Hello over there")
            c.send("R")
            await c.expect("Netmail queued")
        self.assertEqual(seen, [("Re: Question", "Fido Friend (%s)" % HUB)])

    async def test_netmail_is_marked_in_the_list(self):
        await self.deliver()
        self.db.send_mail(self.sysop, self.alice, "Local hello", "hi")
        c = await self.telnet_login("alice")
        c.send("E")
        await c.expect("Local hello")                  # neueste zuerst
        await c.expect("@Fido Friend")

    async def test_local_mail_reply_still_stays_local(self):
        self.db.send_mail(self.sysop, self.alice, "Local hello", "hi")
        c = await self.telnet_login("alice")
        c.send("E")
        await c.expect("Local hello")
        c.send("1" + ENTER)
        await c.expect("hi")
        c.send("R")
        await c.expect("Re: Local hello")
        await c.expect("Quote the original")
        c.send("n")
        await c.expect("01> ")
        c.send("answer" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Mail sent")
        self.assertEqual(self.db.pending_netmail(), [])
        self.assertEqual(self.db.unread_mail(self.sysop), 1)


if __name__ == "__main__":
    unittest.main()
