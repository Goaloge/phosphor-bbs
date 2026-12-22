"""Sysop-Chat: Ruf mit Banner und Ton, geteilter Bildschirm (ANSI) und einfache Zeilenansicht."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import unittest

from test_phase5a import Base, ENTER
from test_phosphor import Client


class SysopChatTests(Base):
    async def login(self, handle, term):
        """Wie telnet_login, aber mit wählbarem Terminal (1 = UTF-8 mit ANSI, 3 = schlicht)."""
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send(term)
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c

    async def test_plain_call_and_talk(self):
        a, s = await self.login("alice", "3"), await self.login("sysop", "3")
        a.send("y")
        await a.expect("=== Sysop chat ===")
        await a.expect("Sysop has been paged")
        s.send("y")
        await s.expect("=== Sysop chat ===")
        await a.expect("sysop is here")
        a.send("hello" + ENTER)
        await s.expect("[alice] hello")
        s.send("hi back" + ENTER)
        await a.expect("[sysop] hi back")
        s.send("\x1b")
        await a.expect("The other side ended the chat")
        await s.expect("Sysop chat ended")
        await a.expect("Main Menu")
        self.assertEqual(self.server.sysopcalls, {})

    async def test_banner_and_bell_reach_the_sysop(self):
        a, s = await self.login("alice", "1"), await self.login("sysop", "1")
        a.send("y")
        await s.expect("\x07")
        await s.expect("alice is paging the sysop: main menu, key Y")
        s.send("y")
        await a.expect("sysop")
        a.send("abc")
        await s.expect("abc")
        s.send("\x1b")
        await a.expect("The other side ended the chat")

    async def test_bell_can_be_turned_off(self):
        self.server.config.page_bell = False
        a, s = await self.login("alice", "1"), await self.login("sysop", "1")
        a.send("y")
        await s.expect("is paging the sysop")
        self.assertNotIn("\x07", s.buf)

    async def test_no_sysop_online(self):
        a = await self.login("alice", "3")
        a.send("y")
        await a.expect("No sysop is online")

    async def test_nothing_to_answer(self):
        s = await self.login("sysop", "3")
        s.send("y")
        await s.expect("Nobody is paging the sysop")

    async def test_page_from_inside_the_chat(self):
        a, s = await self.login("alice", "3"), await self.login("sysop", "3")
        a.send("c")
        await a.expect("Chat ===")
        a.send("/page" + ENTER)
        await a.expect("=== Sysop chat ===")
        s.send("y")
        await s.expect("=== Sysop chat ===")
        s.send("\x1b")
        await a.expect("Main Menu")

    async def test_caller_leaving_ends_the_call(self):
        a, s = await self.login("alice", "3"), await self.login("sysop", "3")
        a.send("y")
        await a.expect("Sysop has been paged")
        a.send("\x1b")
        await a.expect("Main Menu")
        s.send("y")
        await s.expect("Nobody is paging the sysop")


    async def test_no_terminal_sysop_but_backend_open(self):
        from phosphor import control
        a = await self.login("alice", "3")
        a.send("y")                                   # niemand zu rufen: weder Terminal-Sysop noch offenes Backend
        await a.expect("No sysop is online")
        control.touch_panel(self.server.base_dir)     # Backend ist offen
        a.send("y")
        await a.expect("Sysop has been paged")
        self.server.control.publish()
        calls = control.read_calls(self.server.base_dir)
        self.assertEqual([c["caller"] for c in calls], ["alice"])
        self.assertIsNone(calls[0]["sysop"])
        cid = calls[0]["id"]
        control.request_chat(self.server.base_dir, "answer", cid)
        control.process_chat(self.server)
        await a.expect("is here")
        control.request_chat(self.server.base_dir, "say", cid, "hallo alice")
        control.process_chat(self.server)
        await a.expect("hallo alice")
        a.send("hi sysop" + ENTER)
        await asyncio.sleep(0.3)
        self.server.control.publish()
        call = control.read_calls(self.server.base_dir)[0]
        self.assertTrue(call["web"])
        self.assertEqual(call["log"], [["sysop", "hallo alice"], ["user", "hi sysop"]])
        control.request_chat(self.server.base_dir, "end", cid)
        control.process_chat(self.server)
        await a.expect("The other side ended the chat")
        await a.expect("Main Menu")
        self.server.control.publish()
        self.assertTrue(control.read_calls(self.server.base_dir)[0]["ended"])

    async def test_bad_chat_requests_are_refused(self):
        from phosphor import control
        base = self.server.base_dir
        self.server.control.publish()
        for args in (("rm", "abcd1234"), ("say", "../etc"), ("say", "abcd1234", "x" * 500)):
            with self.assertRaises(ValueError):
                control.request_chat(base, *args)


if __name__ == "__main__":
    unittest.main()
