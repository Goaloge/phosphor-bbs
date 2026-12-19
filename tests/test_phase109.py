"""0.63.0: Dateilisten nach Namen, „Pack File Bases“, Textdatei per Ereignis posten."""
import asyncio_quiet  # noqa: F401
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import events, files, maintenance, xfer
from phosphor.config import Config
from phosphor.server import BBSServer


class YmodemG(unittest.IsolatedAsyncioTestCase):
    async def test_stream_without_block_acks(self):
        got, replies = bytearray(), [ord("G"), ord("G"), xfer.ACK, ord("G")]

        class Ch:
            async def write(self, data):
                got.extend(data)

            async def read(self, n, timeout):
                return bytes([replies.pop(0)]) if replies and timeout > 0.01 else None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.bin"
            path.write_bytes(b"x" * 3000)
            await xfer.send_ymodem(Ch(), [("f.bin", path)])
        self.assertEqual(replies, [])                                     # keine Antwort je Block nötig
        self.assertEqual(got.count(b"x" * 1024), 2)


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.server.start()
        self.db = self.server.db
        self.sysop = self.db.create_user("sysop", "secret123", level=255)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    def test_file_order(self):
        class S:
            server = self.server
        rows = [{"name": "b.zip"}, {"name": "A.zip"}]
        self.assertEqual(files.listed(S, rows), rows)
        self.server.config.files_by_name = True
        self.assertEqual([f["name"] for f in files.listed(S, rows)], ["A.zip", "b.zip"])

    def test_pack_removes_only_entries_whose_file_is_gone(self):
        area = self.db.all_areas("f")[0]
        folder = self.server.storage.area_dir(area)
        folder.mkdir(parents=True, exist_ok=True)
        fid = self.db.add_file(area["id"], "weg.zip", "", 1, "0" * 64, 1, "ok")
        self.db.set_file_state(fid, True, 1)
        self.assertEqual(self.server.storage.pack()["missing"], ["weg.zip"])
        self.assertIsNotNone(self.db.get_file(fid))
        self.assertEqual(self.server.storage.pack(True)["removed"], 1)
        self.assertIsNone(self.db.get_file(fid))

    async def test_posting_a_textfile(self):
        board = self.db.all_areas("m")[0]
        (self.base / "textfiles").mkdir()
        (self.base / "textfiles" / "regeln.txt").write_text("Seid nett.\r\n")
        event = {"name": "r", "action": "post", "area": board["name"], "file": "regeln.txt", "subject": "Regeln", "at": "04:00"}
        self.assertEqual(events.problem(event), "")
        self.assertIn("ohne Ordner", events.problem(dict(event, file="../bbs.json")))
        before = self.db.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        await maintenance.run_action(self.server, event)
        row = self.db.conn.execute("SELECT subject, body FROM messages ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0], before + 1)
        self.assertEqual((row[0], row[1]), ("Regeln", "Seid nett."))


if __name__ == "__main__":
    unittest.main()
