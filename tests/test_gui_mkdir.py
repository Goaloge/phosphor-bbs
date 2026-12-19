"""0.68.1: Im Auswahldialog einen neuen Ordner anlegen."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import gui_admin, gui_browse


class Tests(unittest.TestCase):
    def test_make_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = gui_browse.make_dir(Path(tmp), tmp, " Spiele ")
            self.assertTrue(Path(made).is_dir())
            self.assertEqual(Path(made).name, "Spiele")
            for parent, name in ((tmp, "Spiele"), (tmp, "a/b"), (tmp, ".."), (tmp, ""), (tmp + "/nix", "x"), ("relativ", "x")):
                with self.assertRaises(ValueError):
                    gui_browse.make_dir(Path(tmp), parent, name)
            self.assertIn("make_dir", gui_admin.Data.WRITES)

    def test_allow_root(self):
        from phosphor.config import Config
        with tempfile.TemporaryDirectory() as tmp:
            base, disk = Path(tmp) / "bbs", Path(tmp) / "platte"
            disk.mkdir()
            Config().save(base / "config" / "bbs.json")
            data = gui_admin.Data(base)
            self.assertFalse(data.write("browse", {"path": str(disk), "area": True})["allowed"])
            data.write("allow_root", {"path": str(disk)})
            self.assertTrue(data.write("browse", {"path": str(disk), "area": True})["allowed"])
            for bad in (tmp, str(base), "/", "/etc", "relativ", str(disk / "nix")):
                with self.assertRaises(ValueError):
                    data.write("allow_root", {"path": bad})


if __name__ == "__main__":
    unittest.main()
