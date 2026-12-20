"""Dateilisten: Namensspalte nach Fensterbreite, lange Namen in der Mitte gekürzt."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import files, listview                    # noqa: E402

LONG = "B.A.T. (1990)(UBI Soft)[cr QTX](Disk 1 of 2).adf"


def row(name, n=1):
    return {"name": name, "size": 901120, "uploaded": 1797700000, "downloads": 0, "description": "", "area_name": "x"}


class NameWidthTests(unittest.TestCase):
    def test_middle_is_shortened(self):
        short = files.fit_name(LONG, 42)
        self.assertEqual(len(short), 42)
        self.assertTrue(short.startswith("B.A.T. (1990)") and short.endswith("(Disk 1 of 2).adf"), short)
        self.assertEqual(files.fit_name("kurz.zip", 42), "kurz.zip")

    def test_row_fits_the_window(self):
        for term, rows in ((80, [row(LONG)] * 1605), (132, [row(LONG)]), (80, [row("a.zip")])):
            width, digits = files._name_width(term, rows, 6), max(3, len(str(len(rows))))
            line = files._lb_row(len(rows), rows[0], False, True, width, digits)[0]
            self.assertLessEqual(listview.visible_len(line), term - 5)
        self.assertEqual(files._name_width(132, [row(LONG)], 6), len(LONG))


if __name__ == "__main__":
    unittest.main()
