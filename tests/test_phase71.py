"""Echolisten importieren."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import echolist


class EchoListTests(unittest.TestCase):
    def test_parse_merge_and_dry_run(self):
        entries = echolist.parse("; Kommentar\nfsx_gen  Allgemein\nArea NODEDIFF 0 ! Die Nodelist\nfsx_gen doppelt\n<x> nein\n")
        self.assertEqual(entries, [("FSX_GEN", "Allgemein"), ("NODEDIFF", "Die Nodelist")])
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "ftn.json"
            cfg.write_text(json.dumps({"enabled": True, "address": "2:240/1", "areas": {"ALT": {"area": "fsx_gen"}},
                                       "links": [{"name": "Up", "address": "2:240/2", "areas": []}]}))
            before = cfg.read_text()
            self.assertEqual(echolist.merge(cfg, entries, apply=False), ["FSX_GEN", "NODEDIFF"])
            self.assertEqual(cfg.read_text(), before)
            with self.assertRaises(ValueError):
                echolist.merge(cfg, entries, link="weg")
            echolist.merge(cfg, entries, link="up", group="netz")
            data = json.loads(cfg.read_text())
            self.assertEqual(data["areas"]["FSX_GEN"], {"area": "fsx_gen2", "name": "Allgemein", "group": "NETZ"})
            self.assertEqual(data["links"][0]["areas"], ["FSX_GEN", "NODEDIFF"])
            self.assertEqual(echolist.merge(cfg, entries), [])
            echolist.merge(cfg, entries, files=True)
            self.assertIn("NODEDIFF", json.loads(cfg.read_text())["tic"]["areas"])


if __name__ == "__main__":
    unittest.main()
