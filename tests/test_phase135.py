"""Sicherung: zweites Ziel, Dateiabgleich, eigener Befehl."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from phosphor import backup
from phosphor.config import Config


class TargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.other = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.other.cleanup)
        self.base = Path(self.tmp.name)
        self.target = Path(self.other.name).resolve()
        (self.base / "data" / "files" / "a").mkdir(parents=True)
        (self.base / "data" / "files" / "a" / "x.txt").write_text("eins")
        (self.base / "data" / "backups").mkdir()
        self.archive = self.base / "data" / "backups" / "phosphor-20260101-000000.tar.gz"
        self.archive.write_bytes(b"archiv")

    def test_target_must_exist_and_lie_outside(self):
        for bad in ("relativ", str(self.base / "data"), str(self.base.parent), str(self.target / "fehlt")):
            with self.assertRaises(backup.BackupError):
                backup.set_target(self.base, bad)
        self.assertEqual(backup.set_target(self.base, str(self.target)), str(self.target))
        self.assertTrue((self.target / backup.MARKER).is_file())
        self.assertEqual(backup.set_target(self.base, ""), "")

    def test_mirror_copies_only_changes_and_never_deletes(self):
        cfg = Config(backup_target=backup.set_target(self.base, str(self.target)))
        sources = backup.mirror_sources(self.base, [])
        first = backup.finish(self.base, self.archive, cfg, sources)
        self.assertEqual((first["target"]["ok"], first["target"]["copied"]), (True, 1))
        self.assertEqual((self.target / "files" / "a" / "x.txt").read_text(), "eins")
        self.assertTrue((self.target / self.archive.name).is_file())
        (self.base / "data" / "files" / "a" / "x.txt").unlink()
        (self.base / "data" / "files" / "a" / "y.txt").write_text("zwei")
        second = backup.finish(self.base, self.archive, cfg, sources)
        self.assertEqual(second["target"]["copied"], 1)
        self.assertTrue((self.target / "files" / "a" / "x.txt").exists())
        self.assertEqual(backup.read_status(self.base)["archive"], self.archive.name)

    def test_missing_target_writes_nothing(self):
        cfg = Config(backup_target=str(self.target))            # nie eingerichtet, wie ein nicht eingehängtes Laufwerk
        status = backup.finish(self.base, self.archive, cfg, backup.mirror_sources(self.base, []))
        self.assertFalse(status["target"]["ok"])
        self.assertTrue(backup.problems(status))
        self.assertEqual(os.listdir(str(self.target)), [])

    def test_command_gets_the_archive(self):
        out = self.target / "seen.txt"
        code = "import sys,pathlib;pathlib.Path(sys.argv[2]).write_text(sys.argv[1])"
        cfg = Config(backup_command='"%s" -c "%s" {file} "%s"' % (sys.executable, code, out.as_posix()))
        self.assertTrue(backup.finish(self.base, self.archive, cfg, [])["command"]["ok"])
        self.assertTrue(out.read_text().endswith(self.archive.name))
        self.assertFalse(backup.run_command("gibt-es-nicht-xyz", self.archive)["ok"])


if __name__ == "__main__":
    unittest.main()
