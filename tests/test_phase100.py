"""Abgelegte Dateien werden nach dem Tag der Ablage gelöscht, nicht nach dem Zeitstempel des Hubs (0.51.1)."""
import asyncio_quiet  # noqa: F401
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_phase99 import AutoFilesBase


class PruneTests(AutoFilesBase):
    AUTO = {}

    def put(self, folder, name, mtime):
        p = folder / name
        p.write_bytes(b"x")
        os.utime(p, (mtime, mtime))
        return p

    async def test_old_hub_timestamp_does_not_delete_a_fresh_file(self):
        old = time.time() - 90 * 86400
        fresh = self.put(self.m.other, "%d_FNEW1.tic" % time.time(), old)           # eben abgelegt, Zeitstempel des Hubs alt
        stale = self.put(self.m.other, "%d_FNEW2.tic" % (time.time() - 40 * 86400), time.time())
        legacy = self.put(self.m.other, "ohne_praefix.bin", old)                       # ohne Zeitpräfix: Änderungszeit
        self.m._pruned = 0.0
        self.m._prune_old()
        self.assertTrue(fresh.exists())
        self.assertFalse(stale.exists())
        self.assertFalse(legacy.exists())

    async def test_held_packets_still_expire_by_age(self):
        p = self.put(self.m.held, "abc.pkt", time.time() - 40 * 86400)
        keep = self.put(self.m.held, "def.pkt", time.time())
        self.m._pruned = 0.0
        self.m._prune_old()
        self.assertFalse(p.exists())
        self.assertTrue(keep.exists())


if __name__ == "__main__":
    unittest.main()
