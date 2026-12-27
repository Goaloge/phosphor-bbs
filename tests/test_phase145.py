"""0.99.0: RLogin-Doors (Weiterreichen an einen anderen Server, wahlweise durch einen SSH-Tunnel)."""
import asyncio
import tempfile
import time
import unittest
from pathlib import Path

from phosphor import rlogin
from phosphor.doors import door_problem

try:
    import asyncssh
except ImportError:
    asyncssh = None


class Stream:
    def __init__(self):
        self.out, self.typed = b"", [b"abc\r"]

    async def write_raw(self, data):
        self.out += data

    async def read_raw_some(self, n, timeout):
        if self.typed and b"hallo" in self.out:
            return self.typed.pop()
        await asyncio.sleep(0.02)
        return b""

    async def purge_raw(self):
        pass


class Session:
    def __init__(self, base):
        self.stream, self.node, self.activity = Stream(), 1, "menu"
        self.user = {"id": 7, "handle": "Max Muster"}
        self.log = []
        self.server = type("S", (), {"base_dir": base, "audit": lambda _s, t: self.log.append(t)})()


class RLoginTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.got = []

    async def game(self):
        async def handle(reader, writer):
            self.got = [await reader.readuntil(b"\0") for _ in range(4)]
            writer.write(b"\0hallo \xdb")
            self.got.append(await reader.readexactly(4))
            writer.close()
        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1]

    async def play(self, door):
        s = Session(self.base)
        code = await asyncio.wait_for(rlogin.run(s, door, time.time() + 20, lambda b: b, lambda _s: False), 30)
        return s, code

    async def test_handshake_and_both_directions(self):
        port = await self.game()
        s, code = await self.play({"key": "P", "rlogin_host": "127.0.0.1", "rlogin_port": port, "rlogin_tag": "[xy]",
                                   "rlogin_code": "bordello"})
        password = rlogin.user_password(self.base, 7)
        self.assertEqual(self.got, [b"\0", password.encode() + b"\0", b"[xy]Max Muster\0", b"bordello\0", b"abc\r"])
        self.assertEqual((code, s.stream.out, s.activity), (0, b"hallo \xdb", "menu"))
        self.assertIn("door P started", s.log[0])
        self.assertNotEqual(password, rlogin.user_password(self.base, 8))

    async def test_unreachable_server_does_not_raise(self):
        s, code = await self.play({"key": "P", "rlogin_host": "127.0.0.1", "rlogin_port": 1})
        self.assertEqual((code, s.log), (-1, []))

    @unittest.skipUnless(asyncssh, "asyncssh fehlt")
    async def test_ssh_tunnel_pins_the_host_key(self):
        port = await self.game()

        class Server(asyncssh.SSHServer):
            def password_auth_supported(self):
                return True

            def validate_password(self, user, password):
                return (user, password) == ("u", "p")

            def connection_requested(self, host, dport, orig_host, orig_port):
                return True

        async def start(p=0):
            srv = await asyncssh.create_server(Server, "127.0.0.1", p, server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")])
            return srv, srv.sockets[0].getsockname()[1]

        srv, ssh_port = await start()
        door = {"key": "P", "rlogin_host": "127.0.0.1", "rlogin_port": port, "ssh_host": "127.0.0.1", "ssh_port": ssh_port,
                "ssh_user": "u", "ssh_password": "p"}
        s, code = await self.play(door)
        self.assertEqual((code, s.stream.out), (0, b"hallo \xdb"))
        srv.close()
        await srv.wait_closed()
        srv, _ = await start(ssh_port)                  # gleiche Adresse, anderer Schlüssel
        self.addCleanup(srv.close)
        s, code = await self.play(door)
        self.assertEqual((code, s.log), (-1, []))

    def test_entry_check(self):
        self.assertEqual(door_problem({"type": "rlogin", "rlogin_host": "x"}), "")
        self.assertIn("rlogin_host", door_problem({"type": "rlogin"}))
        self.assertIn("ssh_password", door_problem({"type": "rlogin", "rlogin_host": "x", "ssh_host": "x", "ssh_user": "u"}))


if __name__ == "__main__":
    unittest.main()
