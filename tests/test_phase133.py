"""Protokoll im Steuer-Fenster: alle Protokolldateien der Instanz, nur innerhalb der Instanz."""
import os
import tempfile
import unittest
from pathlib import Path

from phosphor.gui import log_files


class LogFilesTests(unittest.TestCase):
    def test_finds_logs_and_stays_inside(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            base = Path(tmp)
            (base / "data" / "logs").mkdir(parents=True)
            (base / "doors" / "umrc").mkdir(parents=True)
            (base / "doors" / "umrc" / "umrc.log").write_text("x")
            (base / "doors" / "umrc" / "readme.txt").write_text("x")
            (base / "data" / "logs" / "bbs.log").write_text("x")
            (base / "data" / "logs" / "web.log").write_text("x")
            (base / "data" / "logs" / "bbs.log.1").write_text("x")           # rotiert: kein eigener Eintrag
            Path(outside, "geheim.log").write_text("x")
            os.symlink(Path(outside, "geheim.log"), base / "data" / "logs" / "link.log")
            found = log_files(base)
            self.assertEqual(list(found)[:4], ["bbs", "audit", "run", "fidopoll"])
            self.assertIn("doors/umrc/umrc.log", found)
            self.assertIn("data/logs/web.log", found)
            self.assertNotIn("doors/umrc/readme.txt", found)
            self.assertNotIn("data/logs/bbs.log", found)                      # steckt schon als „bbs“ drin
            self.assertFalse([k for k in found if "link" in k or "geheim" in k])


if __name__ == "__main__":
    unittest.main()
