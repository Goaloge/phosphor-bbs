"""Auswahldialog für Ordner und Dateien in der Steuer-Oberfläche."""
import tempfile
import unittest
from pathlib import Path

from phosphor.gui_admin import Data


class BrowseTests(unittest.TestCase):
    def test_lists_folders_and_files_by_mode(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            (base / "Spiele").mkdir()
            (base / ".geheim").mkdir()
            (base / "a.zip").write_bytes(b"x")
            (base / "b.txt").write_bytes(b"x")
            browse = lambda **kw: Data(base).write("browse", kw)
            names = lambda r, k: [e["name"] for e in r[k]]
            r = browse(path=str(base))
            self.assertEqual((names(r, "dirs"), names(r, "files"), r["parent"]), (["Spiele"], [], str(base.parent)))
            self.assertEqual(names(browse(path=str(base), mode="zip"), "files"), ["a.zip"])
            self.assertEqual(names(browse(path=str(base), mode="file"), "files"), ["a.zip", "b.txt"])
            self.assertEqual(browse(path="Spiele")["path"], str(base / "Spiele"))             # relativ zur Instanz
            self.assertEqual(browse(path=str(base / "gibt" / "es" / "nicht"))["path"], str(base))
            self.assertTrue(browse(path="")["places"])


if __name__ == "__main__":
    unittest.main()
