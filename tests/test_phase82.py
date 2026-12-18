"""Nach einer abgebrochenen Eingabe (zum Beispiel am Ende eines Doors) darf die nächste Eingabe nicht scheitern.

Auf Python 3.13 meldete der StreamReader sonst: "read() called while another coroutine is already waiting for incoming
data", und der Anrufer wurde nach dem Beenden eines DOS-Spiels getrennt.
"""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.telnet import TelnetStream


class CancelledReadTests(unittest.IsolatedAsyncioTestCase):
    def stream(self):
        reader = asyncio.StreamReader()
        writer = mock.Mock()
        writer.drain = mock.AsyncMock()
        return TelnetStream(reader, writer, telnet=False), reader

    async def test_next_read_works_right_after_a_cancelled_one(self):
        stream, reader = self.stream()
        waiting = asyncio.ensure_future(stream._byte())
        await asyncio.sleep(0.05)                       # die Eingabe wartet jetzt im StreamReader
        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiting
        again = asyncio.ensure_future(stream._byte())   # sofort neu lesen, ohne der Schleife Luft zu lassen
        await asyncio.sleep(0.05)
        reader.feed_data(b"x")
        self.assertEqual(await asyncio.wait_for(again, 2), ord("x"))

    async def test_repeated_cancel_and_read(self):
        stream, reader = self.stream()
        for _ in range(20):
            task = asyncio.ensure_future(stream._byte())
            await asyncio.sleep(0)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        again = asyncio.ensure_future(stream._byte())
        await asyncio.sleep(0.05)
        reader.feed_data(b"y")
        self.assertEqual(await asyncio.wait_for(again, 2), ord("y"))


if __name__ == "__main__":
    unittest.main()
