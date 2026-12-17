"""Dateien: Download-Warteschlange über Bereiche, Master-Dateiliste, ZIP-Inhalt."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import files as files_mod
from phosphor import xfer
from test_phase3 import ClientChannel
from test_phase5a import Base, ENTER
from test_phase9 import put_file


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


class FileDbTests(Base):
    def setUp_files(self):
        self.pub = put_file(self, self.db, 1, "pub.txt", b"public", self.sysop)
        self.area2 = self.db.create_file_area("two", "Second", read_level=0)
        self.two = put_file(self, self.db, self.area2, "two.txt", b"second", self.sysop)

    async def test_visible_file_follows_all_access_rules(self):
        self.setUp_files()
        db, a = self.db, self.alice
        self.assertEqual(db.visible_file(self.pub, 10, a)["name"], "pub.txt")
        self.assertIsNone(db.visible_file(99999, 10, a))
        pending = put_file(self, db, 1, "wait.txt", b"x", self.sysop, status="pending")
        self.assertIsNone(db.visible_file(pending, 10, a))                                       # nicht freigegeben
        self.assertIsNone(db.visible_file(pending, 255, self.sysop))                             # auch nicht für den Sysop
        db.update_area("f", self.area2, read_level=50)
        self.assertIsNone(db.visible_file(self.two, 10, a))                                      # Stufe
        self.assertIsNotNone(db.visible_file(self.two, 50, a))
        db.update_area("f", self.area2, read_level=0, acs="s100")
        self.assertIsNone(db.visible_file(self.two, 10, a))                                      # Zugriffsausdruck
        db.update_area("f", self.area2, acs="")
        gid = db.create_group("Vips")
        db.set_area_groups("f", self.area2, [gid])
        self.assertIsNone(db.visible_file(self.two, 10, a))                                      # Gruppe
        db.add_to_group(a, gid)
        self.assertIsNotNone(db.visible_file(self.two, 10, a))
        db.set_area_groups("f", self.area2, [])
        folder = db.create_folder("f", None, "Secret")
        db.update_folder(folder, read_level=100)
        db.move_area("f", self.area2, folder)
        self.assertIsNone(db.visible_file(self.two, 10, a))                                      # Ordner
        self.assertIsNotNone(db.visible_file(self.two, 255, self.sysop))

    async def test_master_files_lists_only_visible_files_newest_first(self):
        self.setUp_files()
        db = self.db
        put_file(self, db, 1, "wait.txt", b"x", self.sysop, status="pending")
        names = [f["name"] for f in db.master_files(10, self.alice)]
        self.assertEqual(names, ["two.txt", "pub.txt"])
        db.update_area("f", self.area2, read_level=50)
        self.assertEqual([f["name"] for f in db.master_files(10, self.alice)], ["pub.txt"])
        self.assertEqual(len(db.master_files(255, self.sysop, limit=1)), 1)


class FileFlowTests(Base):
    config_kw = {"ratio_enabled": False}

    def seed(self):
        self.d1, self.d2 = b"a" * 3000, b"b" * 4500
        self.f1 = put_file(self, self.db, 1, "one.bin", self.d1, self.sysop)
        self.area2 = self.db.create_file_area("two", "Second")
        self.f2 = put_file(self, self.db, self.area2, "two.bin", self.d2, self.sysop)

    async def to_files(self, c):
        c.send("F")
        await c.expect("Files")

    async def queue_view(self, c):
        c.send("B")
        await c.expect("Download queue")

    async def add_from_master(self, c, numbers="1-2"):
        c.send("M")
        await c.expect("Sort by")
        c.send(ENTER)
        await c.expect("[Q]uit")
        c.send("A")
        await c.expect("File number(s)")
        c.send(numbers + ENTER)

    async def test_master_list_sorts_and_shows_every_area(self):
        self.seed()
        c = await self.telnet_login("alice")
        await self.to_files(c)
        c.send("M")
        await c.expect("Sort by")
        c.send("N")                                                                             # nach Name: one, two
        await c.expect("All files")
        await c.expect("one.bin")
        await c.expect("two.bin")
        await c.expect("[Second]")
        await c.expect("[Q]uit")
        c.send("Q")
        await self.to_files_menu(c)
        c.send("M")
        await c.expect("Sort by")
        c.send("S")                                                                             # nach Größe: two (4.5K) zuerst
        await c.expect("All files")
        await c.expect("two.bin")
        await c.expect("one.bin")

    async def to_files_menu(self, c):
        await c.expect("Files")

    async def test_queue_across_areas_then_download_everything(self):
        self.seed()
        c = await self.telnet_login("alice")
        await self.to_files(c)
        await self.add_from_master(c)
        await c.expect("2 file(s) added to the queue (0 already in it). 2 in total.")
        await c.expect("[Q]uit")
        c.send("A")                                                                             # nochmal: nur Duplikate
        await c.expect("File number(s)")
        c.send("1-2" + ENTER)
        await c.expect("0 file(s) added to the queue (2 already in it). 2 in total.")
        await c.expect("[Q]uit")
        c.send("Q")
        await self.queue_view(c)
        await c.expect("two.bin")                                                               # neueste zuerst, so wie hinzugefügt
        await c.expect("one.bin")
        await c.expect("2 file(s), 7.3 K together")
        await c.expect("[D]ownload all")
        c.send("D")
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 2 file(s)")
        with tempfile.TemporaryDirectory() as tmp:
            got = await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
            self.assertEqual({n: p.read_bytes() for n, p in got}, {"one.bin": self.d1, "two.bin": self.d2})
        await c.expect("press any key")
        c.send(" ")
        await c.expect("The queue is empty")                                                    # Gesendetes ist aus der Warteschlange
        self.assertEqual((self.db.get_file(self.f1)["downloads"], self.db.get_file(self.f2)["downloads"]), (1, 1))
        u = self.db.get_user(self.alice)
        self.assertEqual((u["dl_files"], u["dl_total"]), (2, 7500))

    async def test_remove_and_clear(self):
        self.seed()
        c = await self.telnet_login("alice")
        await self.to_files(c)
        await self.add_from_master(c)
        await c.expect("2 in total")
        await c.expect("[Q]uit")
        c.send("Q")
        await self.queue_view(c)
        await c.expect("[R]emove")
        c.send("R")
        await c.expect("File number(s)")
        c.send("1" + ENTER)                                                                     # Nummer 1 der Warteschlange
        await c.expect("1 file(s)")
        await c.expect("[R]emove")
        c.send("C")
        await c.expect("The queue is empty")

    async def test_files_that_vanish_leave_the_queue(self):
        self.seed()
        c = await self.telnet_login("alice")
        await self.to_files(c)
        await self.add_from_master(c)
        await c.expect("2 in total")
        await c.expect("[Q]uit")
        c.send("Q")
        self.db.delete_file(self.f1)
        self.db.update_area("f", self.area2, read_level=50)                                     # f2 wird unsichtbar
        await self.queue_view(c)
        await c.expect("no longer available")
        await c.expect("The queue is empty")

    async def test_downloads_still_obey_the_download_level(self):
        self.seed()
        self.db.update_area("f", self.area2, download_level=50)
        c = await self.telnet_login("alice")
        await self.to_files(c)
        await self.add_from_master(c)
        await c.expect("2 in total")
        await c.expect("[Q]uit")
        c.send("Q")
        await self.queue_view(c)
        await c.expect("[D]ownload all")
        c.send("D")
        await c.expect("You are not allowed to do that here")
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")                                                     # nur die erlaubte
        with tempfile.TemporaryDirectory() as tmp:
            got = await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
            self.assertEqual([n for n, _ in got], ["one.bin"])
        await c.expect("press any key")
        c.send(" ")
        await c.expect("two.bin")                                                               # bleibt in der Warteschlange
        self.assertEqual(self.db.get_file(self.f2)["downloads"], 0)

    async def test_queue_has_a_size_limit(self):
        self.seed()
        old = files_mod.QUEUE_MAX
        files_mod.QUEUE_MAX = 1
        try:
            c = await self.telnet_login("alice")
            await self.to_files(c)
            await self.add_from_master(c)
            await c.expect("The queue is full (at most 1 files)")
            await c.expect("1 file(s) added to the queue")
        finally:
            files_mod.QUEUE_MAX = old

    async def test_queue_is_per_call(self):
        self.seed()
        c = await self.telnet_login("alice")
        await self.to_files(c)
        await self.add_from_master(c)
        await c.expect("2 in total")
        c.send("Q")
        c.send("Q")
        c2 = await self.telnet_login("alice")
        await self.to_files(c2)
        await self.queue_view(c2)
        await c2.expect("The queue is empty")

    async def test_zip_contents(self):
        data = make_zip([("readme.txt", b"hi"), ("src/main.c", b"x" * 5000), ("evil|15name\x07.txt", b"z"), ("dir/", b"")])
        fid = put_file(self, self.db, 1, "pack.zip", data, self.sysop)
        put_file(self, self.db, 1, "fake.zip", b"this is not a zip", self.sysop)
        put_file(self, self.db, 1, "plain.txt", b"text", self.sysop)
        c = await self.telnet_login("alice")
        await self.to_files(c)
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        c.send("Z")
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("pack.zip")
        for needle in ("readme.txt", "src/main.c", "<DIR>", "4 entries, 4.9 K unpacked"):
            await c.expect(needle)
        self.assertNotIn("\x07", c.buf)                                                         # Steuerzeichen im Archivnamen
        self.assertEqual(self.db.get_file(fid)["downloads"], 0)                                 # Ansehen zählt nicht
        await c.expect("Read a text file")
        c.send("1" + ENTER)
        await c.expect("hi")
        await c.expect("Read a text file")
        c.send(ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        for n, text in ((2, "not a readable ZIP"), (3, "not a readable ZIP")):
            c.send("Z")
            await c.expect("File number")
            c.send(str(n) + ENTER)
            await c.expect(text)
            await c.expect("press any key")
            c.send(" ")
            await c.expect("[Q]uit")

    async def test_german_texts_exist(self):
        self.seed()
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        from test_phosphor import Client
        d = Client(r, w)
        await d.expect("Language")
        d.send("D")
        await d.expect("Auswahl")
        d.send("3")
        await d.expect("Handle")
        d.send("alice" + ENTER)
        await d.expect("Passwort")
        d.send("password1" + ENTER)
        await d.expect("beliebige Taste")
        d.send(" ")
        await d.expect("Hauptmen")
        d.send("F")
        await d.expect("Alle Dateien")
        await d.expect("Download-Warteschlange")


if __name__ == "__main__":
    unittest.main()
