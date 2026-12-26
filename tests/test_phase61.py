"""Auto-Hatch: eigene Dateien über TIC verteilen."""
import asyncio_quiet  # noqa: F401
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import tic
from phosphor.config import Config
from phosphor.server import BBSServer


class HatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "config").mkdir()
        (root / "config" / "ftn.json").write_text(json.dumps({
            "enabled": True, "address": "2:240/1",
            "links": [{"name": "A", "address": "2:240/2", "tic_password": "pw", "tic_areas": ["UTIL"]},
                      {"name": "B", "address": "2:240/3", "tic_password": "pw", "tic_areas": ["ANDERE"]}],
            "tic": {"enabled": True, "areas": {"UTIL": {"area": "util", "hatch": True}}}}))
        self.server = BBSServer(root, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.server.start()
        self.sysop = self.server.db.create_user("sysop", "x", level=255)
        self.mgr = self.server.ftn
        self.a, self.b = self.mgr.cfg.links

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def add(self, name, data, status="ok"):
        db = self.server.db
        area = db.file_area_by_tag("util")
        src = Path(self.tmp.name) / "src"
        src.write_bytes(data)
        fid = db.add_file(area["id"], name, "Kurz\nMehr", len(data), hashlib.sha256(data).hexdigest(), self.sysop, status)
        self.server.storage.place(fid, src, area["id"], name)

    def out(self, link):
        return sorted(p.name for p in self.mgr.out_dir(link).iterdir())

    async def test_only_new_approved_files_to_subscribers(self):
        self.add("alt.txt", b"alt")
        self.assertEqual(self.mgr.tic.hatch(), 0)                  # Bestand bleibt
        self.add("neu.txt", b"neu")
        self.add("wartet.txt", b"wartet", status="pending")
        self.assertEqual(self.mgr.tic.hatch(), 1)
        self.assertEqual(self.mgr.tic.hatch(), 0)
        names = self.out(self.a)
        self.assertEqual([n for n in names if not n.endswith(".tic")], ["neu.txt"])
        ticfile = next(n for n in names if n.endswith(".tic"))
        t = tic.parse((self.mgr.out_dir(self.a) / ticfile).read_bytes())
        self.assertEqual((t.area, t.file, t.size, t.pw, t.desc), ("UTIL", "neu.txt", 3, "pw", "Kurz"))
        self.assertEqual(self.out(self.b), [])
        self.add("x.bin", b"empfangen")                             # wie per TIC empfangen
        self.mgr.tic.remember("util", hashlib.sha256(b"empfangen").hexdigest())
        self.assertEqual(self.mgr.tic.hatch(), 0)


if __name__ == "__main__":
    unittest.main()
