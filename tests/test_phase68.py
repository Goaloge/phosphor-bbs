"""Textdateien in ZIP-Archiven lesen."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import files


class ZipTextTests(unittest.TestCase):
    def test_text_ansi_and_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.zip"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("lies.txt", "Zeile |12 eins\r\n\x1b[2Jzwei\x07\r\n")
                z.writestr("bild.ans", "\x1b[1;31mROT\x1b[0m\r\n")
                z.writestr("gross.txt", "x" * (files.ZIP_TEXT_MAX + 1))
                z.writestr("bin.doc", b"\0\1\2")
            text = files.zip_text(path, 0)
            self.assertNotIn("\x1b", "".join(text))
            self.assertIn("zwei", text[1])
            self.assertIn("ROT", files.zip_text(path, 1)[0])
            self.assertIsNone(files.zip_text(path, 2))
            self.assertIsNone(files.zip_text(path, 3))
            self.assertIsNone(files.zip_text(path, 9))


if __name__ == "__main__":
    unittest.main()
