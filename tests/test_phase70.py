"""Ausgehendes Telnet."""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import outbound


class TargetTests(unittest.TestCase):
    def test_targets_and_negotiation(self):
        self.assertEqual(outbound.parse_target("a.example"), ("a.example", 23, "cp437"))
        self.assertEqual(outbound.parse_target("a:2323,utf8"), ("a", 2323, "utf8"))
        for bad in ("", ":23", "a:x", "a:70000", "a,latin1"):
            with self.assertRaises(ValueError):
                outbound.parse_target(bad)
        c = outbound.TelnetClient()
        self.assertEqual(c.feed(b"Hi\xff\xfb"), (b"Hi", b""))                    # Folge über Blockgrenze
        self.assertEqual(c.feed(b"\x01\xff\xfd\x1f\xff\xffx"), (b"\xffx", b"\xff\xfd\x01\xff\xfc\x1f"))


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_directions_and_quit(self):
        heard = bytearray()

        async def remote(reader, writer):
            writer.write(b"Willkommen \x81\r\n")
            while True:
                data = await reader.read(100)
                if not data:
                    break
                heard.extend(data)
            writer.close()

        server = await asyncio.start_server(remote, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        shown, said = bytearray(), []
        keys = [b"ja\r", b"\x1d"]

        async def read_raw_some(n, timeout):
            await asyncio.sleep(0.1)
            return keys.pop(0) if keys else b""

        async def write_raw(data):
            shown.extend(data)

        async def say(key, **kw):
            said.append(key)

        async def nothing(*a):
            pass
        s = SimpleNamespace(say=say, pause=nothing, time_left=lambda: None, node=1, user={"handle": "a"},
                            server=SimpleNamespace(audit=lambda t: None),
                            term=SimpleNamespace(mode="utf8", ansi=True, send=nothing),
                            stream=SimpleNamespace(read_raw_some=read_raw_some, write_raw=write_raw, writer=None))
        await outbound.outbound_telnet(s, "127.0.0.1:%d" % port)
        await asyncio.sleep(0.2)
        server.close()
        self.assertIn("Willkommen ü".encode(), bytes(shown))
        self.assertEqual(bytes(heard), b"ja\r\x00")
        self.assertEqual(said, ["outbound.connect", "outbound.closed"])


if __name__ == "__main__":
    unittest.main()
