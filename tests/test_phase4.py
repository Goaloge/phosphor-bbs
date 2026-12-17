"""Phase 4: Limits, Admin-Konsole, Sicherung, Wartung, Scheduler."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import io
import json
import os
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

from phosphor import auth, backup, maintenance
from phosphor.config import Config
from phosphor.db import Database
from phosphor.server import BBSServer
from test_phosphor import Client

ENTER = "\r\0"


class UnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        (self.base / "config" / "bbs.json").write_text("{}")
        self.db = Database(self.base / "data" / "bbs.db")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_usage_accumulates(self):
        uid = self.db.create_user("a", "h")
        self.db.add_usage(uid, "2026-01-01", seconds=60, dl_bytes=5, msgs=1)
        self.db.add_usage(uid, "2026-01-01", seconds=30)
        self.assertEqual(self.db.usage(uid, "2026-01-01"), {"seconds": 90, "dl_bytes": 5, "msgs": 1})
        self.assertEqual(self.db.usage(uid, "2026-01-02")["seconds"], 0)

    def test_anonymize_keeps_posts(self):
        uid = self.db.create_user("bob", "h", real_name="Bob B", email="b@x.de", level=50)
        self.db.post_message(1, uid, "Hi", "Body")
        self.db.anonymize_user(uid)
        u = self.db.get_user(uid)
        self.assertEqual((u["handle"], u["real_name"], u["email"], u["locked"], u["level"]),
                         ("deleted_%d" % uid, "", "", 1, 0))
        self.assertEqual(self.db.get_message(1)["from_handle"], "deleted_%d" % uid)

    def test_area_edit_and_delete(self):
        uid = self.db.create_user("a", "h")
        self.db.update_area("m", 1, name="Talk", write_level=30)
        self.assertEqual(self.db.all_areas("m")[0]["name"], "Talk")
        with self.assertRaises(ValueError):
            self.db.update_area("m", 1, tag="x")
        self.db.post_message(1, uid, "s", "b")
        self.assertFalse(self.db.delete_area("m", 1))          # nicht leer
        self.assertTrue(self.db.delete_area("m", 3))           # leer
        self.assertEqual(len(self.db.all_areas("m")), 2)

    def test_stats(self):
        uid = self.db.create_user("a", "h")
        self.db.log_call(uid, "1.1.1.1")
        st = self.db.stats()
        self.assertEqual((st["users"], st["calls_total"], st["calls_today"]), (1, 1, 1))
        self.assertEqual(self.db.calls_per_day(7)[-1]["n"], 1)

    def test_backup_roundtrip_and_prune(self):
        self.db.create_user("a", "h")
        (self.base / "data" / "files").mkdir(parents=True)
        (self.base / "data" / "files" / "1").write_bytes(b"data")
        first = backup.create_backup(self.base, self.db, keep=2)
        backup.create_backup(self.base, self.db, keep=2)
        backup.create_backup(self.base, self.db, keep=2)
        self.assertEqual(len(backup.list_backups(self.base)), 2)    # älteste entfernt
        self.assertFalse(first.exists())
        newest = backup.list_backups(self.base)[-1]
        self.db.create_user("b", "h")
        self.db.close()
        backup.restore_backup(newest, self.base)
        self.db = Database(self.base / "data" / "bbs.db")
        self.assertEqual(self.db.count_users(), 1)                  # Stand der Sicherung
        self.assertEqual((self.base / "data" / "files" / "1").read_bytes(), b"data")

    def test_restore_rejects_malicious_archive(self):
        evil = self.base / "evil.tar.gz"
        with tarfile.open(evil, "w:gz") as tar:
            info = tarfile.TarInfo("../outside.txt")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"bad"))
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(evil, self.base)
        self.assertFalse((self.base.parent / "outside.txt").exists())
        link = self.base / "link.tar.gz"
        with tarfile.open(link, "w:gz") as tar:
            info = tarfile.TarInfo("config/x")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(link, self.base)

    def test_scheduler_due(self):
        class S:
            config = Config(backup_time="03:30", cleanup_time="")
        sch = maintenance.Scheduler(S())
        self.assertEqual(sch.due("03:30", "d1"), ["backup"])
        self.assertEqual(sch.due("03:31", "d1"), [])
        sch.last_run["backup"] = "d1"
        self.assertEqual(sch.due("03:30", "d1"), [])
        self.assertEqual(sch.due("03:30", "d2"), ["backup"])


class AdminFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0, daily_messages=1))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.alice = self.db.create_user("alice", h, level=10)
        self.sysop = self.db.create_user("sysop", h, level=255)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def connect(self, handle, after_login="Main Menu"):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        if after_login == "Main Menu":
            await c.expect("press any key")
            c.send(" ")
        await c.expect(after_login)
        return c

    async def to_admin(self, c, key):
        c.send("S")
        await c.expect("Sysop Tools")
        c.send(key)

    async def test_time_limit_used_up(self):
        self.db.add_usage(self.alice, time.strftime("%Y-%m-%d"), seconds=7200)
        c = await self.connect("alice", after_login="used up")
        data = await asyncio.wait_for(c.r.read(), 5)             # Verbindung wird beendet
        self.assertIn(b"Goodbye", c.buf.encode() + data)

    async def test_time_is_counted_and_sysop_exempt(self):
        self.db.add_usage(self.sysop, time.strftime("%Y-%m-%d"), seconds=99999)
        c = await self.connect("sysop")                           # Sysop hat kein Limit
        c.send("Q")
        await c.expect("Thanks for calling")
        c = await self.connect("alice")
        await asyncio.sleep(1.2)
        c.send("Q")
        await c.expect("Thanks for calling")
        await asyncio.sleep(0.3)
        self.assertGreaterEqual(self.db.usage(self.alice, time.strftime("%Y-%m-%d"))["seconds"], 1)

    async def test_message_limit(self):
        c = await self.connect("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("Write the first message?")
        c.send("y")
        await c.expect("Subject: ")
        c.send("One" + ENTER)
        await c.expect("01> ")
        c.send("text" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Message saved")
        await c.expect("[Q]uit")
        c.send("W")                                               # zweite Nachricht: Limit (1/Tag)
        await c.expect("message limit")

    async def test_download_limit(self):
        self.db.update_user(self.alice, dl_limit_mb=1)
        fid = self.db.add_file(1, "big.bin", "", 3_000_000, "cd" * 32, self.sysop)
        (self.server.files_dir / str(fid)).write_bytes(b"\0" * 3_000_000)
        c = await self.connect("alice")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        c.send("D")
        await c.expect("File number(s)")
        c.send("1" + ENTER)
        await c.expect("Daily download limit")

    async def test_user_manager(self):
        c = await self.connect("sysop")
        await self.to_admin(c, "U")
        await c.expect("User manager")
        await c.expect("User number")
        c.send("1" + ENTER)                                       # alice
        await c.expect("Handle: alice")
        c.send("L")
        await c.expect("New level")
        c.send("20" + ENTER)
        await c.expect("Level: 20")
        c.send("T")
        await c.expect("Minutes per day")
        c.send("30" + ENTER)
        await c.expect("Time limit: 30 min")
        c.send("K")
        await c.expect("Locked: yes")
        c.send("Q")
        await c.expect("User number")
        c.send("2" + ENTER)                                       # sich selbst nicht sperren/ändern
        await c.expect("Handle: sysop")
        c.send("L")
        await c.expect("your own account")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["level"], u["time_limit"], u["locked"]), (20, 30, 1))
        self.assertEqual(self.db.get_user(self.sysop)["level"], 255)

    async def test_config_editor_saves(self):
        c = await self.connect("sysop")
        await self.to_admin(c, "C")
        await c.expect("Settings")
        await c.expect("Number to change")
        c.send("2" + ENTER)                                       # allow_new_users umschalten
        await c.expect("Saved and active")
        self.assertFalse(self.server.config.allow_new_users)
        saved = json.loads((self.base / "config" / "bbs.json").read_text())
        self.assertFalse(saved["allow_new_users"])
        await c.expect("Number to change")
        c.send("13" + ENTER)                                      # backup_time
        await c.expect("backup_time")
        c.send("25:99" + ENTER)
        await c.expect("HH:MM")

    async def test_nodes_broadcast_and_kick(self):
        a = await self.connect("alice")
        s = await self.connect("sysop")
        await self.to_admin(s, "N")
        await s.expect("Nodes")
        await s.expect("alice")
        await s.expect("[K]ick")
        s.send("B")
        await s.expect("Message for everyone")
        s.send("Server restart soon" + ENTER)
        await s.expect("queued for 1 node")
        a.send("?")                                               # Menü neu zeichnen -> Durchsage erscheint
        await a.expect("Server restart soon")
        await s.expect("[K]ick")
        s.send("K")
        await s.expect("Node number")
        s.send("1" + ENTER)
        await s.expect("Disconnect this node?")
        s.send("y")
        end = await asyncio.wait_for(a.r.read(100000), 5)         # Verbindung von alice ist weg
        while end:
            end = await asyncio.wait_for(a.r.read(100000), 5)
        self.assertEqual(end, b"")

    async def test_stats_and_backup_from_console(self):
        c = await self.connect("sysop")
        await self.to_admin(c, "T")
        await c.expect("Statistics")
        await c.expect("Calls")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Sysop Tools")
        c.send("B")
        await c.expect("Backup & maintenance")
        await c.expect("[B]ackup now")
        c.send("B")
        await c.expect("Done: backup")
        self.assertEqual(len(backup.list_backups(self.base)), 1)
        await c.expect("[B]ackup now")
        c.send("C")
        await c.expect("Done: cleanup")

    async def test_cleanup_removes_only_old_orphans(self):
        fid = self.db.add_file(1, "keep.bin", "", 1, "ef" * 32, self.sysop)
        keep = self.server.files_dir / str(fid)
        keep.write_bytes(b"x")
        orphan_old = self.server.files_dir / "9999"
        orphan_new = self.server.files_dir / "9998"
        orphan_old.write_bytes(b"x")
        orphan_new.write_bytes(b"x")
        old = time.time() - 3 * 86400
        for p in (orphan_old, keep):
            os.utime(p, (old, old))
        await maintenance.run_job(self.server, "cleanup")
        self.assertTrue(keep.exists())
        self.assertFalse(orphan_old.exists())
        self.assertTrue(orphan_new.exists())


if __name__ == "__main__":
    unittest.main()
