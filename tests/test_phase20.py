"""Sysop-Dateiwerkzeuge: Mass-Import aus import/, Name und Beschreibung ändern, Dateien verschieben."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import io
import os
import shlex
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.storage import Storage
from phosphor import auth, filetools
from phosphor.config import Config
from phosphor.db import Database
from phosphor.server import BBSServer
from test_phase5a import Base, ENTER
from test_phase9 import put_file


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


class ImportCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.imp = filetools.import_dir(self.base)
        self.imp.mkdir()
        (self.base / "files").mkdir()
        self.db = Database(self.base / "t.db")
        self.sysop = self.db.create_user("chef", "h", level=255)
        self.area = self.db.file_area_by_tag("uploads") or self.db.all_areas("f")[0]
        self.other = self.db.create_file_area("games", "Games")
        self.cfg = Config(file_max_mb=1)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def put(self, rel, data=b"data", mode="wb"):
        p = self.imp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def run_import(self, default=None):
        cands = filetools.find_files(self.base)
        filetools.prepare(self.cfg, cands)
        return {r["name"]: r for r in filetools.commit(self.db, Storage(self.base, self.db), cands, self.sysop, default)}

    def test_find_files_ignores_hidden_links_sidecars_and_deep_folders(self):
        self.put("loose.zip")
        self.put("games/a.bin")
        self.put(".hidden")
        self.put("loose.zip.desc", b"beschreibung")
        self.put("games/deeper/x.bin")
        self.put("games/.secret")
        (self.base / "outside.txt").write_bytes(b"geheim")
        os.symlink(str(self.base / "outside.txt"), str(self.imp / "link.txt"))
        os.symlink(str(self.base), str(self.imp / "dirlink"))
        found = {(c.area_tag, c.path.name) for c in filetools.find_files(self.base)}
        self.assertEqual(found, {(None, "loose.zip"), ("games", "a.bin")})

    def test_nothing_without_an_import_folder(self):
        self.imp.rmdir()
        self.assertEqual(filetools.find_files(self.base), [])

    def test_import_moves_files_with_descriptions_and_areas(self):
        self.put("games/doom.zip", make_zip([("FILE_ID.DIZ", b"Great game\r\nBy id"), ("a.txt", b"x")]))
        self.put("games/note.txt", b"hello")
        self.put("games/note.txt.desc", b"Eine Notiz\n\nzweite Zeile\x07")
        self.put("loose.bin", b"loose data")
        res = self.run_import(default=self.area)
        self.assertEqual({k: v["status"] for k, v in res.items()}, {"doom.zip": "ok", "note.txt": "ok", "loose.bin": "ok"})
        doom = self.db.get_file(res["doom.zip"]["id"])
        self.assertEqual((doom["area_id"], doom["description"], doom["status"]), (self.other, "Great game\nBy id", "ok"))
        note = self.db.get_file(res["note.txt"]["id"])
        self.assertEqual(note["description"], "Eine Notiz\nzweite Zeile")
        self.assertEqual(self.db.get_file(res["loose.bin"]["id"])["area_id"], self.area["id"])
        for r in res.values():
            stored = Storage(self.base, self.db).path(r)
            self.assertTrue(stored.is_file())
            self.assertEqual(stored.name, self.db.get_file(r["id"])["name"])                  # Originalname auf der Platte
        self.assertEqual([p.name for p in self.imp.rglob("*") if p.is_file()], [])        # Originale und .desc sind weg
        self.assertEqual(self.db.get_file(note["id"])["uploader"], "chef")

    def test_skips_and_reasons(self):
        self.put("games/empty.bin", b"")
        self.put("games/big.bin", b"x" * (1024 * 1024 + 1))
        self.put("games/broken.zip", b"PK this is not a zip")
        self.put("games/ok.bin", b"fine")
        self.put("nowhere/x.bin", b"orphan")
        self.put("loose.bin", b"no default")
        res = self.run_import()
        self.assertEqual({k: v["status"] for k, v in res.items()},
                         {"empty.bin": "empty", "big.bin": "toobig", "broken.zip": "zip", "ok.bin": "ok",
                          "x.bin": "noarea", "loose.bin": "noarea"})
        left = sorted(p.relative_to(self.imp).as_posix() for p in self.imp.rglob("*") if p.is_file())
        self.assertEqual(left, ["games/big.bin", "games/broken.zip", "games/empty.bin", "loose.bin", "nowhere/x.bin"])

    def test_duplicates_are_skipped_even_inside_one_run(self):
        self.put("games/one.bin", b"same")
        self.put("games/two.bin", b"same")
        res = self.run_import()
        self.assertEqual(sorted(v["status"] for v in res.values()), ["dup", "ok"])
        self.put("games/again.bin", b"same")
        self.assertEqual(self.run_import()["again.bin"]["status"], "dup")

    def test_area_folder_names_are_matched_without_case(self):
        self.put("GAMES/up.bin", b"abc")
        self.assertEqual(self.run_import()["up.bin"]["status"], "ok")

    def test_scan_command_can_reject_files(self):
        self.put("games/virus.bin", b"abc")
        self.cfg.scan_command = "%s -c %s {file}" % (shlex.quote(sys.executable), shlex.quote("import sys; sys.exit(1)"))
        self.assertEqual(self.run_import()["virus.bin"]["status"], "scan")
        self.cfg.scan_command = "%s -c %s {file}" % (shlex.quote(sys.executable), shlex.quote("import sys; sys.exit(0)"))
        self.assertEqual(self.run_import()["virus.bin"]["status"], "ok")
        self.cfg.scan_command = "/does/not/exist {file}"
        self.put("games/other.bin", b"def")
        self.assertEqual(self.run_import()["other.bin"]["status"], "scan")

    def test_file_names_are_cleaned(self):
        self.put("games/we ird|15naäme;rm.bin", b"abc")
        name = next(iter(self.run_import()))
        self.assertNotIn("|", name)
        self.assertNotIn(";", name)

    def test_run_is_capped(self):
        old = filetools.MAX_FILES
        filetools.MAX_FILES = 3
        try:
            for i in range(6):
                self.put("games/f%d.bin" % i, b"data%d" % i)
            self.assertEqual(len(filetools.find_files(self.base)), 3)
        finally:
            filetools.MAX_FILES = old

    def test_rename_and_move(self):
        fid = self.db.add_file(self.area["id"], "old.bin", "alt", 3, "sha1", self.sysop, "ok")
        f = filetools.rename_file(self.db, fid, name="../../etc/new|name.bin", description="Zeile eins\n\nZeile zwei\x07\nz3\nz4\nz5")
        self.assertEqual(f["name"], "new_name.bin")
        self.assertEqual(f["description"], "Zeile eins\nZeile zwei\nz3\nz4")
        self.assertEqual(filetools.rename_file(self.db, fid)["name"], "new_name.bin")                       # nichts geändert
        self.assertEqual(filetools.rename_file(self.db, fid, description="")["description"], "")
        self.assertEqual(filetools.move_file(self.db, fid, self.other)["area_id"], self.other)
        for bad in (lambda: filetools.rename_file(self.db, 999), lambda: filetools.move_file(self.db, fid, 999),
                    lambda: filetools.move_file(self.db, 999, self.other), lambda: self.db.update_file(fid, sha256="x"),
                    lambda: self.db.update_file(fid)):
            with self.assertRaises(ValueError):
                bad()


class ImportFlowTests(Base):
    config_kw = {"ratio_enabled": False}

    async def sysop_menu(self, c):
        c.send("S")
        await c.expect("Sysop")

    def drop(self, rel, data):
        p = filetools.import_dir(self.base) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    async def test_sysop_imports_from_the_menu(self):
        area2 = self.db.create_file_area("games", "Games")
        self.drop("games/doom.bin", b"doom data")
        self.drop("loose.txt", b"loose")
        self.drop("games/empty.bin", b"")
        c = await self.telnet_login("sysop")
        await self.sysop_menu(c)
        c.send("J")
        await c.expect("3 file(s) found, 1 of them loose")
        await c.expect("Area for the loose files")
        c.send(str(1 + [a["name"] for a in self.db.all_areas("f")].index("Games")) + ENTER)     # lose Dateien nach Games
        await c.expect("Import now?")
        c.send("y")
        await c.expect("+ doom.bin")
        await c.expect("- empty.bin")
        await c.expect("(empty)")
        await c.expect("+ loose.txt")
        await c.expect("2 imported, 1 skipped")
        files = {f["name"]: f["area_id"] for f in self.db.master_files(255, self.sysop)}
        self.assertEqual(files, {"doom.bin": area2, "loose.txt": area2})
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Sysop")
        c.send("J")
        await c.expect("1 file(s) found, 0 of them loose")                                      # nur die leere Datei bleibt liegen
        await c.expect("Import now?")
        c.send("n")

    async def test_import_can_be_declined(self):
        self.drop("a.bin", b"abc")
        c = await self.telnet_login("sysop")
        await self.sysop_menu(c)
        c.send("J")
        await c.expect("Area for the loose files")
        c.send(ENTER)
        await c.expect("Import now?")
        c.send("n")
        await asyncio_sleep()
        self.assertEqual(self.db.master_files(255, self.sysop), [])
        self.assertTrue((filetools.import_dir(self.base) / "a.bin").exists())

    async def test_edit_and_move_in_the_file_list(self):
        area2 = self.db.create_file_area("games", "Games")
        f1 = put_file(self, self.db, 1, "one.bin", b"1111", self.sysop)
        f2 = put_file(self, self.db, 1, "two.bin", b"2222", self.sysop)
        c = await self.telnet_login("sysop")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("Sysop: [E]dit")
        await c.expect("[Q]uit")
        c.send("E")
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("New name")
        c.send("renamed.bin" + ENTER)
        await c.expect("New description")
        c.send("A nice file" + ENTER)
        await c.expect("Saved.")
        await c.expect("renamed.bin")
        await c.expect("[Q]uit")
        self.assertEqual((self.db.get_file(f1)["name"], self.db.get_file(f1)["description"]), ("renamed.bin", "A nice file"))
        c.send("M")
        await c.expect("File number(s)")
        c.send("1" + ENTER)
        await c.expect("Move to:")
        await c.expect("Games")
        c.send(str(1 + [a["name"] for a in self.db.all_areas("f")].index("Games")) + ENTER)
        await c.expect("1 file(s) moved to \"Games\"")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_file(f1)["area_id"], area2)
        self.assertEqual(self.db.get_file(f2)["area_id"], 1)
        c.send("E")                                                                             # nach dem Verschieben ist two.bin Nr. 1
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("New name")
        c.send(ENTER)
        await c.expect("New description")
        c.send("-" + ENTER)
        await c.expect("Saved.")
        self.assertEqual((self.db.get_file(f2)["name"], self.db.get_file(f2)["description"]), ("two.bin", ""))

    async def test_normal_users_get_no_sysop_tools(self):
        f1 = put_file(self, self.db, 1, "one.bin", b"1111", self.sysop)
        c = await self.telnet_login("alice")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        self.assertNotIn("Sysop: [E]dit", c.buf)
        c.send("E")
        c.send("M")
        await asyncio_sleep()
        self.assertEqual(self.db.get_file(f1)["name"], "one.bin")
        c.send("Q")


async def asyncio_sleep():
    import asyncio
    await asyncio.sleep(0.4)


class ImportCliTests(unittest.TestCase):
    def test_cli_import(self):
        from phosphor import __main__ as cli
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            args = type("A", (), {"dir": d, "area": ""})()
            self.assertEqual(cli.cmd_import_files(args), 1)                                      # keine Instanz
            (base / "config").mkdir()
            Config().save(base / "config" / "bbs.json")
            server = BBSServer(base)
            server.db.create_user("chef", auth.hash_password("pw123456"), level=255)
            server.db.create_file_area("games", "Games")
            server.db.close()
            self.assertEqual(cli.cmd_import_files(args), 0)                                      # nichts zu tun
            imp = filetools.import_dir(base)
            (imp / "games").mkdir(parents=True)
            (imp / "games" / "a.bin").write_bytes(b"abc")
            (imp / "loose.bin").write_bytes(b"xyz")
            self.assertEqual(cli.cmd_import_files(args), 0)
            args.area = "nope"
            self.assertEqual(cli.cmd_import_files(args), 1)
            args.area = "games"
            self.assertEqual(cli.cmd_import_files(args), 0)
            server = BBSServer(base)
            try:
                names = sorted(f["name"] for f in server.db.master_files(255, 1))
            finally:
                server.db.close()
            self.assertEqual(names, ["a.bin", "loose.bin"])                                      # lose Datei kam im zweiten Lauf mit --area


if __name__ == "__main__":
    unittest.main()
