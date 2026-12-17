"""Eine FILE_ID.DIZ bleibt ganz: alle Zeilen, volle Breite, Einrückungen."""
import unittest

from phosphor import descriptions
from phosphor.files import _row

DIZ = "\r\n\r\n    /\\  KIOSK  /\\\r\n\r\n" + "\r\n".join("Zeile %d %s" % (n, "x" * 45) for n in range(9)) + "\r\n\r\n"


class FullDizTests(unittest.TestCase):
    def test_nothing_is_cut(self):
        text = descriptions.clean(DIZ, True)
        lines = text.split("\n")
        self.assertEqual((lines[0], lines[1], len(lines)), ("    /\\  KIOSK  /\\", "", 11))
        self.assertTrue(lines[-1].startswith("Zeile 8") and lines[-1].endswith("x" * 45))
        row = _row(1, {"name": "a.zip", "size": 1, "uploaded": 0, "downloads": 0, "description": text}, False)
        self.assertEqual(len(row), 12)


if __name__ == "__main__":
    unittest.main()
