"""Bretter und Dateibereiche der Netz-Ordner stehen alphabetisch (0.57.1)."""
import asyncio_quiet  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase102 import net, ME


class AlphabeticalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.servers = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    async def boot(self):
        cfg = {"enabled": True, "address": ME, "links": [], "areas": {}, "networks": [dict(net("retronet"), title="RetroNet")]}
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s

    def order(self, s, kind):
        table = "msg_areas" if kind == "m" else "file_areas"
        return [r[0] for r in s.db.conn.execute("SELECT name FROM %s WHERE folder_id=(SELECT id FROM folders WHERE kind=? AND name='RetroNet') ORDER BY sort, name" % table, (kind,))]

    async def test_new_boards_slot_in_alphabetically(self):
        s = await self.boot()
        sub = s.ftn.nets[0]
        for tag in ("RTN_SINCLAIR", "RTN_ADM", "RTN_amiga", "RTN_BBSADS"):
            sub._auto_folder("m", s.db.create_area(tag.lower(), tag))
        self.assertEqual(self.order(s, "m"), ["RTN_ADM", "RTN_amiga", "RTN_BBSADS", "RTN_SINCLAIR"])
        for tag in ("UTILS", "GAMES", "DOCS"):
            sub._auto_folder("f", s.db.create_file_area("tic_" + tag.lower(), tag))
        self.assertEqual(self.order(s, "f"), ["DOCS", "GAMES", "UTILS"])

    async def test_a_hand_made_order_is_left_alone(self):
        s = await self.boot()
        sub = s.ftn.nets[0]
        ids = {}
        for tag in ("BBB", "AAA"):
            ids[tag] = s.db.create_area(tag.lower(), tag)
            sub._auto_folder("m", ids[tag])
        s.db.conn.execute("UPDATE msg_areas SET sort=5 WHERE id=?", (ids["BBB"],))           # der Sysop stellt BBB vor AAA
        s.db.conn.execute("UPDATE msg_areas SET sort=50 WHERE id=?", (ids["AAA"],))
        sub._auto_folder("m", s.db.create_area("ccc", "CCC"))
        self.assertEqual(self.order(s, "m"), ["BBB", "AAA", "CCC"])

    async def test_existing_boards_are_sorted_once_at_start(self):
        s = await self.boot()
        sub = s.ftn.nets[0]
        for tag in ("ZETA", "ALPHA", "MIKE"):
            area = s.db.create_area(tag.lower(), tag)
            sub._auto_folder("m", area)
        s.db.conn.execute("UPDATE msg_areas SET sort=30 WHERE name='ALPHA'")                 # durcheinander, wie vor 0.57.1
        s.db.conn.execute("UPDATE msg_areas SET sort=10 WHERE name='ZETA'")
        mark = sub.nodelist_dir.parent / ".sorted"
        mark.unlink()
        await s.stop()
        s.db.close()
        self.servers.clear()
        s2 = await self.boot()
        self.assertEqual(self.order(s2, "m"), ["ALPHA", "MIKE", "ZETA"])
        self.assertTrue(mark.exists())


if __name__ == "__main__":
    unittest.main()
