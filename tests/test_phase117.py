"""0.69.0: Trennzeilen in den Bereichslisten und Anordnen über die Oberfläche."""
import asyncio_quiet  # noqa: F401
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.tree import heading_line
from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client


class ArrangeTests(unittest.TestCase):
    def test_order_headings_and_new_areas(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "data").mkdir()
            db = Database(Path(tmp) / "data" / "bbs.db")
            a, b, c = (db.create_area(t, t.upper()) for t in ("a", "b", "c"))
            db.close()
            Data(Path(tmp)).arrange("m", [{"folder": None, "items": [{"area": c}, {"heading": " FIDO "}, {"area": b}, {"area": a}]}])
            db = Database(Path(tmp) / "data" / "bbs.db")
            mine = [x for x in db.all_areas("m") if x["id"] in (a, b, c)]
            self.assertEqual([x["id"] for x in mine], [c, b, a])
            heads = db.area_headings("m")
            self.assertEqual((heads[c], heads[b], heads[a]), ("", "FIDO", "FIDO"))
            d = db.create_area("d", "0 neu")
            self.assertEqual(db.all_areas("m")[-1]["id"], d)           # neu: ans Ende, nicht über die Trennzeilen
            with self.assertRaises(ValueError):
                db.arrange("m", [(None, [a, a])])
            db.close()
        self.assertIn("FIDO", heading_line("FIDO", 80))
        own = heading_line("FIDO", 80, "|13== {title} {line}|07", "=")
        self.assertTrue(own.startswith("|13== FIDO ="), own)
        self.assertIn("FIDO", heading_line("FIDO", 80, "kaputt", ""))              # ohne {title}: die Vorgabe


class ListTests(Base):
    async def test_heading_shows_above_the_group_in_both_list_styles(self):
        self.db.conn.execute("UPDATE msg_areas SET read_level=255")
        a, b = self.db.create_area("x1", "Erstes"), self.db.create_area("x2", "Zweites")
        self.db.arrange("m", [(None, [a, "Netz Eins", b])])
        for mode in ("", "hotkeys"):
            self.db.update_user(self.alice, menu_mode=mode)
            r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
            c = Client(r, w)
            for expect, reply in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER),
                                  ("press any key", " ")):
                await c.expect(expect)
                c.send(reply)
            await c.expect("Main Menu")
            c.send("M")
            await raw_until(c, "Messages")
            c.send("A")
            shown = await raw_until(c, "Zweites")
            self.assertIn("Netz Eins", shown)
            self.assertLess(shown.index("Erstes"), shown.index("Netz Eins"))
            w.close()


if __name__ == "__main__":
    unittest.main()
