"""Mass-Upload aus den Bereichsordnern (Etappe B) und Beschreibungsquellen (Etappe D)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import descriptions, filetools, maintenance
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.storage import Storage
from test_phase29 import make_instance
from test_phase5a import Base as ServerBase, ENTER


def make_zip(path, members, comment=b""):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members:
            zf.writestr(name, data)
        zf.comment = comment


class DescriptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_character_sets(self):
        self.assertEqual(descriptions.decode("Grüße".encode("utf-8")), "Grüße")
        self.assertEqual(descriptions.decode("Grüße".encode("cp437")), "Grüße")
        self.assertEqual(descriptions.decode("Grüße für alle".encode("latin-1")), "Grüße für alle")
        self.assertEqual(descriptions.decode(b"\xda\xc4\xc4\xbf Box"), "┌──┐ Box")
        self.assertEqual(descriptions.decode(b"text\x1aSAUCE00"), "text")

    def test_clean_removes_codes_and_limits(self):
        self.assertEqual(descriptions.clean("\x1b[1;31mRot\x1b[0m |12und @X0Fbunt\x07\x1b]0;x\n\n  zwei"),
                         "|12Rot und |15bunt]0;x|16|07\n|15zwei|16|07")          # Farben bleiben, anderes nicht
        out = descriptions.clean("\n".join(["x" * 100] * 9))
        self.assertEqual(out.split("\n"), ["x" * 60] * 4)

    def test_order_of_sources(self):
        z = self.dir / "a.zip"
        make_zip(z, [("sub/FILE_ID.DIZ", "aus diz"), ("DESC.SDI", "aus sdi\nzweite")], b"aus kommentar")
        (self.dir / "DESCRIPT.ION").write_bytes(b'a.zip aus ion\r\n')
        (self.dir / "a.zip.desc").write_text("aus beiwerk")
        for want in (("aus beiwerk", "desc"), ("aus diz", "file_id"), ("aus sdi", "desc_sdi"), ("aus ion", "descript_ion"),
                     ("aus kommentar", "comment")):
            order = list(descriptions.SOURCES)[list(descriptions.SOURCES).index(want[1]):]
            self.assertEqual(descriptions.describe(z, order), want)
        self.assertEqual(descriptions.describe(z, []), ("", ""))
        self.assertEqual(descriptions.describe(z, ["comment", "desc"]), ("aus kommentar", "comment"))

    def test_descript_ion_with_quotes_and_program_data(self):
        (self.dir / "descript.ion").write_bytes(b'"Mein Spiel.exe" Ein Spiel\r\nB.TXT Notiz\x04\xc2zusatz\r\nkaputt\r\n')
        self.assertEqual(descriptions.read_descript_ion(self.dir), {"mein spiel.exe": "Ein Spiel", "b.txt": "Notiz"})

    def test_an_upload_is_only_described_by_its_content(self):
        tmp = self.dir / "upload.tmp"
        make_zip(tmp, [("file_id.diz", "innen")])
        (self.dir / "upload.tmp.desc").write_text("fremd")
        self.assertEqual(descriptions.describe(tmp, name="x.zip"), ("innen", "file_id"))

    def test_broken_archives_are_harmless(self):
        bad = self.dir / "b.zip"
        bad.write_bytes(b"PK\x03\x04kaputt")
        self.assertEqual(descriptions.describe(bad), ("", ""))


class MassUploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(os.path.realpath(self.tmp.name))
        (self.base / "data" / "files").mkdir(parents=True)
        self.db = Database(self.base / "data" / "bbs.db")
        self.user = self.db.create_user("chef", "h", level=255)
        self.games = self.db.create_file_area("games", "Games")
        self.st = Storage(self.base, self.db)
        self.cfg = Config(file_max_mb=1)
        self.dir = self.st.default_dir("games")
        self.dir.mkdir(parents=True)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def put(self, name, data=b"x"):
        p = self.dir / name
        p.write_bytes(data)
        return p

    def run_it(self, **kw):
        return {r["file"]: r for r in filetools.mass_upload(self.db, self.st, self.cfg, self.user, **kw)}

    def test_dry_run_changes_nothing(self):
        self.put("a.bin")
        self.assertEqual(self.run_it(dry_run=True)["a.bin"]["status"], "ok")
        self.assertEqual(self.db.list_files(self.games), [])
        self.assertEqual(os.listdir(str(self.dir)), ["a.bin"])

    def test_files_are_added_where_they_are_and_only_once(self):
        p = self.put("Doom.zip", b"")
        make_zip(p, [("FILE_ID.DIZ", "Das Spiel")])
        self.put("note.txt", b"n")
        (self.dir / "descript.ion").write_bytes(b"note.txt Eine Notiz\n")
        self.put("files.bbs", b"liste")
        self.put(".versteckt")
        res = self.run_it()
        self.assertEqual(sorted(res), ["Doom.zip", "note.txt"])                       # Indexdateien werden nicht eingetragen
        rows = {f["name"]: f for f in self.db.list_files(self.games)}
        self.assertEqual((rows["Doom.zip"]["description"], rows["note.txt"]["description"]), ("Das Spiel", "Eine Notiz"))
        self.assertEqual(self.st.path(rows["Doom.zip"]), p)
        self.assertEqual(self.run_it(), {})

    def test_reasons_and_large_files_from_the_sysop(self):
        self.put("leer.bin", b"")
        self.put("eins.bin", b"gleich")
        self.put("zwei.bin", b"gleich")
        self.put("kaputt.zip", b"kein zip")
        self.put("gross.bin", b"x" * (2 * 1024 * 1024))
        res = self.run_it()
        self.assertEqual({k: v["status"] for k, v in res.items()},
                         {"leer.bin": "empty", "eins.bin": "ok", "zwei.bin": "dup", "kaputt.zip": "zip", "gross.bin": "ok"})
        self.assertTrue((self.dir / "zwei.bin").exists())

    def test_unsafe_and_long_names_are_renamed_keeping_the_extension(self):
        self.put("böse|name.bin", b"1")
        self.put("y" * 100 + ".zip.txt", b"2")
        self.run_it()
        names = sorted(f["name"] for f in self.db.list_files(self.games))
        self.assertEqual(names[0], "b_se_name.bin")
        self.assertEqual((len(names[1]), names[1][-4:]), (80, ".txt"))
        self.assertEqual(sorted(os.listdir(str(self.dir))), names)

    def test_settings_uploader_placeholder_ignore_and_age(self):
        other = self.db.create_user("Bote", "h", level=10)
        self.cfg = Config(import_uploader="bote", import_no_desc="Keine Beschreibung", import_ignore=["*.nfo"])
        self.put("a.bin", b"1")
        self.put("b.nfo", b"2")
        self.assertEqual(self.run_it(min_age=60), {})                                 # gerade erst geschrieben
        os.utime(str(self.dir / "a.bin"), (time.time() - 120,) * 2)
        self.run_it(min_age=60)
        f = self.db.list_files(self.games)[0]
        self.assertEqual((f["name"], f["uploader_id"], f["description"]), ("a.bin", other, "Keine Beschreibung"))

    def test_links_are_ignored(self):
        (self.base / "geheim").write_bytes(b"g")
        os.symlink(str(self.base / "geheim"), str(self.dir / "link.bin"))
        self.assertEqual(self.run_it(), {})

    def test_the_import_folder_does_not_take_index_files(self):
        inbox = self.base / "import" / "games"
        inbox.mkdir(parents=True)
        (inbox / "a.bin").write_bytes(b"1")
        (inbox / "DESCRIPT.ION").write_bytes(b"a.bin aus der Liste\n")
        cands = filetools.find_files(self.base, self.cfg.import_ignore)
        self.assertEqual([c.path.name for c in cands], ["a.bin"])
        filetools.prepare(self.cfg, cands)
        self.assertEqual(cands[0].desc, "aus der Liste")


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        db = Database(self.base / "data" / "bbs.db")
        area = db.all_areas("f")[0]
        self.tag, self.area = area["tag"], area["id"]
        self.dir = Storage(self.base, db).default_dir(self.tag)
        db.close()
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "neu.bin").write_bytes(b"1")

    def tearDown(self):
        self.tmp.cleanup()

    def count(self):
        db = Database(self.base / "data" / "bbs.db")
        try:
            return len(db.list_files(self.area))
        finally:
            db.close()

    def test_gui_preview_then_add(self):
        data = Data(self.base)
        r = data.write("mass_upload", {"dry_run": True})
        self.assertEqual((r["ok"], self.count()), (1, 0))
        r = data.write("mass_upload", {"dry_run": False})
        self.assertEqual((r["ok"], self.count()), (1, 1))

    def test_command_line(self):
        def cli(*args):
            p = subprocess.run([sys.executable, "-m", "phosphor", "mass-upload", "--dir", str(self.base)] + list(args),
                               cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            return p.returncode, p.stdout + p.stderr
        self.assertEqual(cli("--area", "gibtsnicht")[0], 1)
        code, out = cli("--dry-run")
        self.assertIn("würde eingetragen", out)
        self.assertEqual((code, self.count()), (0, 0))
        code, out = cli("--area", self.tag)
        self.assertEqual((code, self.count()), (0, 1), out)


class MenuAndJobTests(ServerBase):
    async def test_sysop_menu_and_scheduled_job(self):
        area = self.server.db.all_areas("f")[0]
        folder = self.server.storage.area_dir(area)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "platte.bin").write_bytes(b"von der platte")
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        c.send("E")
        await c.expect("platte.bin")
        await c.expect("Add them now?")
        c.send("Y")
        await c.expect("1 ")
        self.assertEqual([f["name"] for f in self.server.db.list_files(area["id"])], ["platte.bin"])
        (folder / "nachts.bin").write_bytes(b"nachts")
        os.utime(str(folder / "nachts.bin"), (time.time() - 300,) * 2)
        self.server.config.massupload_time = "02:00"
        self.assertIn("massupload", self.server.scheduler.due("02:00", "2030-01-01"))
        self.assertIn("1 files added", await maintenance.run_job(self.server, "massupload"))


if __name__ == "__main__":
    unittest.main()
