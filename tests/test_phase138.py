"""Antwortverfolgung im Nachrichtenleser (O Vorlage, E erste Antwort, X nächste Antwort) und Anwählen aus der BBS-Liste."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import unittest

from test_phase5a import Base, ENTER
from test_phosphor import Client
from phosphor.messages import _thread
from phosphor.outbound import public_address


class ThreadTests(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        db = self.db
        self.area = db.create_area("talk", "Talk")
        self.m1 = db.post_message(self.area, self.sysop, "Start", "Frage")
        self.m2 = db.post_message(self.area, self.alice, "Re: Start", "Antwort A", reply_to=self.m1)
        self.m3 = db.post_message(self.area, self.sysop, "Re: Re: Start", "Antwort auf A", reply_to=self.m2)
        self.m4 = db.post_message(self.area, self.sysop, "Re: Start", "Antwort B", reply_to=self.m1)
        self.other = db.post_message(self.area, self.sysop, "Anderes", "Ohne Bezug")

    def test_thread_positions(self):
        ids = self.db.message_ids(self.area)
        up, kids, nxt = _thread(self.db, ids, self.db.get_message(self.m2))
        self.assertEqual((up, kids, nxt), (ids.index(self.m1), [ids.index(self.m3)], ids.index(self.m4)))
        up, kids, nxt = _thread(self.db, ids, self.db.get_message(self.m1))
        self.assertEqual((up, kids, nxt), (None, [ids.index(self.m2), ids.index(self.m4)], None))
        self.assertEqual(_thread(self.db, ids, self.db.get_message(self.other)), (None, [], None))

    def test_deleted_or_hidden_messages_do_not_count(self):
        self.db.delete_message(self.m3)
        ids = self.db.message_ids(self.area)
        self.assertEqual(_thread(self.db, ids, self.db.get_message(self.m2))[1], [])
        shown = [i for i in ids if i != self.m1]                  # Vorlage nicht in der Liste (z. B. ignorierter Absender)
        self.assertIsNone(_thread(self.db, shown, self.db.get_message(self.m2))[0])

    async def login(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c

    async def test_reader_follows_the_chain(self):
        c = await self.login()
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("%d%s" % (self.area, ENTER))
        await c.expect("Replies to this message: 2")                                # Nachricht 1 mit zwei Antworten (Hinweis steht vor dem Text)
        await c.expect("Frage")
        c.send("E")                                                # erste Antwort
        await c.expect("replies to no. 1")
        await c.expect("Antwort A")
        c.send("X")                                                # nächste Antwort auf dieselbe Vorlage
        await c.expect("Antwort B")
        c.send("X")
        await c.expect("No further reply")
        c.send("O")                                                # zurück zur Vorlage
        await c.expect("Frage")
        c.send("O")
        await c.expect("not a reply")


class DialTests(Base):
    config_kw = {"bbslist_dial": True}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.db.add_bbs("Inside", "127.0.0.1", 2323, "Hugo", "Mystic", "intern", self.alice, "ok")

    async def login(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c

    async def test_internal_addresses_are_blocked(self):
        for host in ("127.0.0.1", "localhost", "192.168.1.5", "10.0.0.8", "172.16.3.1", "169.254.1.1", "::1", "0.0.0.0"):
            state, address = await public_address(host, 23)
            self.assertEqual((state, address), ("private", ""), host)
        state, address = await public_address("8.8.8.8", 23)
        self.assertEqual((state, address), ("ok", "8.8.8.8"))

    async def test_dial_target_inside_is_refused(self):
        c = await self.login()
        c.send("B")
        await c.expect("BBS list")
        c.send("D1" + ENTER)
        await c.expect("Call Inside (127.0.0.1:2323)?")
        c.send("y")
        await c.expect("not a public address")
        c.send(" ")

    async def test_dial_off_and_level(self):
        self.server.config.bbslist_dial = False
        c = await self.login()
        c.send("B")
        await c.expect("BBS list")
        c.send("D1" + ENTER)
        await c.expect("not switched on")
        c.send(" ")
        self.server.config.bbslist_dial = True
        self.server.config.bbslist_dial_level = 100
        c.send("D1" + ENTER)
        await c.expect("do not have the level")


if __name__ == "__main__":
    unittest.main()
