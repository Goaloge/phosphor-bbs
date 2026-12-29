"""Massenupload: die vollständige ZIP-Prüfung ist abschaltbar."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import files


class ZipCheckTests(unittest.TestCase):
    def test_damaged_member_only_found_by_full_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            z = Path(tmp) / "a.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("FILE_ID.DIZ", "Titel")
                zf.writestr("data.bin", b"A" * 100)
            z.write_bytes(z.read_bytes().replace(b"A" * 100, b"B" * 100))     # Inhalt passt nicht mehr zur Prüfsumme
            self.assertFalse(files._inspect_zip(z)[0])
            self.assertEqual(files._inspect_zip(z, False), (True, "Titel"))
            z.write_bytes(b"kein zip")
            self.assertFalse(files._inspect_zip(z, False)[0])


if __name__ == "__main__":
    unittest.main()
