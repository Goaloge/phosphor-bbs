"""BBS-CDs: ISO-Abbilder lesen, als Dateibereiche einlegen und wieder auswerfen."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import cdrom, iso9660
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data
from phosphor.storage import Storage

S = iso9660.SECTOR


def both(n, size):
    return n.to_bytes(size, "little") + n.to_bytes(size, "big")


def record(name: bytes, sector: int, size: int, directory=False) -> bytes:
    body = bytes([0]) + both(sector, 4) + both(size, 4) + bytes([95, 6, 1, 12, 0, 0, 0]) \
        + bytes([2 if directory else 0, 0, 0]) + both(1, 2) + bytes([len(name)]) + name
    if len(name) % 2 == 0:
        body += b"\0"
    return bytes([len(body) + 1]) + body


def make_iso(path: Path, tree: dict) -> None:
    """Ein kleines, gültiges ISO-9660-Abbild; `tree` ist {Name: Bytes oder Unterordner}."""
    blocks = {}
    free = [18]

    def take(data: bytes) -> int:
        start = free[0]
        free[0] += max(1, (len(data) + S - 1) // S)
        blocks[start] = data
        return start

    def directory(node) -> int:
        sector = take(b"\0" * S)
        records = record(b"\0", sector, S, True) + record(b"\1", sector, S, True)
        for name, value in node.items():
            if isinstance(value, dict):
                records += record(name.encode(), directory(value), S, True)
            else:
                records += record((name + ";1").encode(), take(value), len(value))
        blocks[sector] = records.ljust(S, b"\0")
        return sector

    root = directory(tree)
    pvd = bytearray(S)
    pvd[0:7] = b"\x01CD001\x01"
    pvd[156:190] = record(b"\0", root, S, True)
    end = bytearray(S)
    end[0:7] = b"\xffCD001\x01"
    out = bytearray(free[0] * S)
    out[16 * S:17 * S], out[17 * S:18 * S] = pvd, end
    for start, data in blocks.items():
        out[start * S:start * S + len(data)] = data
    path.write_bytes(bytes(out))


def zipped(diz: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("FILE_ID.DIZ", diz)
        zf.writestr("game.exe", b"x" * 100)
    return buf.getvalue()


class CdTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        (self.base / "data").mkdir()
        self.db = Database(self.base / "data" / "bbs.db")
        self.addCleanup(self.db.close)
        self.db.create_user("sysop", "x", level=255)
        self.cfg = Config()
        (self.base / "config").mkdir()
        (self.base / "config" / "bbs.json").write_text("{}", encoding="utf-8")
        self.storage = Storage(self.base, self.db, [], "")
        drive = cdrom.drive_dir(self.base)
        drive.mkdir(parents=True)
        self.iso = drive / "shareware.iso"
        make_iso(self.iso, {"FILES.BBS": b"README.TXT   Bitte zuerst lesen\r\n", "README.TXT": b"Hallo CD\r\n",
                            "GAMES": {"DOOM.ZIP": zipped("Ein Spiel")}})

    def insert(self, **kw):
        return cdrom.insert(self.db, self.storage, self.cfg, 1, str(self.iso), "Testscheibe", **kw)

    def files(self):
        return {f["name"]: self.db.get_file(f["id"]) for f in self.db.files_for_storage()}

    def test_reads_an_image(self):
        self.assertEqual([e.path for e in iso9660.entries(self.iso)], ["FILES.BBS", "GAMES/DOOM.ZIP", "README.TXT"])
        with self.assertRaises(iso9660.IsoError):
            bad = self.base / "kein.iso"
            bad.write_bytes(b"\0" * 20 * S)
            iso9660.entries(bad)

    def test_catalog_of_night_owl_discs(self):
        def record(name, folder, short, long):
            body = bytearray(220)
            body[0:len(name)] = name
            body[17:17 + len(folder) + 3] = b"H:\\" + folder
            body[96:96 + len(short)] = short
            body[156:156 + len(long)] = long
            return b"\xfa\xfa" + len(body).to_bytes(2, "little") * 2 + bytes(body)
        data = b"a\0kopf" + record(b"DOOM.ZIP", b"GAMES", b"Kurz", b"Das lange Spiel") + record(b"X.ZIP", b"001A", b"Nur kurz", b"")
        self.assertEqual(cdrom.parse_catalog(data), {("GAMES", "doom.zip"): "Das lange Spiel", ("001A", "x.zip"): "Nur kurz"})
        self.insert()
        self.db.conn.execute("UPDATE files SET description=''")
        self.assertEqual(cdrom.redescribe(self.db, self.storage, self.cfg, "1")["changed"], 2)

    def test_insert_read_and_eject(self):
        result = self.insert()
        self.assertEqual((result["files"], result["areas"], result["described"]), (3, 2, 2))
        files = self.files()
        self.assertEqual(files["README.TXT"]["description"], "Bitte zuerst lesen")
        self.assertEqual(files["DOOM.ZIP"]["description"], "Ein Spiel")
        self.assertTrue(self.storage.available(files["README.TXT"]))
        self.assertFalse((self.base / "data" / "cdcache").exists())          # Nachsehen holt noch nichts von der CD
        self.assertEqual(self.storage.path(files["README.TXT"]).read_bytes(), b"Hallo CD\r\n")
        self.assertEqual(self.storage.check()["offline"], 0)
        self.storage.delete(files["README.TXT"])
        self.assertTrue(self.iso.exists())
        area = [a for a in self.db.all_areas("f") if a["tag"] == "cd1-2"][0]
        self.assertEqual((area["name"], area["upload_level"]), ("GAMES", 255))
        with self.assertRaises(cdrom.CdError):
            self.insert()                                                    # nicht zweimal
        self.assertEqual(cdrom.eject(self.db, self.base, "1")["removed"], 3)
        self.assertEqual(self.files(), {})
        self.assertFalse([a for a in self.db.all_areas("f") if a["tag"].startswith("cd")])
        self.assertFalse(self.db.list_folders("f"))
        self.assertTrue(self.iso.exists())
        self.assertFalse((self.base / "data" / "cdcache" / "1").exists())

    def test_a_copied_folder_works_like_a_disc(self):
        folder = cdrom.drive_dir(self.base) / "kopie"
        (folder / "utils").mkdir(parents=True)
        (folder / "utils" / "a.txt").write_bytes(b"abc")
        cdrom.insert(self.db, self.storage, self.cfg, 1, str(folder))
        f = self.files()["a.txt"]
        self.assertEqual(self.storage.path(f), folder / "utils" / "a.txt")
        self.storage.delete(f)
        self.assertTrue((folder / "utils" / "a.txt").exists())
        self.assertEqual(self.storage.plan(True), [])

    def test_only_from_allowed_folders(self):
        outside = Path(tempfile.mkdtemp()) / "fremd.iso"
        make_iso(outside, {"A.TXT": b"a"})
        with self.assertRaises(cdrom.CdError):
            cdrom.preview(self.storage, str(outside))

    def test_backend(self):
        data = Data(self.base)
        self.assertEqual(data.cds()["shelf"], [str(self.iso)])
        self.assertEqual(data.cd_preview(str(self.iso))["areas"], 2)
        self.assertEqual(data.cd_insert(str(self.iso), "Scheibe")["files"], 3)
        state = data.cds()
        self.assertEqual((state["shelf"], state["discs"][0]["title"]), ([], "Scheibe"))
        self.assertEqual(data.cd_eject(state["discs"][0]["id"])["removed"], 3)


if __name__ == "__main__":
    unittest.main()
