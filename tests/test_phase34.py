"""Ablage der Dateibereiche (Etappe A): Ordner je Bereich, Originalnamen, erlaubte Wurzeln, Umzug alter Dateien und Rückweg."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import filetools
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.storage import Storage, StorageError
from test_phase29 import make_instance


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(os.path.realpath(self.tmp.name))
        self.base = self.top / "bbs"
        (self.base / "data" / "files").mkdir(parents=True)
        self.db = Database(self.base / "data" / "bbs.db")
        self.user = self.db.create_user("chef", "h", level=255)
        self.games = self.db.create_file_area("games", "Games")
        self.tools = self.db.create_file_area("tools", "Tools")
        self.st = Storage(self.base, self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def area(self, aid):
        return next(a for a in self.db.all_areas("f") if a["id"] == aid)

    def legacy(self, area, name, data=b"x"):
        fid = self.db.add_file(area, name, "", len(data), name + str(area) + data.hex(), self.user)
        (self.base / "data" / "files" / str(fid)).write_bytes(data)
        return fid

    def new(self, area, name, data=b"x"):
        src = self.top / "src.tmp"
        src.write_bytes(data)
        fid = self.db.add_file(area, name, "", len(data), name + str(area) + data.hex(), self.user)
        return fid, self.st.place(fid, src, area, name)


class PlaceTests(Base):
    def test_new_file_lands_in_the_area_folder_under_its_own_name(self):
        fid, target = self.new(self.games, "Doom.ZIP", b"abc")
        self.assertEqual(target, self.base / "data" / "files" / "areas" / "games" / "Doom.ZIP")
        self.assertEqual(target.read_bytes(), b"abc")
        self.assertEqual(self.db.get_file(fid)["stored"], "data/files/areas/games/Doom.ZIP")     # relativ: die Instanz darf umziehen
        self.assertEqual(self.st.path({"id": fid}), target)

    def test_same_name_never_overwrites_and_case_counts_as_same(self):
        _, a = self.new(self.games, "a.zip", b"1")
        _, b = self.new(self.games, "A.ZIP", b"2")
        _, c = self.new(self.games, "a.zip", b"3")
        self.assertEqual(sorted(p.name for p in a.parent.iterdir()), ["A (2).ZIP", "a (3).zip", "a.zip"])
        self.assertEqual((a.read_bytes(), b.read_bytes(), c.read_bytes()), (b"1", b"2", b"3"))

    def test_name_without_extension(self):
        self.new(self.games, "readme", b"1")
        _, b = self.new(self.games, "readme", b"2")
        self.assertEqual(b.name, "readme (2)")

    def test_a_path_in_the_name_is_cut_off(self):
        _, t = self.new(self.games, "../../evil", b"1")
        self.assertEqual(t.parent, self.st.default_dir("games"))

    def test_legacy_rows_are_still_read_from_their_number(self):
        fid = self.legacy(self.games, "old.zip", b"old")
        self.assertEqual(self.st.path({"id": fid}).read_bytes(), b"old")
        self.assertTrue(self.st.available(self.db.get_file(fid)))

    def test_delete_removes_the_file_wherever_it_is(self):
        fid, t = self.new(self.games, "a.bin")
        self.st.delete(self.db.get_file(fid))
        self.assertFalse(t.exists())
        old = self.legacy(self.games, "b.bin")
        self.st.delete(self.db.get_file(old))
        self.assertFalse((self.base / "data" / "files" / str(old)).exists())


class PathRuleTests(Base):
    def test_empty_means_default(self):
        self.assertEqual(self.st.check_area_path("  ", self.games), "")

    def test_inside_data_files_is_fine_and_stored_relative(self):
        self.assertEqual(self.st.check_area_path("data/files/spiele", self.games), "data/files/spiele")

    def test_outside_needs_a_root(self):
        outside = str(self.top / "platte" / "spiele")
        for bad in (outside, "../x", "/etc", "config", "data", "data/files", "data/files/areas", "data/files/../../config"):
            with self.assertRaises(StorageError, msg=bad):
                self.st.check_area_path(bad, self.games)
        st = Storage(self.base, self.db, [str(self.top / "platte")])
        self.assertEqual(st.check_area_path(outside, self.games), outside)

    def test_roots_that_contain_the_instance_are_ignored(self):
        for root in ("/", str(self.top), str(self.base), "."):
            st = Storage(self.base, self.db, [root])
            with self.assertRaises(StorageError, msg=root):
                st.check_area_path(str(self.base / "config"), self.games)

    def test_symlinked_folder_pointing_outside_is_refused(self):
        (self.top / "geheim").mkdir()
        os.symlink(str(self.top / "geheim"), str(self.base / "data" / "files" / "link"))
        with self.assertRaises(StorageError):
            self.st.check_area_path("data/files/link", self.games)

    def test_two_areas_cannot_share_a_folder(self):
        self.db.update_area("f", self.games, path="data/files/eins")
        with self.assertRaises(StorageError):
            self.st.check_area_path("data/files/eins", self.tools)
        with self.assertRaises(StorageError):
            self.st.check_area_path("data/files/areas/games/../tools", self.games)      # Standardordner eines anderen
        self.assertEqual(self.st.check_area_path("data/files/eins", self.games), "data/files/eins")

    def test_a_file_stored_outside_the_roots_is_not_served(self):
        (self.top / "platte").mkdir()
        st = Storage(self.base, self.db, [str(self.top / "platte")])
        self.db.update_area("f", self.games, path=str(self.top / "platte"))
        src = self.top / "s"
        src.write_bytes(b"1")
        fid = self.db.add_file(self.games, "a.bin", "", 1, "h", self.user)
        st.place(fid, src, self.games, "a.bin")
        self.assertTrue(st.available(self.db.get_file(fid)))
        self.assertFalse(self.st.available(self.db.get_file(fid)))                       # Wurzel aus der Konfiguration genommen


class RenameMoveTests(Base):
    def test_rename_and_move_follow_on_disk(self):
        fid, t = self.new(self.games, "a.bin", b"1")
        filetools.rename_file(self.db, fid, name="b.bin", storage=self.st)
        self.assertEqual(self.st.path({"id": fid}).name, "b.bin")
        self.assertFalse(t.exists())
        filetools.rename_file(self.db, fid, name="B.bin", storage=self.st)               # nur Groß/Klein
        self.assertEqual(os.listdir(str(t.parent)), ["B.bin"])
        filetools.move_file(self.db, fid, self.tools, storage=self.st)
        self.assertEqual(self.st.path({"id": fid}), self.st.default_dir("tools") / "B.bin")

    def test_a_move_that_fails_changes_nothing(self):
        fid, t = self.new(self.games, "a.bin")
        (self.base / "data" / "files" / "areas" / "tools").write_bytes(b"im Weg")        # statt eines Ordners
        with self.assertRaises(ValueError):
            filetools.move_file(self.db, fid, self.tools, storage=self.st)
        self.assertEqual(self.db.get_file(fid)["area_id"], self.games)
        self.assertTrue(t.exists())


class CheckTests(Base):
    def test_missing_files_go_offline_and_come_back(self):
        fid, t = self.new(self.games, "a.bin", b"12")
        t.rename(t.with_name("weg"))
        self.assertEqual(self.st.check(), {"checked": 1, "offline": 1, "back": 0, "resized": 0})
        self.assertEqual(self.db.get_file(fid)["offline"], 1)
        t.with_name("weg").rename(t)
        t.write_bytes(b"12345")
        self.assertEqual(self.st.check(), {"checked": 1, "offline": 0, "back": 1, "resized": 1})
        self.assertEqual((self.db.get_file(fid)["offline"], self.db.get_file(fid)["size"]), (0, 5))


class RelocateTests(Base):
    def test_plan_is_a_dry_run(self):
        fid = self.legacy(self.games, "a.zip")
        items = self.st.plan()
        self.assertEqual([(i["id"], i["problem"]) for i in items], [(fid, "")])
        self.assertTrue(items[0]["target"].endswith("areas/games/a.zip"))
        self.assertTrue((self.base / "data" / "files" / str(fid)).exists())
        self.assertFalse((self.base / "data" / "files" / "areas").exists())

    def test_relocate_and_undo(self):
        a = self.legacy(self.games, "a.zip", b"1")
        b = self.legacy(self.games, "a.zip", b"22")
        c = self.legacy(self.tools, "c.txt", b"3")
        gone = self.legacy(self.tools, "weg.txt", b"4")
        (self.base / "data" / "files" / str(gone)).unlink()
        r = self.st.relocate()
        self.assertEqual((r["moved"], r["skipped"], r["failed"]), (3, 1, 0))
        self.assertTrue(Path(r["backup"]).is_file())
        d = self.base / "data" / "files" / "areas"
        self.assertEqual(sorted(p.name for p in (d / "games").iterdir()), ["a (2).zip", "a.zip"])
        self.assertEqual(self.st.path({"id": b}).read_bytes(), b"22")
        self.assertEqual(self.db.get_file(gone)["stored"], "")
        self.assertEqual(self.st.plan(), [i for i in self.st.plan() if i["problem"] == "fehlt"])
        u = self.st.undo(Path(r["journal"]))
        self.assertEqual((u["restored"], u["skipped"]), (3, 0))
        for fid in (a, b, c):
            self.assertEqual(self.db.get_file(fid)["stored"], "")
            self.assertTrue((self.base / "data" / "files" / str(fid)).is_file())

    def test_undo_does_not_touch_files_that_changed_since(self):
        a = self.legacy(self.games, "a.zip")
        r = self.st.relocate()
        filetools.rename_file(self.db, a, name="neu.zip", storage=self.st)
        u = self.st.undo(Path(r["journal"]))
        self.assertEqual((u["restored"], u["skipped"]), (0, 1))
        self.assertEqual(self.st.path({"id": a}).name, "neu.zip")

    def test_all_moves_files_to_the_new_area_folder(self):
        fid, _ = self.new(self.games, "a.bin")
        self.db.update_area("f", self.games, path="data/files/neu")
        self.assertEqual(self.st.plan(), [])                              # ohne --all bleiben einsortierte Dateien
        self.assertEqual(self.st.relocate(include_placed=True)["moved"], 1)
        self.assertEqual(self.st.path({"id": fid}), self.base / "data" / "files" / "neu" / "a.bin")


class GuiAndCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.data = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def test_gui_saves_and_validates_the_folder(self):
        r = self.data.write("area_save", {"kind": "f", "tag": "spiele", "name": "Spiele", "path": "data/files/spiele"})
        area = next(a for a in self.data.read("areas", {"kind": "f"})["areas"] if a["id"] == r["id"])
        self.assertEqual(area["path"], "data/files/spiele")
        self.assertTrue(area["dir"].endswith("spiele"))
        with self.assertRaises(ValueError):
            self.data.write("area_save", {"kind": "f", "tag": "boese", "name": "Böse", "path": "/etc"})
        self.assertNotIn("boese", [a["tag"] for a in self.data.read("areas", {"kind": "f"})["areas"]])     # nichts angelegt

    def test_gui_settings_take_folder_paths(self):
        from phosphor import gui
        from phosphor.config import Config
        self.assertTrue(all(len(f) == 6 for _, fs in gui.GROUPS for f in fs))
        cfg = gui.validate_config({"file_roots": "/Volumes/Platte, ~/bbs-dateien"}, Config())
        self.assertEqual(cfg.file_roots, ["/Volumes/Platte", "~/bbs-dateien"])
        self.assertEqual(gui.validate_config({"file_roots": ""}, Config()).file_roots, [])
        for bad in ("relativ/pfad", "/a\x07b"):
            with self.assertRaises(gui.ValidationError, msg=bad):
                gui.validate_config({"file_roots": bad}, Config())

    def cli(self, *args):
        p = subprocess.run([sys.executable, "-m", "phosphor", "files-relocate", "--dir", str(self.base)] + list(args),
                           cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def test_command_line_dry_run_apply_undo(self):
        db = Database(self.base / "data" / "bbs.db")
        area = db.all_areas("f")[0]
        user = db.list_users()[0]["id"]
        fid = db.add_file(area["id"], "alt.zip", "", 1, "h", user)
        db.close()
        old = self.base / "data" / "files" / str(fid)
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_bytes(b"1")
        code, out, err = self.cli()
        self.assertEqual(code, 0, err)
        self.assertIn("alt.zip", out)
        self.assertIn("--apply", out)
        self.assertTrue(old.exists())
        code, out, err = self.cli("--apply")
        self.assertEqual(code, 0, err)
        self.assertIn("1 verschoben", out)
        self.assertFalse(old.exists())
        journal = next((self.base / "data" / "backups").glob("umzug-*.jsonl"))
        code, out, err = self.cli("--undo", str(journal))
        self.assertEqual(code, 0, err)
        self.assertTrue(old.exists())


if __name__ == "__main__":
    unittest.main()
