"""Farbige Dateibeschreibungen: ANSI, PCBoard und Synchronet werden zu Pipe-Codes, sonst bleibt alles Text."""
import unittest

from phosphor import colordesc, descriptions, files


class ImportTests(unittest.TestCase):
    def test_three_dialects(self):
        self.assertEqual(colordesc.from_any("@X0CRot"), "|16|12Rot")
        self.assertIn("|12Rot", colordesc.from_any("\x01h\x01rRot"))
        out = colordesc.from_any("\x1b[1;31mRot\x1b[0m und\x1b[5Cweit \x1b]0;x\x07\x1b[6n")
        self.assertIn("|12Rot", out)
        self.assertEqual(colordesc.strip(out).split("\n")[0].rstrip()[:16], "Rot und     weit")
        self.assertNotIn("\x1b", descriptions.clean(out, True))

    def test_clean_counts_visible_characters(self):
        text = descriptions.clean("|14" + "a" * 100, False)
        self.assertEqual(len(colordesc.strip(text)), descriptions.LINE_LEN)
        self.assertEqual(descriptions.clean("|12eins\nzwei", True), "|12eins\n|12zwei")


class ShowTests(unittest.TestCase):
    def test_only_colour_codes_act(self):
        line = colordesc.show("|14Gelb |CL |UN", 40)
        self.assertTrue(line.startswith("|07|14Gelb "))
        self.assertIn("|PICL |PIUN", line)
        self.assertNotIn("|14", colordesc.show("|14Gelb", 40, colour=False))

    def test_list_row(self):
        f = {"name": "a.zip", "size": 1, "uploaded": 0, "downloads": 0, "description": "|10Gruen"}
        self.assertIn("|08|10Gruen", files._row(1, f, False)[1])
        self.assertNotIn("|10Gruen", files._row(1, f, False, colour=False)[1])


if __name__ == "__main__":
    unittest.main()
