"""Indexdateien wie FILES.BBS (Etappe C): Formate, automatische Erkennung, Aktualisieren und Wegräumen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import filetools, gui, indexfile
from phosphor.config import Config
from phosphor.db import Database
from phosphor.storage import Storage



def pc(name, size, date, text):
    return ("%-12s %8s  %-8s" % (name, size, date)).ljust(33) + text


class ParseTests(unittest.TestCase):
    def parse(self, text, **kw):
        return indexfile.parse(text, Config(**kw))

    def test_inline_with_continuation(self):
        text = "a.zip  Erste Zeile\n             zweite Zeile\nb.txt Notiz\n\n   verwaist\n\"mein spiel.exe\" Spiel\nohne\n"
        for fmt in ("auto", "inline"):
            self.assertEqual(self.parse(text, index_format=fmt),
                             {"a.zip": "Erste Zeile\nzweite Zeile", "b.txt": "Notiz", "mein spiel.exe": "Spiel", "ohne": ""})

    def test_pcboard_columns_and_pipe(self):
        text = pc("GAME.ZIP", "12345", "01-02-94", "Ein Spiel") + "\n" + " " * 31 + "| mehr davon\n"
        for fmt in ("auto", "pcboard"):
            self.assertEqual(self.parse(text, index_format=fmt), {"game.zip": "Ein Spiel\nmehr davon"}, fmt)

    def test_auto_skips_size_and_date_only_together(self):
        self.assertEqual(self.parse("a.zip 12,5k 2024-01-31 Text\nb.zip 3 Level zum Spielen\n"),
                         {"a.zip": "Text", "b.zip": "3 Level zum Spielen"})

    def test_gtpower(self):
        text = "TOOL.ARJ     999  03-04-93\n  | Ein Werkzeug\n  | zweite\n"
        for fmt in ("auto", "gtpower"):
            got = self.parse(text, index_format=fmt)["tool.arj"]
            self.assertTrue(got.endswith("Ein Werkzeug\nzweite"), got)
        self.assertEqual(self.parse(text, index_format="gtpower")["tool.arj"], "Ein Werkzeug\nzweite")

    def test_custom_and_wrap(self):
        self.assertEqual(self.parse("x.bin     abc\n  + def\n  nicht\n", index_format="custom", index_desc_first=11, index_desc_char="+"),
                         {"x.bin": "abc\ndef"})
        self.assertEqual(self.parse("x.bin Titel\n", index_format="custom", index_desc_first=-1), {"x.bin": ""})
        lines = self.parse("x.bin " + "wort " * 30, index_wrap=20)["x.bin"].split("\n")
        self.assertTrue(len(lines) == 4 and all(len(l) <= 20 for l in lines), lines)

    def test_paths_and_duplicates_are_ignored(self):
        self.assertEqual(self.parse("../x Böse\na\\b auch\ny.z erst\nY.Z dann\n"), {"y.z": "erst"})


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(os.path.realpath(self.tmp.name))
        (self.base / "data" / "files").mkdir(parents=True)
        self.db = Database(self.base / "data" / "bbs.db")
        self.user = self.db.create_user("chef", "h", level=255)
        self.area = self.db.create_file_area("games", "Games")
        self.st = Storage(self.base, self.db)
        self.dir = self.st.default_dir("games")
        self.dir.mkdir(parents=True)
        (self.dir / "a.bin").write_bytes(b"1")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def index(self, text, name="FILES.BBS"):
        (self.dir / name).write_bytes(text.encode("cp437"))

    def run_it(self, dry=False, **kw):
        return filetools.mass_upload(self.db, self.st, Config(**kw), self.user, dry_run=dry)

    def desc(self):
        return {f["name"]: f["description"] for f in self.db.list_files(self.area)}

    def test_descriptions_come_from_the_list_and_the_list_is_not_a_file(self):
        self.index("a.bin Grüße aus der Liste\n")
        report = self.run_it()
        self.assertEqual([(r["file"], r["source"]) for r in report], [("a.bin", "index")])
        self.assertEqual(self.desc(), {"a.bin": "Grüße aus der Liste"})
        self.assertTrue((self.dir / "FILES.BBS").exists())

    def test_other_index_names_are_configurable(self):
        self.index("a.bin Aus 00index\n", "00index.txt")
        self.run_it(index_files=["00index.txt"])
        self.assertEqual(self.desc(), {"a.bin": "Aus 00index"})

    def test_update_only_when_asked_and_preview_first(self):
        self.run_it()
        self.index("a.bin Neu aus der Liste\n")
        self.assertEqual(self.run_it(), [])
        report = self.run_it(dry=True, index_update=True)
        self.assertEqual([r["status"] for r in report], ["update"])
        self.assertEqual(self.desc(), {"a.bin": ""})
        self.run_it(index_update=True)
        self.assertEqual(self.desc(), {"a.bin": "Neu aus der Liste"})
        self.assertEqual(self.run_it(index_update=True), [])

    def test_a_complete_list_is_put_away_not_destroyed(self):
        self.index("a.bin Eins\nnoch.zip kommt noch\n")
        self.run_it(index_delete=True)
        self.assertTrue((self.dir / "FILES.BBS").exists())                  # noch.zip fehlt noch
        (self.dir / "noch.zip").write_bytes(b"kein zip")
        self.run_it(index_delete=True)
        self.assertTrue((self.dir / "FILES.BBS").exists())                  # abgelehnte Datei: Liste bleibt
        (self.dir / "noch.zip").unlink()
        self.index("a.bin Eins\n")
        self.run_it(dry=True, index_delete=True)
        self.assertTrue((self.dir / "FILES.BBS").exists())
        self.run_it(index_delete=True)
        self.assertFalse((self.dir / "FILES.BBS").exists())
        self.assertEqual(len(list((self.base / "data" / "backups").glob("index-games-*FILES.BBS"))), 1)


class SettingsTests(unittest.TestCase):
    def test_gui_validates_the_format(self):
        cfg = gui.validate_config({"index_format": "pcboard", "index_desc_first": "-1", "index_files": "files.bbs, 00index.txt"}, Config())
        self.assertEqual((cfg.index_format, cfg.index_desc_first, cfg.index_files), ("pcboard", -1, ["files.bbs", "00index.txt"]))
        for bad in ({"index_format": "wildcat"}, {"index_wrap": 5}, {"index_files": "a/b"}):
            with self.assertRaises(gui.ValidationError, msg=bad):
                gui.validate_config(bad, Config())


if __name__ == "__main__":
    unittest.main()
