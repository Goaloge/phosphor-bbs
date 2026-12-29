"""Probelauf, dann Übernehmen: unveränderte Dateien werden nicht noch einmal gelesen."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from phosphor import filetools
from phosphor.config import Config


class CheckedCacheTests(unittest.TestCase):
    def test_second_run_reuses_hash_until_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.pdf"
            path.write_bytes(b"eins")
            checked = {}

            def run():
                c = filetools.Candidate(path, "x", in_place=True)
                filetools.prepare(Config(), [c], checked=checked)
                return c

            with mock.patch.object(filetools, "_sha256", wraps=filetools._sha256) as hashing:
                first = run()
                self.assertEqual(run().sha, first.sha)
                self.assertEqual(hashing.call_count, 1)
                path.write_bytes(b"zwei")
                os.utime(path, ns=(1, 1))
                self.assertNotEqual(run().sha, first.sha)
                self.assertEqual(hashing.call_count, 2)


if __name__ == "__main__":
    unittest.main()
