"""Verwaiste DOSBox-Prozesse: nur die der eigenen Instanz werden beim Start beendet."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from phosphor import doors


@unittest.skipIf(os.name == "nt", "nur macOS/Linux")
class StaleDosTests(unittest.TestCase):
    def test_only_own_processes(self):
        with tempfile.TemporaryDirectory() as own, tempfile.TemporaryDirectory() as other:
            def fake(base):
                conf = str(Path(base).resolve() / "door-1-1" / "dosbox.conf")
                return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-conf", conf])
            mine, foreign = fake(own), fake(other)
            try:
                time.sleep(0.5)
                self.assertEqual(doors.kill_stale_dos(Path(own)), 1)
                self.assertIsNotNone(mine.wait(5))
                self.assertIsNone(foreign.poll())
            finally:
                for p in (mine, foreign):
                    p.kill()
                    p.wait()


if __name__ == "__main__":
    unittest.main()
