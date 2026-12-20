"""bbs.json wird nur für den Besitzer lesbar geschrieben."""
import os
import stat
import tempfile
import unittest
from pathlib import Path

from phosphor.config import Config


class ConfigModeTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "keine Unix-Rechte")
    def test_saved_file_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config" / "bbs.json"
            Config().save(path)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            os.chmod(path, 0o664)                                   # eine ältere, offene Datei wird beim Speichern enger
            Config().save(path)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(Config.load(path).relay_port, 587)


if __name__ == "__main__":
    unittest.main()
