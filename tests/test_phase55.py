"""Node-Nachrichten."""
import asyncio_quiet  # noqa: F401
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r"


class NodeMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_and_ignore(self):
        with tempfile.TemporaryDirectory() as d:
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False, max_per_ip=5))
            for name in ("alice", "bob"):
                server.db.create_user(name, auth.hash_password("secret1"))
            await server.start()
            writers = []

            async def login(name):
                r, w = await asyncio.open_connection("127.0.0.1", server.port)
                writers.append(w)
                c = Client(r, w)
                for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", name + ENTER), ("Password", "secret1" + ENTER)):
                    await c.expect(wait)
                    c.send(key)
                for _ in range(6):
                    await asyncio.sleep(0.3)
                    c.send(" ")
                await c.expect("Main Menu")
                return c
            try:
                bob = await login("bob")
                alice = await login("alice")
                target = next(s for s in server.nodes.values() if s.user["handle"] == "bob")

                async def write(text):
                    alice.send("N")
                    await alice.expect("Node (Enter")
                    alice.send("%d%s" % (target.node, ENTER))
                    await alice.expect("Message:")
                    alice.send(text + ENTER)

                await write("hello |12bob")
                await alice.expect("Sent.")
                self.assertTrue(any("alice: hello /12bob" in n for n in target.notices), target.notices)
                bob.send("?")
                await bob.expect("alice: hello")
                alice.send(" ")
                await alice.expect("Main Menu")
                await write("too fast")
                await alice.expect("Please wait")
                alice.send(" ")
                await alice.expect("Main Menu")
                server.db.toggle_twit(target.user["id"], "Alice")
                next(s for s in server.nodes.values() if s.user["handle"] == "alice").last_nodemsg = 0
                await write("ignored")
                await alice.expect("Sent.")
                self.assertEqual(target.notices, [])
            finally:
                for w in writers:
                    w.close()
                await server.stop()


if __name__ == "__main__":
    unittest.main()
