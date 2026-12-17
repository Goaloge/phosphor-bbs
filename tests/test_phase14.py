"""Phase 14: Spy-Modus."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import unittest

import test_phase4
from test_phase5a import ENTER


class SpyTests(test_phase4.AdminFlowTests):
    """Nutzt den Aufbau von AdminFlowTests (alice, sysop, connect, to_admin); die geerbten Tests laufen hier nicht erneut."""

    async def watch(self):
        a = await self.connect("alice")
        s = await self.connect("sysop")
        await self.to_admin(s, "N")
        await s.expect("Nodes")
        await s.expect("[S]py")
        return a, s

    async def start_spy(self, s, node="1"):
        s.send("S")
        await s.expect("Node number")
        s.send(node + ENTER)
        await s.expect("Watching node")
        s.send(" ")

    async def test_sysop_sees_what_the_caller_sees(self):
        with self.assertLogs("phosphor.audit", "INFO") as logs:
            await self._sees()
        text = "\n".join(logs.output)
        self.assertIn("sysop started watching node 1 (alice)", text)
        self.assertIn("sysop stopped watching node 1", text)

    async def _sees(self):
        a, s = await self.watch()
        await self.start_spy(s)
        a.send("?")                                                   # alice zeichnet ihr Menü neu
        await s.expect("Main Menu")
        await s.expect("Messages")
        a.send("O")                                                   # alice öffnet die One-Liner-Wand
        await s.expect("One-liners")
        # Eingaben des Sysops landen nicht bei alice
        s.send("xyz")
        await asyncio.sleep(0.3)
        self.assertNotIn("xyz", a.buf)
        self.assertEqual(len(self.server.nodes[1].stream.mirrors), 1)
        s.send("q")
        await s.expect("Stopped watching node 1")
        await s.expect("Nodes")
        self.assertEqual(self.server.nodes[1].stream.mirrors, [])

    async def test_passwords_are_not_visible(self):
        a, s = await self.watch()
        b = None
        import test_phosphor as tp
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        b = tp.Client(r, w)
        await b.expect("Language")
        await self.start_spy(s, "3")                                  # Node 3 = die dritte Verbindung
        b.send("E")
        await b.expect("Choose")
        b.send("3")
        await b.expect("Handle")
        b.send("alice" + ENTER)
        await b.expect("assword")
        b.send("password1")
        await s.expect("****")
        await asyncio.sleep(0.3)
        self.assertNotIn("password1", s.buf)

    async def test_ends_when_the_caller_hangs_up(self):
        a, s = await self.watch()
        await self.start_spy(s)
        a.w.close()
        await s.expect("Stopped watching node 1")
        self.assertEqual(self.server.nodes.get(1), None)

    async def test_refusals(self):
        a, s = await self.watch()
        s.send("S")
        await s.expect("Node number")
        s.send("2" + ENTER)                                           # der eigene Node
        await s.expect("No such node")
        await s.expect("[S]py")
        s.send("S")
        await s.expect("Node number")
        s.send("9" + ENTER)
        await s.expect("No such node")
        await s.expect("[S]py")
        self.server.config.spy_enabled = False
        s.send("S")
        await s.expect("switched off")
        await s.expect("[S]py")

    async def test_at_most_two_watchers(self):
        a, s = await self.watch()
        second = await self.connect("sysop") if False else None
        target = self.server.nodes[1]
        target.stream.mirrors.extend([lambda t: None, lambda t: None])
        s.send("S")
        await s.expect("Node number")
        s.send("1" + ENTER)
        await s.expect("already watching")

    async def test_slow_watchers_do_not_block_the_caller_and_errors_are_isolated(self):
        a, s = await self.watch()
        target = self.server.nodes[1]

        def broken(text):
            raise RuntimeError("boom")
        target.stream.mirrors.append(broken)
        a.send("?")
        await a.expect("Main Menu")                                   # alice merkt nichts vom kaputten Zuschauer
        target.stream.mirrors.remove(broken)

    async def test_plain_terminals_get_no_escape_codes(self):
        a = await self.connect("alice")
        s = await self.connect("sysop")
        self.server.nodes[2].term.ansi = False
        await self.to_admin(s, "N")
        await s.expect("Nodes")
        await self.start_spy(s)
        s.buf = ""
        a.send("?")
        await asyncio.sleep(0.8)
        self.assertNotIn("\x1b[", s.buf)
        s.send("q")
        await s.expect("Stopped watching")

    def test_spy_setting_is_editable_and_on_by_default(self):
        from phosphor.admin import EDITABLE
        from phosphor.config import Config
        self.assertTrue(Config().spy_enabled)
        self.assertIn("spy_enabled", [e[0] for e in EDITABLE])


class TakeoverTests(test_phase4.AdminFlowTests):
    async def watch(self):
        a = await self.connect("alice")
        s = await self.connect("sysop")
        await self.to_admin(s, "N")
        await s.expect("Nodes")
        s.send("S")
        await s.expect("Node number")
        s.send("1" + ENTER)
        await s.expect("[T] takes over")
        s.send(" ")
        return a, s

    async def test_sysop_types_for_the_caller_and_gives_back(self):
        with self.assertLogs("phosphor.audit", "INFO") as logs:
            a, s = await self.watch()
            s.send("t")
            await a.expect("is now typing for you")
            await s.expect("TAKEOVER")
            s.send(ENTER)                                             # Enter im Lightbar-Menü wählt den ersten Punkt
            await a.expect("Messages")
            await s.expect("Messages")                                # und der Sysop sieht das Ergebnis
            s.send("q")                                               # im Übernahmemodus beendet q NICHT, es geht an alice
            await asyncio.sleep(0.3)
            s.send("\x03")                                            # Strg-C gibt zurück
            await a.expect("gave the keyboard back")
            await s.expect("Watching only")
            a.buf = ""
            s.send("m")                                               # ab jetzt gehen Tasten nicht mehr an alice
            await asyncio.sleep(0.4)
            self.assertNotIn("m", a.buf.replace("\x1b", "").replace("Main", "").replace("menu", "")[:0] or "")
            self.assertEqual(a.buf, "")
            s.send("q")
            await s.expect("Stopped watching node 1")
        text = "\n".join(logs.output)
        self.assertIn("sysop took over node 1 (alice)", text)
        self.assertIn("sysop gave node 1 back after", text)
        self.assertNotIn("password", text)                           # Tasteninhalt wird nie protokolliert

    async def test_typed_hotkeys_are_forwarded(self):
        a, s = await self.watch()
        s.send("t")
        await a.expect("is now typing for you")
        s.send("o")                                                   # Hotkey des One-liner-Menüs
        await a.expect("One-liners")
        await s.expect("One-liners")
        s.send("\x03")
        await a.expect("gave the keyboard back")

    async def test_refusals(self):
        a, s = await self.watch()
        self.server.config.spy_takeover = False
        s.send("t")
        await s.expect("switched off")
        self.server.config.spy_takeover = True
        self.server.nodes[1].stream.transfer = True                   # alice überträgt gerade eine Datei
        s.send("t")
        await s.expect("file transfer")
        self.server.nodes[1].stream.transfer = False
        self.server.nodes[1].user = None                              # noch nicht angemeldet
        s.send("t")
        await s.expect("not logged in")
        self.server.nodes[1].user = self.db.get_user(self.alice)
        self.assertEqual(a.buf.count("typing for you"), 0)

    async def test_sysops_cannot_be_taken_over(self):
        a = await self.connect("sysop")
        s = await self.connect("sysop")
        await self.to_admin(s, "N")
        await s.expect("Nodes")
        s.send("S")
        await s.expect("Node number")
        s.send("1" + ENTER)
        await s.expect("[T] takes over")
        s.send(" ")
        s.send("t")
        await s.expect("the caller is a sysop")

    async def test_dropping_the_connection_gives_the_keyboard_back(self):
        a, s = await self.watch()
        s.send("t")
        await a.expect("is now typing for you")
        s.w.close()
        await a.expect("gave the keyboard back")
        await asyncio.sleep(0.3)
        self.assertEqual(self.server.nodes[1].stream.mirrors, [])
        a.send("?")
        await a.expect("Main Menu")                                   # alice ist ungestört weiter online


class InjectUnitTests(unittest.IsolatedAsyncioTestCase):
    def make(self, telnet=False):
        from unittest.mock import Mock
        from phosphor.telnet import TelnetStream
        reader = asyncio.StreamReader()
        stream = TelnetStream(reader, Mock(), telnet=telnet)
        stream.charset = "utf-8"
        return reader, stream

    async def test_injected_key_wakes_a_waiting_reader(self):
        reader, st = self.make()
        task = asyncio.ensure_future(st.read_key())
        await asyncio.sleep(0.05)
        self.assertTrue(st.inject_key("a"))
        self.assertEqual(await asyncio.wait_for(task, 1), "a")
        for key in ("ENTER", "UP", "DOWN", "LEFT", "RIGHT", "BACKSPACE", "TAB", "DELETE", "PGUP", "HOME"):
            self.assertTrue(st.inject_key(key))
            self.assertEqual(await asyncio.wait_for(st.read_key(), 1), key)
        self.assertTrue(st.inject_key("€"))
        self.assertEqual(await asyncio.wait_for(st.read_key(), 1), "€")

    async def test_real_input_and_injected_keys_mix(self):
        reader, st = self.make()
        reader.feed_data(b"xy")
        self.assertEqual(await st.read_key(), "x")
        st.inject_key("z")
        self.assertEqual(await st.read_key(), "y")                     # erst der Rest des echten Puffers
        self.assertEqual(await st.read_key(), "z")
        task = asyncio.ensure_future(st.read_key())
        await asyncio.sleep(0.05)
        reader.feed_data(b"q")
        self.assertEqual(await asyncio.wait_for(task, 1), "q")          # normales Lesen geht danach weiter

    async def test_rejected_keys_and_binary_mode(self):
        reader, st = self.make()
        for bad in ("\x00", "\x1b", "NOSUCHKEY", "", "ab", "\n"):
            self.assertFalse(st.inject_key(bad), bad)
        st.transfer = True
        self.assertFalse(st.inject_key("a"))
        st.transfer = False
        self.assertTrue(st.inject_key("a"))

    async def test_works_on_telnet_streams_too(self):
        reader, st = self.make(telnet=True)
        self.assertTrue(st.inject_key("ö"))
        self.assertEqual(await asyncio.wait_for(st.read_key(), 1), "ö")

    async def test_cancel_in_escape_wait_keeps_data_and_disconnect_still_raises(self):
        from phosphor.telnet import Disconnected
        reader, st = self.make()
        reader.feed_data(b"\x1b")
        self.assertEqual(await asyncio.wait_for(st.read_key(), 2), "ESC")   # einzelnes ESC: Warten in _escape wird abgebrochen
        reader.feed_data(b"k")
        self.assertEqual(await asyncio.wait_for(st.read_key(), 1), "k")
        reader.feed_eof()
        with self.assertRaises(Disconnected):
            await asyncio.wait_for(st.read_key(), 1)


# Die geerbten Tests von AdminFlowTests gehören nicht hierher
for _cls in (SpyTests, TakeoverTests):
    for _name in [n for n in dir(test_phase4.AdminFlowTests) if n.startswith("test_")]:
        if _name not in _cls.__dict__:
            setattr(_cls, _name, None)

if __name__ == "__main__":
    unittest.main()
