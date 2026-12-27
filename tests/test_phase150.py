"""Bereichsliste: die Namensspalte wächst mit langen Namen, die Überschrift wächst mit."""
import unittest

from phosphor.tree import name_width, widen


class NameColumnTests(unittest.TestCase):
    def test_width(self):
        self.assertEqual(name_width(["kurz"], 80), 22)
        self.assertEqual(name_width(["[+] CD: Night Owls CD-ROM - 004"], 80), 31)
        self.assertEqual(name_width(["x" * 60], 80), 39)
        self.assertEqual(name_width(["x" * 60], 40), 22)

    def test_header_keeps_its_columns(self):
        head = "|08 #  Bereich                  Dat.    Neu"
        self.assertEqual(widen(head, 3).index("Dat."), head.index("Dat.") + 3)
        self.assertEqual(widen(head, 0), head)


if __name__ == "__main__":
    unittest.main()
