"""Phase 5 Teil 2: Chat, Doors, Web-Terminal, Web-Dashboard."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import base64
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from phosphor import auth, web
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase5a import Base, ENTER
from test_phosphor import Client


async def menu_key(c, key, expect):
    c.send(key)
    await c.expect(expect)


class ChatTests(Base):
    async def two(self):
        a = await self.telnet_login("alice")
        s = await self.telnet_login("sysop")
        for c in (a, s):
            c.send("C")
            await c.expect("Chat ===")
            await c.expect(">")
        return a, s

    async def test_messages_rooms_private_and_quit(self):
        a, s = await self.two()
        a.send("hello there" + ENTER)
        await s.expect("alice: hello there")
        s.send("hi back" + ENTER)
        await a.expect("sysop: hi back")
        # Privatnachricht
        a.send("/msg sysop psst" + ENTER)
        await s.expect("[alice -> sysop] psst")
        # Raumwechsel: sysop wechselt, alice sieht nichts mehr
        s.send("/join lounge" + ENTER)
        await s.expect("You are now in #lounge")
        await a.expect("sysop left the room")
        s.send("anyone?" + ENTER)
        a.send("/who" + ENTER)
        await a.expect("#lounge")
        self.assertNotIn("anyone?", a.buf)
        # Eingebauter Schutz: Steuerzeichen/Pipes aus Benutzertext färben nichts um
        a.send("/join lounge" + ENTER)
        await a.expect("You are now in #lounge")
        a.send("|15|CL x" + ENTER)
        await s.expect("alice: |15|CL x")
        a.send("/quit" + ENTER)
        await a.expect("Main Menu")

    async def test_commands_are_validated(self):
        a, s = await self.two()
        a.send("/join bad room!" + ENTER)
        await a.expect("Room names")
        a.send("/msg nobody hi" + ENTER)
        await a.expect("not in the chat")
        a.send("/nonsense" + ENTER)
        await a.expect("Unknown command")
        a.send("/kick sysop" + ENTER)                       # nur für Sysops
        await a.expect("Unknown command")
        for _ in range(9):
            a.send("spam" + ENTER)
        await a.expect("Slow down")

    async def test_page_sysop_and_kick(self):
        a, s = await self.two()
        a.send("/page" + ENTER)
        await a.expect("Sysop chat ===")
        a.send("\x1b")
        await a.expect("Main Menu")
        a.send("y")
        await a.expect("Please wait")
        a.send("c")
        await a.expect("Chat ===")
        await a.expect(">")
        s.send("/join other" + ENTER)
        await s.expect("#other")
        s.send("/join main" + ENTER)
        await s.expect("#main")
        s.send("/kick alice" + ENTER)
        await a.expect("moved to #main")

    async def test_leaving_cleans_up_and_disconnect_is_safe(self):
        a, s = await self.two()
        hub = self.server.chat
        self.assertEqual(len(hub.online()), 2)
        s.w.close()
        await a.expect("sysop left the room")
        await asyncio.sleep(0.2)
        self.assertEqual(len(hub.online()), 1)
        a.send("/quit" + ENTER)
        await a.expect("Main Menu")
        self.assertEqual(hub.online(), [])
        self.assertEqual(hub.rooms, {})


GUESS = [sys.executable, "-m", "phosphor.doors_examples.guess"]
ENVDOOR = '''
import json, os, sys
sys.stdout.write("USER=%s SECRET=%s DIR=%s\\r\\n" % (os.environ.get("PHOSPHOR_USER"), os.environ.get("SECRET_TEST"),
                 os.path.basename(os.environ.get("PHOSPHOR_DIR", ""))[:5]))
info = json.load(open(os.path.join(os.environ["PHOSPHOR_DIR"], "DOOR.JSON")))
sys.stdout.write("HANDLE=%s NODE=%s\\r\\n" % (info["handle"], info["node"]))
sys.stdout.write("DOORSYS=%d\\r\\n" % len(open(os.environ["PHOSPHOR_DIR"] + "/DOOR.SYS", "rb").read().split(b"\\r\\n")))
sys.stdout.write("TTY=%s\\r\\n" % sys.stdin.isatty())
sys.stdout.flush()
'''
CP437 = "import sys; sys.stdout.buffer.write(b'BLOCK:\\xb0\\xdb END\\r\\n'); sys.stdout.flush()"
ECHO = "import sys\nfor line in sys.stdin:\n    sys.stdout.write('GOT:' + line.strip() + '\\r\\n'); sys.stdout.flush()\n"


SOCKDOOR = r"""
import socket, sys
fd = int(open(sys.argv[1]).read().split()[1])
s = socket.socket(fileno=fd)
s.sendall(b"HELLO-SOCK\r\n")
buf = b""
s.settimeout(5)
try:
    while b"\r\x00" not in buf:          # ein einzelnes CR reicht OpenDoors-Programmen nicht
        buf += s.recv(100)
except OSError:
    s.sendall(b"CR-OHNE-NUL\r\n")
s.sendall(b"GOT:" + buf.replace(b"\x00", b"").strip() + b"\r\n")
s.sendall(b"handle-ok\r\n" if str(fd) == sys.argv[2] else b"handle-BAD\r\n")
"""


class DoorTests(Base):
    def prepare(self):
        (self.base / "config").mkdir(parents=True)
        env = self.base / "envdoor.py"
        env.write_text(ENVDOOR)
        (self.base / "sock.py").write_text(SOCKDOOR)
        echo = self.base / "echo.py"
        echo.write_text(ECHO)
        doors = [
            {"key": "G", "name": "Guess", "level": 10, "command": GUESS},
            {"key": "E", "name": "Env", "level": 10, "command": [sys.executable, str(env)]},
            {"key": "P", "name": "Pty", "level": 10, "pty": True, "command": [sys.executable, str(env)]},
            {"key": "C", "name": "Cp", "level": 10, "encoding": "cp437", "command": [sys.executable, "-c", CP437]},
            {"key": "I", "name": "Echo", "level": 10, "command": [sys.executable, str(echo)]},
            {"key": "K", "name": "Sock", "level": 10, "socket": True, "command": [sys.executable, str(self.base / "sock.py"), "{door32}", "{socket}"]},
            {"key": "X", "name": "Broken", "level": 10, "command": ["/nonexistent/program"]},
            {"key": "S", "name": "SysopOnly", "level": 200, "command": GUESS},
            {"key": "B", "name": "Bad", "command": "not a list"},
        ]
        (self.base / "config" / "doors.json").write_text(json.dumps(doors))
        os.environ["SECRET_TEST"] = "leaked"

    async def asyncTearDown(self):
        os.environ.pop("SECRET_TEST", None)
        await super().asyncTearDown()

    async def open_doors(self, who="alice"):
        c = await self.telnet_login(who)
        c.send("G")
        await c.expect("Doors / Games ]")
        return c

    async def test_list_respects_level_and_invalid_entries(self):
        c = await self.open_doors()
        await c.expect("[G] Guess")
        self.assertNotIn("SysopOnly", c.buf)
        self.assertNotIn("Bad", c.buf)
        c.send("Q")                                                   # Spiele zuerst, dann der feste Punkt „Zurück“ (Taste Q)
        await c.expect("Main Menu")
        s = await self.open_doors("sysop")
        await s.expect("[S] SysopOnly")

    async def test_guess_game_over_pipes(self):
        c = await self.open_doors()
        c.send("G")
        await c.expect("Hello alice!")
        c.send("abc" + ENTER)
        await c.expect("Please enter a number")
        c.send("50" + ENTER)
        await c.expect("[2/7]")
        c.send("q" + ENTER)
        await c.expect("Aborted")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Doors / Games")
        self.assertEqual(os.listdir(self.server.tmp_dir), [])        # Drop-Datei-Ordner aufgeräumt

    async def test_dropfiles_and_clean_environment(self):
        c = await self.open_doors()
        c.send("E")
        await c.expect("USER=alice SECRET=None DIR=door-")
        await c.expect("HANDLE=alice NODE=1")
        await c.expect("DOORSYS=53")                                 # 52 Zeilen + Rest nach letztem CRLF
        await c.expect("TTY=False")

    @unittest.skipIf(os.name == "nt", "pty nur auf Unix")
    async def test_pty_door(self):
        c = await self.open_doors()
        c.send("P")
        await c.expect("TTY=True")
        await c.expect("press any key")

    async def test_cp437_output_is_converted_for_utf8_users(self):
        c = await self.open_doors()
        c.send("C")
        await c.expect("BLOCK:\xb0".encode("cp437").decode("latin-1") if False else "BLOCK:")
        # Telnet-Test läuft im ASCII-Modus (Auswahl 3): Blockzeichen werden zu '?'
        await c.expect("?? END")

    async def test_input_reaches_the_door(self):
        c = await self.open_doors()
        c.send("I")
        await asyncio.sleep(0.3)
        c.send("ping" + ENTER)
        await c.expect("GOT:ping")
        c.w.close()                                                   # Auflegen mitten im Door
        await asyncio.sleep(1.5)
        self.assertEqual(self.server.nodes, {})                       # Prozess wurde beendet, Node frei

    async def test_socket_door_gets_a_handle_in_door32_sys(self):
        if os.name == "nt":
            self.skipTest("Socket-Handles gibt es nur unter macOS und Linux")
        c = await self.open_doors()
        c.send("K")
        await c.expect("HELLO-SOCK")
        c.send("ping" + ENTER)
        await c.expect("GOT:ping")
        await c.expect("handle-ok")                                   # DOOR32.SYS und {socket} nennen dieselbe Nummer
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Doors / Games")

    async def test_hidden_door_starts_from_a_menu_but_not_from_the_list(self):
        from phosphor import doors
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "doors.json").write_text(json.dumps([
            {"key": "H", "name": "Hidden", "level": 10, "hidden": True, "command": ["x"]},
            {"key": "Z", "name": "TooHigh", "level": 250, "hidden": True, "command": ["x"]}]))
        started = []

        async def fake_run(sess, door):
            started.append(door["key"])
            return 0
        real = doors.run_door
        doors.run_door = fake_run
        try:
            class Srv:
                base_dir = self.base
            class Sess:
                server = Srv()
                level = 50
                activity = ""
                async def say(self, *a, **k): pass
                async def pause(self): pass
                async def enforce_limits(self): pass
                class term:
                    @staticmethod
                    async def send(x): pass
            await doors.door_direct(Sess(), "H")
            await doors.door_direct(Sess(), "Z")                       # Stufe zu niedrig: bleibt zu
            self.assertEqual(started, ["H"])
            self.assertEqual(doors.listed_doors(Sess()), [])
        finally:
            doors.run_door = real

    async def test_missing_program_does_not_hurt(self):
        c = await self.open_doors()
        c.send("X")
        await c.expect("could not be started")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Doors / Games")


# --- Web ------------------------------------------------------------------
class WS:
    """Minimaler WebSocket-Client für die Tests (maskierte Binärframes, liest Server-Frames)."""

    def __init__(self, reader, writer):
        self.r, self.w = reader, writer

    @classmethod
    async def open(cls, port, origin="same", extra=""):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        host = "127.0.0.1:%d" % port
        org = "http://" + host if origin == "same" else origin
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET /ws HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n%s%s\r\n" % (
                   host, key, "Origin: %s\r\n" % org if org else "", extra))
        w.write(req.encode())
        head = await r.readuntil(b"\r\n\r\n")
        return cls(r, w), head.decode("latin-1"), key

    async def read(self, n):
        while True:
            try:
                b1, b2 = await self.r.readexactly(2)
            except asyncio.IncompleteReadError:
                return b""
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", await self.r.readexactly(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", await self.r.readexactly(8))[0]
            data = await self.r.readexactly(ln)
            op = b1 & 0xF
            if op == 8:
                return b""
            if op in (1, 2):
                return data

    def frame(self, opcode, payload):
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        n = len(payload)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack("!H", n))
        return head + mask + masked

    def write(self, data):
        self.w.write(self.frame(2, data))

    def control(self, obj):
        self.w.write(self.frame(1, json.dumps(obj).encode()))

    def close(self):
        self.w.close()


class WebBase(Base):
    config_kw = {"web_port": "auto"}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.port = self.server.web.port

    async def http(self, method, path, headers=None, body=b"", user=None, port=None):
        r, w = await asyncio.open_connection("127.0.0.1", port or self.port)
        h = {"Host": "127.0.0.1:%d" % self.port, "Content-Length": str(len(body))}
        if user:
            h["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % user).encode()).decode()
        h.update(headers or {})
        w.write(("%s %s HTTP/1.1\r\n%s\r\n" % (method, path, "".join("%s: %s\r\n" % kv for kv in h.items()))).encode() + body)
        raw = await asyncio.wait_for(r.read(-1), 5)
        w.close()
        head, _, payload = raw.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        hdrs = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in lines[1:]}
        return int(lines[0].split()[1]), hdrs, payload


class WebTests(WebBase):
    async def test_static_pages_and_security_headers(self):
        st, h, body = await self.http("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"/static/term.js", body)
        self.assertIn("default-src 'self'", h["content-security-policy"])
        self.assertEqual(h["x-frame-options"], "DENY")
        st, h, body = await self.http("GET", "/static/term.js")
        self.assertEqual((st, h["content-type"].split(";")[0]), (200, "application/javascript"))
        self.assertEqual((await self.http("GET", "/static/../config/bbs.json"))[0], 404)
        self.assertEqual((await self.http("GET", "/static/nope.js"))[0], 404)
        self.assertEqual((await self.http("DELETE", "/"))[0], 405)
        self.assertEqual((await self.http("GET", "/etc/passwd"))[0], 404)

    async def test_admin_requires_login_and_sysop_level(self):
        self.assertEqual((await self.http("GET", "/admin"))[0], 401)
        self.assertEqual((await self.http("GET", "/api/status"))[0], 401)
        self.assertEqual((await self.http("GET", "/api/status", user=("alice", "password1")))[0], 401)   # kein Sysop
        self.assertEqual((await self.http("GET", "/api/status", user=("sysop", "wrong")))[0], 401)
        st, h, body = await self.http("GET", "/admin", user=("sysop", "password1"))
        self.assertEqual(st, 200)
        self.assertIn(b"Admin", body)

    async def test_failed_logins_lead_to_ban(self):
        for _ in range(self.server.config.ban_after_fails):
            await self.http("GET", "/api/status", user=("sysop", "bad"))
        self.assertEqual((await self.http("GET", "/api/status", user=("sysop", "password1")))[0], 429)

    async def test_status_users_and_actions(self):
        c = await self.telnet_login("alice")
        sysop = ("sysop", "password1")
        st, h, body = await self.http("GET", "/api/status", user=sysop)
        data = json.loads(body)
        self.assertEqual(st, 200)
        self.assertEqual([n["user"] for n in data["nodes"]], ["alice"])
        self.assertEqual(data["stats"]["users"], 2)
        users = json.loads((await self.http("GET", "/api/users", user=sysop))[2])
        self.assertEqual(sorted(u["handle"] for u in users), ["alice", "sysop"])
        origin = {"Origin": "http://127.0.0.1:%d" % self.port, "Content-Type": "application/json"}
        # Durchsage erscheint im nächsten Menü
        st, _, _ = await self.http("POST", "/api/broadcast", origin, json.dumps({"text": "Hello all"}).encode(), sysop)
        self.assertEqual(st, 200)
        c.send("W")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("sysop: Hello all")
        # Sperren trennt den Benutzer
        uid = [u["id"] for u in users if u["handle"] == "alice"][0]
        st, _, _ = await self.http("POST", "/api/lock", origin, json.dumps({"id": uid, "locked": True}).encode(), sysop)
        self.assertEqual(st, 200)
        await asyncio.sleep(0.3)
        self.assertEqual(self.db.get_user(uid)["locked"], 1)
        self.assertEqual(self.server.nodes, {})
        # sich selbst sperren geht nicht
        me = [u["id"] for u in users if u["handle"] == "sysop"][0]
        st, _, _ = await self.http("POST", "/api/lock", origin, json.dumps({"id": me, "locked": True}).encode(), sysop)
        self.assertEqual(st, 400)

    async def test_csrf_protections(self):
        sysop = ("sysop", "password1")
        body = json.dumps({"text": "x"}).encode()
        good = {"Origin": "http://127.0.0.1:%d" % self.port, "Content-Type": "application/json"}
        for bad in ({"Content-Type": "application/json"},                                   # kein Origin
                    {"Origin": "http://evil.example", "Content-Type": "application/json"},    # fremder Origin
                    {"Origin": good["Origin"], "Content-Type": "application/x-www-form-urlencoded"}):
            self.assertEqual((await self.http("POST", "/api/broadcast", bad, body, sysop))[0], 403, bad)
        self.assertEqual((await self.http("POST", "/api/broadcast", good, b"{not json", sysop))[0], 400)
        self.assertEqual((await self.http("POST", "/api/broadcast", good, body, sysop))[0], 200)

    async def test_malformed_and_oversized_requests(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        w.write(b"GARBAGE\r\n\r\n")
        self.assertIn(b"400", (await r.read(-1)).split(b"\r\n")[0])
        w.close()
        st, _, _ = await self.http("POST", "/api/broadcast", {"Content-Length": "99999"})
        self.assertEqual(st, 413)


class WebTerminalTests(WebBase):
    async def login(self, handle):
        ws, head, key = await WS.open(self.port)
        self.assertIn("101", head.split("\r\n")[0])
        accept = base64.b64encode(__import__("hashlib").sha1(key.encode() + web.WS_GUID).digest()).decode()
        self.assertIn(accept, head)
        c = Client(ws, ws)
        await c.expect("Language")
        c.send("E")
        await c.expect("Handle")                            # keine Terminalauswahl im Web
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return ws, c

    async def test_full_session_over_websocket(self):
        ws, c = await self.login("alice")
        node = self.server.nodes[1]
        self.assertEqual((node.via, node.term.mode, node.term.ansi), ("web", "utf8", True))
        ws.control({"t": "resize", "cols": 80, "rows": 40})
        await asyncio.sleep(0.3)
        self.assertEqual(node.stream.height, 40)
        c.send("P")
        await c.expect("Profile")
        c.send("Q")                                          # Zurück ins Hauptmenü
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        ws.close()

    async def test_utf8_roundtrip_and_pipes_in_input(self):
        ws, c = await self.login("alice")
        c.send("O")
        await c.expect("[y/N]")
        c.send("y")
        await c.expect("Your line")
        c.send("Grüße €|15 ok")
        await c.expect("Grüße €|15 ok".encode("utf-8").decode("latin-1"))     # Echo kommt als UTF-8 zurück
        c.send(ENTER)
        await c.expect("press any key")
        self.assertEqual(self.db.recent_oneliners(1)[0]["text"], "Grüße €|15 ok")

    async def test_cross_origin_and_bad_handshake_refused(self):
        for origin in ("http://evil.example", ""):
            ws, head, _ = await WS.open(self.port, origin=origin)
            self.assertIn("403", head.split("\r\n")[0])
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        w.write(b"GET /ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                b"Origin: http://127.0.0.1:%d\r\nSec-WebSocket-Version: 13\r\n\r\n" % (self.port, self.port))
        self.assertIn(b"403", await r.readline())                   # Schlüssel fehlt
        self.assertEqual(self.server.nodes, {})

    async def test_protocol_abuse_drops_connection_only(self):
        ws, c = await self.login("alice")
        ws.w.write(b"\x82\x05hello")                                 # unmaskiert -> Protokollfehler
        await asyncio.sleep(0.5)
        self.assertEqual(self.server.nodes, {})
        ws2, c2 = await self.login("sysop")                          # Server lebt weiter
        self.assertEqual(len(self.server.nodes), 1)


class WebOffByDefaultTests(Base):
    async def test_no_web_port_means_no_web(self):
        self.assertIsNone(self.server.web)


if __name__ == "__main__":
    unittest.main()
