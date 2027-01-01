"""TIC-Beschreibungen im DOS-Zeichensatz; lange Tastenzeilen in Listen."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import listview, tic


class Cp437Test(unittest.TestCase):
    def test_art_in_the_description(self):
        raw = b"Area X\r\nFile a.zip\r\nCrc 00000001\r\nDesc \xdc\xdc\xdc\r\nLDesc   \xb1\xb0\xdf net\r\nLDesc \xdb\xdb\r\n"
        t = tic.parse(raw)
        self.assertEqual(t.desc, "▄▄▄")
        self.assertEqual(t.ldesc, ["  ▒░▀ net", "██"])
        self.assertIn(b"LDesc   \xb1\xb0\xdf net", tic.format_tic(t))

    def test_german_latin1_stays(self):
        t = tic.parse(b"Area X\r\nFile a.zip\r\nCrc 00000001\r\nDesc Gr\xfc\xdfe\r\n")
        self.assertEqual(t.desc, "Grüße")

    def test_long_key_line_wraps(self):
        hint = "Enter Info · Leertaste markiert · D Laden · A Queue · Z ZIP · V Ansehen · K Löschen · E Ändern"
        lines = listview._wrap(hint, 79)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(len(l) <= 79 for l in lines))
        self.assertIn("E Ändern", lines[1])


if __name__ == "__main__":
    unittest.main()
