"""Laden und auflegen."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import files
from phosphor.menus import LogoutRequest


class HangupTests(unittest.IsolatedAsyncioTestCase):
    async def run_queue(self, sent, keys):
        rows = [{"id": 1, "name": "a", "size": 1, "area_name": "x"}, {"id": 2, "name": "b", "size": 1, "area_name": "x"}]
        keys = list(keys)

        async def nothing(*a, **k):
            pass

        async def read_key():
            return keys.pop(0)

        async def queue(s):
            return rows

        async def download(s, picked):
            return picked[:sent]
        s = SimpleNamespace(say=nothing, pause=nothing, t=lambda k: k, dl_queue=[1, 2],
                            term=SimpleNamespace(send=nothing, read_key=read_key))
        with mock.patch.object(files, "_queue_rows", queue), mock.patch.object(files, "download_rows", download):
            await files.file_queue(s, "")
        return s

    async def test_hangs_up_only_after_full_transfer(self):
        with self.assertRaises(LogoutRequest):
            await self.run_queue(2, "h")
        s = await self.run_queue(1, "hq")
        self.assertEqual(s.dl_queue, [2])


if __name__ == "__main__":
    unittest.main()
