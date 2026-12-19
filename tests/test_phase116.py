"""0.68.2: Auch run.out bleibt klein."""
import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.server import _Console


class Tests(unittest.TestCase):
    def test_run_out_is_emptied_at_the_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.out"
            os.environ["PHOSPHOR_RUN_OUT"] = "1"
            try:
                handler = _Console(500)
            finally:
                del os.environ["PHOSPHOR_RUN_OUT"]
            with open(path, "a") as f:
                handler.setStream(f)
                for i in range(100):
                    handler.handle(logging.LogRecord("x", logging.INFO, "", 0, "Zeile %d" % i, None, None))
                handler.flush()
            self.assertLess(path.stat().st_size, 600)
            self.assertIn("Zeile 99", path.read_text())
            self.assertNotIn("\0", path.read_text())

    def test_without_the_flag_nothing_is_truncated(self):
        self.assertEqual(_Console(500).limit, 0)


if __name__ == "__main__":
    unittest.main()
