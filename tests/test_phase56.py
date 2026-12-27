"""Taglines."""
import asyncio_quiet  # noqa: F401
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import messages
from phosphor.config import Config
from phosphor.db import Database
from phosphor.server import BBSServer


class TaglineTests(unittest.TestCase):
    def test_file_and_append(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            server = BBSServer(base, Config())
            uid = server.db.create_user("alice", "x")
            s = SimpleNamespace(server=server, user={"id": uid}, lang="")
            self.assertEqual(messages.load_taglines(base), [])
            (base / "config").mkdir(exist_ok=True)
            (base / "config" / "taglines.txt").write_text("# Kommentar\n\nNur |12einer\x1b\n", encoding="utf-8")
            self.assertEqual(messages.load_taglines(base), ["Nur /12einer"])
            (base / "config" / "taglines.de.txt").write_text("Deutsch\n", encoding="utf-8")
            self.assertEqual(messages.load_taglines(base, "de"), ["Deutsch"])               # eigene Liste je Sprache
            self.assertEqual(messages.load_taglines(base, "en"), ["Nur /12einer"])           # sonst die allgemeine
            self.assertEqual(messages._extras(s), "")
            server.db.update_user(uid, tagline=1)
            self.assertEqual(messages._extras(s), "\n\n... Nur /12einer")


if __name__ == "__main__":
    unittest.main()
