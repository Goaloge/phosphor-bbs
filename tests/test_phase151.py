"""Mindest-Freiplatz bei Uploads und gemeinsame Nodelist mehrerer Netze."""
import shutil
import tempfile
import unittest
from pathlib import Path

from phosphor import files, nodelist
from phosphor.config import Config


def listing(zone: int, sysop: str) -> bytes:
    return ("Zone,%d,Netz,Ort,%s,-Unpublished-,300,CM\nHost,1,Host,Ort,%s,-Unpublished-,300,CM\n,5,Box,Ort,%s,-Unpublished-,300,CM\n"
            % (zone, sysop, sysop, sysop)).encode()


class FreeSpaceTests(unittest.TestCase):
    def test_limit(self):
        here = Path(tempfile.mkdtemp())
        cfg = Config()
        cfg.file_max_mb, cfg.upload_min_free_mb = 50, 0
        self.assertEqual(files.upload_limit(cfg, here / "gibt" / "es" / "nicht"), 50 * 1024 * 1024)
        cfg.upload_min_free_mb = shutil.disk_usage(str(here)).free // (1024 * 1024) + 1000
        self.assertEqual(files.upload_limit(cfg, here), 0)


class MergedNodelistTests(unittest.TestCase):
    def test_lists_of_two_networks(self):
        a, b = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (a / "nodelist.001").write_bytes(listing(2, "Anna"))
        (b / "fsxnet.002").write_bytes(listing(21, "Bert"))
        both = nodelist.merged([nodelist.Nodelist.load(a / "nodelist.001")], [a, b])
        self.assertEqual(len(both), 6)
        self.assertEqual({n.sysop for n in both.search("box")}, {"Anna", "Bert"})
        self.assertEqual(both.title, "nodelist + fsxnet")
        self.assertIsNone(nodelist.merged([], [Path(tempfile.mkdtemp())]))

    def test_cleanup_keeps_other_lists(self):
        d = Path(tempfile.mkdtemp())
        for n in range(1, 7):
            (d / ("nodelist.%03d" % n)).write_bytes(b"x")
        (d / "fsxnet.001").write_bytes(b"x")
        nodelist.prune(d)
        self.assertEqual(len(list(d.glob("nodelist.*"))), 4)
        self.assertTrue((d / "fsxnet.001").exists())


if __name__ == "__main__":
    unittest.main()
