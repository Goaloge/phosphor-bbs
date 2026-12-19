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


if __name__ == "__main__":
    unittest.main()
