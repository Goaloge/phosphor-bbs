"""DOS-Door automatisch installieren."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import door_install


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.base = self.root / "inst"
        self.base.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def zip(self, *names):
        self.count = getattr(self, "count", 0) + 1
        p = self.root / ("game%d.zip" % self.count)
        with zipfile.ZipFile(p, "w") as z:
            for n in names:
                z.writestr(n, "x")
        return str(p)

    def test_zip_with_subfolder_becomes_a_door(self):
        r = door_install.install(self.base, self.zip("lord/SETUP.EXE", "lord/START.BAT", "lord/LORD.EXE", "lord/BNU.COM"), "LORD", "l")
        self.assertEqual((r["start"], r["setup"], r["fossil"]), ("START.BAT", "SETUP.EXE", "BNU.COM"))
        door = json.loads((self.base / "config" / "doors.json").read_text())[0]
        self.assertEqual((door["key"], door["dos_command"], Path(door["dos_dir"]).name), ("L", "BNU.COM\ncall START.BAT", "lord"))

    def test_refused_and_cleaned_up(self):
        for source, key in ((self.zip("../evil.bat"), "A"), (self.zip("readme.txt"), "B"), ("", "C"), (self.zip("a.exe"), "AB")):
            with self.assertRaises(ValueError):
                door_install.install(self.base, source, "Spiel", key)
        self.assertFalse((self.base / "doors" / "spiel").exists())
        self.assertFalse((self.root / "evil.bat").exists())
        door_install.install(self.base, self.zip("game.exe"), "Spiel", "A")
        with self.assertRaises(ValueError):
            door_install.install(self.base, self.zip("game.exe"), "Anderes", "a")


if __name__ == "__main__":
    unittest.main()
