"""Lokaler Login: einmalige Tickets, Anmeldung ohne Passwort nur von diesem Rechner (Telnet, Web, Konsolenbefehl, GUI-Knopf)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import base64
import dataclasses
import fcntl
import hashlib
import json
import os
import pty
import select
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import test_phase5b
from phosphor import gui, localconsole, localtickets
from phosphor.config import Config
from phosphor.db import Database
from phosphor.telnet import DO, DONT, IAC, SB, SE, WILL, WONT
from test_phase5a import Base, ENTER
from test_phase5b import WebBase
from test_phosphor import Client

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach


# Die GUI sucht den Web-Port ab 8080. Läuft die Testsuite mehrfach gleichzeitig (tools/test_all.sh), würden sich die Läufe
# denselben Port holen. Darum bekommt jeder Lauf einen eigenen Bereich (nach Prozessnummer).
_real_free_port = gui.free_port
_BASE = 20000 + (os.getpid() % 400) * 40


def _own_free_port(host, start=8080, end=8099):
    return _real_free_port(host, _BASE, _BASE + 39)


gui.free_port = _own_free_port

# --- Tickets ------------------------------------------------------------------------------------
class TicketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_ticket_works_exactly_once(self):
        t = localtickets.create(self.base, 7)
        self.assertTrue(localtickets.pending(self.base))
        self.assertEqual(localtickets.consume(self.base, t), 7)
        self.assertIsNone(localtickets.consume(self.base, t))
        self.assertFalse(localtickets.pending(self.base))

    def test_expiry(self):
        t = localtickets.create(self.base, 7, now=1000)
        self.assertIsNone(localtickets.consume(self.base, t, now=1000 + localtickets.TTL + 1))
        t = localtickets.create(self.base, 7, now=1000)
        self.assertEqual(localtickets.consume(self.base, t, now=1000 + localtickets.TTL - 1), 7)

    def test_expired_files_are_swept_when_creating(self):
        old = localtickets.create(self.base, 1, now=1000)
        localtickets.create(self.base, 2)                                    # räumt das alte weg
        self.assertIsNone(localtickets.consume(self.base, old))
        self.assertEqual(len(list(localtickets.folder(self.base).glob("*.json"))), 1)

    def test_garbage_is_rejected(self):
        localtickets.create(self.base, 7)
        for bad in ("", "x", "a" * 10, "../../etc/passwd", "a" * 100, "ticket with spaces 1234567890", None, 123, b"x" * 30):
            self.assertIsNone(localtickets.consume(self.base, bad), repr(bad))
        self.assertTrue(localtickets.pending(self.base))                      # das echte Ticket ist unberührt

    def test_stored_only_as_hash_with_private_permissions(self):
        t = localtickets.create(self.base, 7)
        files = list(localtickets.folder(self.base).iterdir())
        self.assertEqual(len(files), 1)
        self.assertNotIn(t, files[0].name)
        self.assertNotIn(t, files[0].read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(localtickets.folder(self.base).stat().st_mode), 0o700)

    def test_tickets_are_unique_and_long(self):
        tokens = {localtickets.create(self.base, 1) for _ in range(10)}
        self.assertEqual(len(tokens), 10)
        self.assertTrue(all(len(t) >= 30 for t in tokens))

    def test_only_one_of_many_simultaneous_attempts_wins(self):
        t = localtickets.create(self.base, 7)
        wins, lock = [], threading.Lock()

        def attempt():
            r = localtickets.consume(self.base, t)
            with lock:
                wins.append(r)

        threads = [threading.Thread(target=attempt) for _ in range(12)]
        [x.start() for x in threads]
        [x.join() for x in threads]
        self.assertEqual(sorted(w for w in wins if w is not None), [7])

    def test_open_tickets_are_limited(self):
        for _ in range(localtickets.MAX_PENDING):
            localtickets.create(self.base, 1)
        with self.assertRaises(RuntimeError):
            localtickets.create(self.base, 1)

    def test_loopback(self):
        for ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(localtickets.is_loopback(ip), ip)
        for ip in ("10.0.0.5", "192.168.1.2", "::ffff:10.0.0.1", "?", "", "8.8.8.8"):
            self.assertFalse(localtickets.is_loopback(ip), ip)

    def test_pick_user(self):
        db = Database(self.base / "t.db")
        try:
            cfg = Config(sysop_name="Chef")
            self.assertIsNone(localtickets.pick_user(db, cfg))
            db.create_user("low", "h", level=10)
            self.assertIsNone(localtickets.pick_user(db, cfg))                            # kein Sysop da
            boss = db.create_user("Boss", "h", level=255)
            self.assertEqual(localtickets.pick_user(db, cfg)["handle"], "Boss")           # erster Sysop
            chef = db.create_user("Chef", "h", level=255)
            self.assertEqual(localtickets.pick_user(db, cfg)["handle"], "Chef")           # der in den Einstellungen genannte
            db.update_user(chef, locked=1)
            self.assertEqual(localtickets.pick_user(db, cfg)["handle"], "Boss")           # gesperrt zählt nicht
            self.assertEqual(localtickets.pick_user(db, cfg, "low")["handle"], "low")     # ausdrücklich genannt
            self.assertIsNone(localtickets.pick_user(db, cfg, "gibtsnicht"))
            self.assertIsNone(localtickets.pick_user(db, cfg, "Chef"))
            db.update_user(boss, pw_hash="!")                                             # Systemkonto (Netzwerk)
            self.assertIsNone(localtickets.pick_user(db, cfg, "Boss"))
        finally:
            db.close()


# --- Telnet -------------------------------------------------------------------------------------
class TelnetLocalTests(Base):
    async def connect(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        return Client(r, w), w

    def ticket(self, uid=None, **kw):
        return localtickets.create(self.base, uid or self.sysop, **kw)

    async def test_valid_ticket_logs_in_without_questions(self):
        ticket = self.ticket()                                                  # vor dem Verbinden, wie die echte Konsole
        c, w = await self.connect()
        w.write(localconsole.ticket_line(ticket, "ascii"))
        await c.expect("press any key")
        self.assertNotIn("Handle", c.buf)
        self.assertNotIn("Language", c.buf)                                    # keine Sprachfrage
        self.assertNotIn("Terminal type", c.buf)
        node = self.server.nodes[1]
        self.assertEqual((node.user["handle"], node.via, node.secure, node.local), ("sysop", "local", True, True))
        c.send(" ")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        self.assertFalse(localtickets.pending(self.base))

    async def test_second_use_of_the_same_ticket_gets_the_normal_login(self):
        t = self.ticket()
        c, w = await self.connect()
        w.write(localconsole.ticket_line(t, "ascii"))
        await c.expect("press any key")
        c2, w2 = await self.connect()
        w2.write(localconsole.ticket_line(t, "ascii"))
        await c2.expect("Language")                                            # normaler Ablauf, kein Zugang
        self.assertIsNone(self.server.nodes[2].user)

    async def test_expired_unknown_and_garbled_tickets_are_ignored(self):
        old = self.ticket(now=time.time() - 3600)
        fresh = self.ticket()
        for line in (localconsole.ticket_line(old, "ascii"), localconsole.ticket_line("x" * 30, "ascii"),
                     bytes([IAC, SB, 157]) + b"nur-text" + bytes([IAC, SE])):
            c, w = await self.connect()
            w.write(line)
            await c.expect("Language")
            w.close()
        self.assertTrue(localtickets.pending(self.base))                       # das gültige Ticket blieb liegen
        self.assertEqual(localtickets.consume(self.base, fresh), self.sysop)

    async def test_no_ticket_on_disk_means_no_delay(self):
        start = time.monotonic()
        c, w = await self.connect()
        await c.expect("Language")
        self.assertLess(time.monotonic() - start, 0.6)

    async def test_a_normal_caller_is_not_harmed_while_a_ticket_is_open(self):
        self.ticket()
        c, w = await self.connect()
        await c.expect("Language")                                             # kommt nach höchstens knapp einer Sekunde
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        self.assertEqual(self.server.nodes[1].via, "telnet")
        self.assertTrue(localtickets.pending(self.base))                       # fremdes Ticket nicht angetastet

    async def test_locked_or_system_accounts_are_refused(self):
        self.db.update_user(self.sysop, locked=1)
        t = self.ticket()
        c, w = await self.connect()
        w.write(localconsole.ticket_line(t, "ascii"))
        await c.expect("Language")
        self.assertFalse(localtickets.pending(self.base))                      # eingelöst, aber nicht angenommen

    async def test_other_peers_cannot_use_tickets(self):
        from phosphor import session as session_mod
        t = self.ticket()
        orig = session_mod.localtickets.is_loopback
        session_mod.localtickets.is_loopback = lambda ip: False                # so tun, als käme die Verbindung von außen
        try:
            c, w = await self.connect()
            w.write(localconsole.ticket_line(t, "ascii"))
            await c.expect("Language")
        finally:
            session_mod.localtickets.is_loopback = orig
        self.assertTrue(localtickets.pending(self.base))                       # nicht einmal eingelöst
        self.assertEqual(localtickets.consume(self.base, t), self.sysop)

    async def test_switch_in_the_settings_turns_it_off(self):
        t = self.ticket()
        self.server.config.local_login = False
        c, w = await self.connect()
        w.write(localconsole.ticket_line(t, "ascii"))
        await c.expect("Language")
        self.assertTrue(localtickets.pending(self.base))

    async def test_the_accounts_language_is_used(self):
        self.db.update_user(self.sysop, lang="de")
        ticket = self.ticket()                                                  # vor dem Verbinden, wie die echte Konsole
        c, w = await self.connect()
        w.write(localconsole.ticket_line(ticket, "ascii"))
        await c.expect("Taste")                                                # „Weiter mit beliebiger Taste“ o. ä.
        self.assertEqual(self.server.nodes[1].lang, "de")

    async def test_terminal_mode_comes_from_the_client(self):
        for mode, ansi in (("utf8", True), ("cp437", True), ("ascii", False)):
            ticket = self.ticket()                                             # vor dem Verbinden, wie die echte Konsole
            c, w = await self.connect()
            w.write(localconsole.ticket_line(ticket, mode))
            await c.expect("press any key")
            node = self.server.nodes[max(self.server.nodes)]
            self.assertEqual(node.term.ansi, ansi, mode)
            w.close()
            await asyncio.sleep(0.1)

    async def test_an_unknown_terminal_mode_asks_like_a_normal_caller(self):
        ticket = self.ticket()                                                  # vor dem Verbinden, wie die echte Konsole
        c, w = await self.connect()
        w.write(localconsole.ticket_line(ticket, "quatsch"))
        await c.expect("Choose")                                               # Terminalfrage wie sonst; der Login selbst gilt trotzdem
        c.send("3")
        await c.expect("press any key")
        self.assertEqual(self.server.nodes[1].user["handle"], "sysop")

    async def test_normal_telnet_negotiation_still_works_with_a_ticket(self):
        ticket = self.ticket()                                                  # vor dem Verbinden, wie die echte Konsole
        c, w = await self.connect()
        w.write(bytes([IAC, WILL, 31, IAC, SB, 31, 0, 100, 0, 30, IAC, SE]))   # Fenstergröße 100x30 vor dem Ticket
        w.write(localconsole.ticket_line(ticket, "ascii"))
        await c.expect("press any key")
        node = self.server.nodes[1]
        self.assertEqual((node.stream.width, node.stream.height), (100, 30))


# --- Konsolen-Client ----------------------------------------------------------------------------
class ClientHelperTests(unittest.TestCase):
    def test_ticket_line(self):
        self.assertEqual(localconsole.ticket_line("abc", "utf8"), bytes([IAC, SB, 157]) + b"abc|utf8" + bytes([IAC, SE]))

    def test_charset_mode(self):
        for enc, mode in (("utf-8", "utf8"), ("UTF8", "utf8"), ("cp437", "cp437"), ("IBM437", "cp437"), ("ascii", "ascii"),
                          ("latin-1", "ascii"), (None, "ascii"), ("", "ascii")):
            self.assertEqual(localconsole.charset_mode(enc), mode, enc)

    def test_input_escaping(self):
        self.assertEqual(localconsole.escape_input(b"a\xffb\r"), b"a\xff\xffb\r\x00")
        self.assertEqual(localconsole.escape_input(b"\x1b[A"), b"\x1b[A")

    def test_naws(self):
        self.assertEqual(localconsole.naws(80, 24), bytes([IAC, SB, 31, 0, 80, 0, 24, IAC, SE]))
        self.assertEqual(localconsole.naws(255, 24), bytes([IAC, SB, 31, 0, 255, 255, 0, 24, IAC, SE]))   # 0xFF wird verdoppelt

    def test_filter_answers_the_servers_options(self):
        f = localconsole.Filter(lambda: (100, 30))
        shown = f.feed(bytes([IAC, DO, 31, IAC, DO, 24, IAC, DO, 99, IAC, WILL, 1, IAC, WILL, 3, IAC, WILL, 50]) + b"Hi")
        self.assertEqual(shown, b"Hi")
        reply = f.take()
        self.assertIn(bytes([IAC, WILL, 31]) + localconsole.naws(100, 30), reply)
        self.assertIn(bytes([IAC, WILL, 24]), reply)
        self.assertIn(bytes([IAC, WONT, 99]), reply)                            # Unbekanntes ablehnen
        self.assertIn(bytes([IAC, DO, 1]), reply)
        self.assertIn(bytes([IAC, DO, 3]), reply)
        self.assertIn(bytes([IAC, DONT, 50]), reply)
        self.assertEqual(f.take(), b"")                                         # nichts doppelt

    def test_filter_answers_terminal_type_requests(self):
        f = localconsole.Filter(lambda: (80, 24), term="xterm")
        f.feed(bytes([IAC, SB, 24, 1, IAC, SE]))
        self.assertEqual(f.take(), bytes([IAC, SB, 24, 0]) + b"xterm" + bytes([IAC, SE]))

    def test_filter_handles_split_sequences_and_escaped_ff(self):
        f = localconsole.Filter(lambda: (80, 24))
        raw = b"A" + bytes([IAC, IAC]) + b"B" + bytes([IAC, DO, 31]) + b"C" + bytes([IAC, SB, 24, 1, IAC, SE]) + b"D"
        for cut in range(1, len(raw)):                                          # an jeder Stelle zerschneiden
            g = localconsole.Filter(lambda: (80, 24))
            out = g.feed(raw[:cut]) + g.feed(raw[cut:])
            self.assertEqual(out, b"A\xffBCD", cut)
        self.assertEqual(f.feed(raw), b"A\xffBCD")

    def test_filter_does_not_buffer_forever(self):
        f = localconsole.Filter(lambda: (80, 24))
        f.feed(bytes([IAC, SB, 24]) + b"x" * 700)                               # nie endende Unterverhandlung
        self.assertLess(len(f.buf), 10)
        self.assertEqual(f.feed(b"ok"), b"ok")


class Pty:
    """Startet einen Befehl in einem Pseudo-Terminal und liest, was er anzeigt."""

    def __init__(self, args, cwd, env, size=(100, 30)):
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", size[1], size[0], 0, 0))
        self.p = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave, cwd=cwd, env=env, close_fds=True,
                                  start_new_session=True)
        os.close(slave)
        self.buf = b""

    def _read(self, timeout):
        r, _, _ = select.select([self.master], [], [], timeout)
        if r:
            try:
                data = os.read(self.master, 4096)
            except OSError:
                data = b""
            self.buf += data
            return bool(data)
        return True

    async def expect(self, text, timeout=15):
        loop = asyncio.get_running_loop()
        needle = text.encode()
        end = loop.time() + timeout
        while needle not in self.buf:
            if loop.time() > end:
                raise AssertionError("nicht gesehen: %r in %r" % (text, self.buf[-400:]))
            if not await loop.run_in_executor(None, self._read, 0.2) and self.p.poll() is not None:
                if needle in self.buf:
                    break
                raise AssertionError("Prozess beendet, nicht gesehen: %r in %r" % (text, self.buf[-400:]))
        head, _, self.buf = self.buf.partition(needle)
        return head

    def send(self, data):
        os.write(self.master, data if isinstance(data, bytes) else data.encode())

    async def wait(self, timeout=10):
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while self.p.poll() is None:
            if loop.time() > end:
                self.p.kill()
                raise AssertionError("Prozess endet nicht: %r" % self.buf[-300:])
            await loop.run_in_executor(None, self._read, 0.1)
        return self.p.returncode

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.wait()
        os.close(self.master)


class ConsoleTests(Base):
    def prepare(self):
        pass

    async def asyncSetUp(self):
        await super().asyncSetUp()
        dataclasses.replace(self.server.config, port=self.server.port).save(self.base / "config" / "bbs.json")
        self.procs = []

    async def asyncTearDown(self):
        for p in self.procs:
            p.close()
        await super().asyncTearDown()

    def start(self, *extra, encoding="ascii", cwd=None):
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING=encoding, TERM="xterm")
        p = Pty([sys.executable, "-m", "phosphor", "local", "--dir", str(self.base)] + list(extra), cwd or str(ROOT), env)
        self.procs.append(p)
        return p

    async def test_a_full_session_in_the_terminal(self):
        p = self.start()
        await p.expect("Lokaler Login als sysop")
        await p.expect("press any key")
        p.send(" ")
        await p.expect("Main Menu")
        node = self.server.nodes[1]
        self.assertEqual((node.user["handle"], node.via), ("sysop", "local"))
        self.assertEqual((node.stream.width, node.stream.height), (100, 30))        # Fenstergröße des Terminals
        p.send("P")
        await p.expect("My Profile")
        p.send("Q")
        await p.expect("Main Menu")
        p.send("Q")
        await p.expect("Thanks for calling")
        self.assertEqual(await p.wait(), 0)
        await asyncio.sleep(0.2)
        self.assertEqual(self.server.nodes, {})

    async def test_arrow_keys_and_enter_reach_the_menu(self):
        p = self.start(encoding="utf-8")
        await p.expect("press any key")
        p.send(b" ")
        await p.expect("Main Menu")
        p.send(b"\x1b[B")                                                           # Pfeil nach unten
        p.send(b"\r")                                                               # Enter wählt den markierten Punkt
        await asyncio.sleep(0.8)
        self.assertNotIn(b"Main Menu", p.buf[-200:])                                # ein anderes Menü wurde geöffnet
        self.assertIn(b"\x1b[", p.buf)                                              # UTF-8-Modus: mit Farben

    async def test_ctrl_bracket_disconnects_at_once(self):
        p = self.start()
        await p.expect("press any key")
        p.send(b"\x1d")
        self.assertEqual(await p.wait(), 0)
        for _ in range(30):
            if not self.server.nodes:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(self.server.nodes, {})

    async def test_a_named_account(self):
        p = self.start("--user", "alice")
        await p.expect("Lokaler Login als alice")
        await p.expect("press any key")
        self.assertEqual(self.server.nodes[1].user["handle"], "alice")

    async def test_terminal_is_restored_after_the_session(self):
        p = self.start()
        await p.expect("press any key")
        raw = termios.tcgetattr(p.master)
        self.assertFalse(raw[3] & termios.ECHO)                                    # während der Sitzung: Rohmodus
        p.send(b"\x1d")
        await p.wait()
        cooked = termios.tcgetattr(p.master)
        self.assertTrue(cooked[3] & termios.ECHO)                                   # danach wieder normal

    async def test_refuses_without_running_bbs_config_or_account(self):
        cfg = dataclasses.replace(self.server.config, port=1)                       # hier lauscht niemand
        cfg.save(self.base / "config" / "bbs.json")
        p = self.start()
        await p.expect("nicht auf Port 1")
        self.assertEqual(await p.wait(), 1)
        dataclasses.replace(self.server.config, port=self.server.port, local_login=False).save(self.base / "config" / "bbs.json")
        p = self.start()
        await p.expect("abgeschaltet")
        self.assertEqual(await p.wait(), 1)
        dataclasses.replace(self.server.config, port=self.server.port).save(self.base / "config" / "bbs.json")
        p = self.start("--user", "gibtsnicht")
        await p.expect("Kein passendes Konto")
        self.assertEqual(await p.wait(), 1)
        os.remove(self.base / "config" / "bbs.json")
        p = self.start()
        await p.expect("Keine Konfiguration")
        self.assertEqual(await p.wait(), 1)

    async def test_needs_a_terminal(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        r = await asyncio.get_running_loop().run_in_executor(None, lambda: subprocess.run(
            [sys.executable, "-m", "phosphor", "local", "--dir", str(self.base)], cwd=str(ROOT), env=env, capture_output=True,
            text=True, stdin=subprocess.DEVNULL, timeout=20))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Terminalfenster", r.stderr)
        self.assertFalse(localtickets.pending(self.base))                           # kein Ticket ohne Terminal


# --- Web ----------------------------------------------------------------------------------------
class WebLocalTests(WebBase):
    async def open_ws(self, ticket=""):
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        host = "127.0.0.1:%d" % self.port
        key = base64.b64encode(os.urandom(16)).decode()
        path = "/ws" + ("?ticket=" + ticket if ticket else "")
        w.write(("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
                 "Sec-WebSocket-Version: 13\r\nOrigin: http://%s\r\n\r\n" % (path, host, key, host)).encode())
        head = await r.readuntil(b"\r\n\r\n")
        self.assertIn("101", head.decode("latin-1").split("\r\n")[0])
        ws = test_phase5b.WS(r, w)
        return ws, Client(ws, ws)

    async def test_ticket_in_the_url_logs_in(self):
        ws, c = await self.open_ws(localtickets.create(self.base, self.sysop))
        await c.expect("press any key")
        self.assertNotIn("Handle", c.buf)
        node = self.server.nodes[1]
        self.assertEqual((node.user["handle"], node.via, node.local), ("sysop", "web", True))      # bleibt als Web-Anruf erkennbar
        c.send(" ")
        await c.expect("Main Menu")
        ws.close()

    async def test_no_ticket_or_a_bad_one_gives_the_normal_login(self):
        for t in ("", "x" * 30, "../../x"):
            ws, c = await self.open_ws(t)
            await c.expect("Language")
            ws.close()

    async def test_a_ticket_works_only_once_on_the_web_too(self):
        t = localtickets.create(self.base, self.sysop)
        ws, c = await self.open_ws(t)
        await c.expect("press any key")
        ws2, c2 = await self.open_ws(t)
        await c2.expect("Language")
        ws.close()
        ws2.close()

    async def test_switch_off_ignores_tickets(self):
        t = localtickets.create(self.base, self.sysop)
        self.server.config.local_login = False
        ws, c = await self.open_ws(t)
        await c.expect("Language")
        self.assertTrue(localtickets.pending(self.base))
        ws.close()

    async def test_page_script_takes_the_ticket_from_the_address_and_removes_it(self):
        js = (ROOT / "phosphor" / "web" / "term.js").read_text(encoding="utf-8")
        self.assertIn("#local=", js)
        self.assertIn("history.replaceState", js)
        self.assertIn("'?ticket=' + localTicket", js)
        i = js.index("'?ticket=' + localTicket")
        self.assertIn("localTicket = ''", js[i:i + 120])                            # nur beim ersten Verbinden


# --- GUI-Knopf ----------------------------------------------------------------------------------
class GuiButtonTests(unittest.TestCase):
    def setUp(self):
        import test_gui
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "inst"
        code, out = gui.run_cli(self.base, ["init", "--dir", str(self.base), "--name", "Testbox", "--sysop", "Chef"],
                                {"PHOSPHOR_SYSOP_PASSWORD": "geheim1234"})
        self.assertEqual(code, 0, out)
        cfg = Config.load(self.base / "config" / "bbs.json")
        cfg.port = test_gui.free_port()
        cfg.host = "127.0.0.1"
        cfg.save(self.base / "config" / "bbs.json")
        self.state = gui.GuiState(self.base, "tok" * 8, 0)
        self.httpd = test_gui.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: None)
        self.state.port = self.httpd.server_address[1]
        self.httpd.RequestHandlerClass = gui.make_handler(self.state)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.state.port

    def tearDown(self):
        self.state.bbs.stop()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def call(self, path, body=None):
        import urllib.error
        import urllib.request
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": "tok" * 8, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_needs_a_running_bbs(self):
        code, data = self.call("/api/local_login", {})
        self.assertEqual(code, 400)
        self.assertIn("läuft nicht", data["error"])

    def test_off_switch_wins(self):
        cfg = Config.load(self.base / "config" / "bbs.json")
        cfg.local_login = False
        cfg.save(self.base / "config" / "bbs.json")
        code, data = self.call("/api/local_login", {})
        self.assertEqual(code, 400)
        self.assertIn("abgeschaltet", data["error"])

    def test_web_terminal_has_to_be_enabled_first_then_the_ticket_works(self):
        self.assertEqual(self.call("/api/start", {})[0], 200)
        code, data = self.call("/api/local_login", {})                                  # ohne Zustimmung nichts ändern
        self.assertEqual((code, data.get("needs_web"), data.get("ok")), (200, True, False))
        self.assertEqual(Config.load(self.base / "config" / "bbs.json").web_port, 0)
        self.assertFalse(localtickets.pending(self.base))
        code, data = self.call("/api/local_login", {"enable_web": True})
        self.assertEqual(code, 200, data)
        self.assertTrue(data["ok"])
        port = Config.load(self.base / "config" / "bbs.json").web_port
        self.assertGreaterEqual(port, 8080)
        self.assertLess(port, 65535)
        self.assertTrue(data["url"].startswith("http://127.0.0.1:%d/terminal#local=" % port))
        self.assertEqual(data["user"], "Chef")
        token = data["url"].split("#local=")[1]
        self.assertNotIn(token, json.dumps(self.state.load_config().__dict__))           # nirgends in der Konfiguration
        # Das Ticket funktioniert wirklich an der laufenden BBS:
        out = asyncio.run(self._ws_login(port, token))
        self.assertIn("press any key", out)
        self.assertNotIn("Handle", out)
        self.assertEqual(asyncio.run(self._ws_login(port, token)).count("Language") > 0, True)      # und nur einmal

    async def _ws_login(self, port, ticket):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        host = "127.0.0.1:%d" % port
        key = base64.b64encode(os.urandom(16)).decode()
        w.write(("GET /ws?ticket=%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
                 "Sec-WebSocket-Version: 13\r\nOrigin: http://%s\r\n\r\n" % (ticket, host, key, host)).encode())
        await r.readuntil(b"\r\n\r\n")
        ws = test_phase5b.WS(r, w)
        got = b""
        try:
            while b"press any key" not in got and b"Language" not in got:
                got += await asyncio.wait_for(ws.read(0), 10)
        finally:
            ws.close()
        return got.decode("utf-8", "replace")

    def test_second_call_with_web_already_on_needs_no_restart(self):
        self.call("/api/start", {})
        self.call("/api/local_login", {"enable_web": True})
        pid = self.state.bbs.status()["pid"]
        code, data = self.call("/api/local_login", {})
        self.assertEqual((code, data["ok"]), (200, True))
        self.assertEqual(self.state.bbs.status()["pid"], pid)                            # kein Neustart

    def test_page_has_the_button(self):
        html = (ROOT / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for needle in ("Lokal anrufen", "/api/local_login", "enable_web: true", "#local="[:0] + "r.url"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
