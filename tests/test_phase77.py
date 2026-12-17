"""DOS-Door-Ordner relativ zur Instanz, damit Sicherungen auf andere Rechner umziehen."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.doors import game_dir


class GameDirTests(unittest.TestCase):
    def test_relative_absolute_and_moved(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            game = base / "doors" / "lord"
            game.mkdir(parents=True)
            self.assertEqual(game_dir("doors/lord", base), game)
            self.assertEqual(game_dir(str(game), base), game)
            self.assertEqual(game_dir("/Users/x/bbs/instance/doors/lord", base), game)      # Sicherung vom Mac
            self.assertEqual(game_dir(r"C:\bbs\instance\doors\lord", base), game)           # Sicherung von Windows
            self.assertFalse(game_dir("/anderswo/spiel", base).is_dir())
            self.assertFalse(game_dir("/nirgends/doors/../lord", base).is_dir())


if __name__ == "__main__":
    unittest.main()
