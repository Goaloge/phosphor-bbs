"""Xmodem/Ymodem: Sender gegen Empfänger über Loopback, auch mit Übertragungsfehlern."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

from phosphor import xfer
from phosphor.xfer import StreamChannel, TransferError


async def channel_pair():
    box = {}
    ready = asyncio.Event()

    async def on_conn(r, w):
        box["srv"] = StreamChannel(r, w)
        ready.set()

    server = await asyncio.start_server(on_conn, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    r, w = await asyncio.open_connection("127.0.0.1", port)
    await ready.wait()
    return server, box["srv"], StreamChannel(r, w)


class Flaky(StreamChannel):
    """Kippt beim ersten Schreiben eines langen Blocks ein Bit (simulierte Leitungsstörung)."""
    def __init__(self, inner):
        self.__dict__ = inner.__dict__
        self.broken = False

    async def write(self, data):
        if not self.broken and len(data) > 100:
            self.broken = True
            data = data[:10] + bytes([data[10] ^ 0x01]) + data[11:]
        await super().write(data)


class XferTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name, size):
        p = self.dir / name
        p.write_bytes(os.urandom(size))
        return p

    async def run_pair(self, send_coro_fn, recv_coro_fn, wrap=None):
        server, a, b = await channel_pair()
        try:
            if wrap:
                a = wrap(a)
            return await asyncio.wait_for(
                asyncio.gather(send_coro_fn(a), recv_coro_fn(b)), 30)
        finally:
            server.close()

    def test_crc16_known_value(self):
        self.assertEqual(xfer.crc16(b"123456789"), 0x31C3)       # CRC-16/XMODEM

    async def test_ymodem_batch(self):
        files = [("a.bin", self.make("a", 1)), ("b.bin", self.make("b", 128)),
                 ("c.bin", self.make("c", 1025)), ("d.bin", self.make("d", 5000)),
                 ("leer-ff.bin", self.dir / "ff")]
        files[-1][1].write_bytes(b"\xff" * 3000)
        out = self.dir / "in"
        _, got = await self.run_pair(lambda ch: xfer.send_ymodem(ch, files),
                                     lambda ch: xfer.receive(ch, out, 1 << 20))
        self.assertEqual([n for n, _ in got], [n for n, _ in files])
        for (_, src), (_, dst) in zip(files, got):
            self.assertEqual(Path(dst).read_bytes(), Path(src).read_bytes())

    async def test_xmodem_crc_and_1k(self):
        for use_1k in (False, True):
            src = self.make("x%d" % use_1k, 3000)
            _, got = await self.run_pair(lambda ch: xfer.send_xmodem(ch, src, use_1k),
                                         lambda ch: xfer.receive(ch, self.dir / ("o%d" % use_1k), 1 << 20))
            self.assertEqual(len(got), 1)
            self.assertIsNone(got[0][0])
            # Xmodem kennt keine Länge: Auffüllzeichen (Ctrl-Z) am Ende werden entfernt
            self.assertEqual(got[0][1].read_bytes().rstrip(b"\x1a"), src.read_bytes().rstrip(b"\x1a"))

    async def test_recovers_from_corrupted_block(self):
        src = self.make("flaky", 4000)
        _, got = await self.run_pair(lambda ch: xfer.send_ymodem(ch, [("f.bin", src)]),
                                     lambda ch: xfer.receive(ch, self.dir / "o", 1 << 20),
                                     wrap=Flaky)
        self.assertEqual(got[0][1].read_bytes(), src.read_bytes())

    async def test_size_limit_aborts(self):
        src = self.make("big", 20000)
        server, a, b = await channel_pair()
        try:
            sender = asyncio.ensure_future(xfer.send_ymodem(a, [("big.bin", src)]))
            with self.assertRaises(TransferError):
                await asyncio.wait_for(xfer.receive(b, self.dir / "o", 5000), 20)
            with self.assertRaises(TransferError):
                await asyncio.wait_for(sender, 20)
        finally:
            server.close()

    async def test_external_program_bridge(self):
        """run_external reicht stdin/stdout durch (hier: Python als Stand-in für sz/rz)."""
        server, a, b = await channel_pair()
        try:
            code = "import sys; d=sys.stdin.buffer.read(5); sys.stdout.buffer.write(d.upper()+b'!')"
            task = asyncio.ensure_future(
                xfer.run_external(a, [sys.executable, "-c", code], self.dir, timeout=20))
            await b.write(b"hello")
            self.assertEqual(await b.read(6, 10), b"HELLO!")
            self.assertEqual(await asyncio.wait_for(task, 10), 0)
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()
