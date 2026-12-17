"""Ersatz-Entpacker für alte Formate."""
import contextlib
import io
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import archives, descriptions, gui_overview
from phosphor.config import Config
from phosphor.__main__ import main
from phosphor.db import Database
from phosphor.storage import Storage

DIZ = b"Alte Datei aus dem Archiv\r\n"


def crc16(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def make_lha(path: Path, name: str, data: bytes) -> None:
    """LHA mit Kopf Stufe 0, ungepackt (-lh0-)."""
    head = (b"-lh0-" + struct.pack("<IIIBBB", len(data), len(data), 0x21000000, 0x20, 0, len(name))
            + name.encode() + struct.pack("<H", crc16(data)))
    path.write_bytes(bytes([len(head), sum(head) & 255]) + head + data + b"\0")


class FallbackTests(unittest.TestCase):
    def test_configured_program_wins(self):
        have = shutil.which("ls")
        self.assertEqual(archives.command(".xyz", 1, ["xyz | | ls {archive} |"]), "ls {archive}")
        self.assertTrue(have)
        self.assertEqual(archives.command(".zoo", 1, archives.DEFAULT_ARCHIVERS), "zoo x// {archive}")

    def check(self, path: Path) -> None:
        cfg = Config()
        self.assertEqual(descriptions.describe(path, cfg.desc_sources, path.name, index_cfg=cfg)[0],
                         "Alte Datei aus dem Archiv")
        with tempfile.TemporaryDirectory() as out:
            self.assertEqual([p.read_bytes() for p in archives.extract(path, path.name, Path(out), cfg)], [DIZ])

    @unittest.skipUnless(any(archives.find_program(p) for p in ("7zz", "7z", "bsdtar")), "kein Entpacker")
    def test_lha(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "alt.lha"
            make_lha(path, "FILE_ID.DIZ", DIZ)
            self.check(path)

    @unittest.skipUnless(archives.find_program("bsdtar"), "bsdtar fehlt")
    def test_7z(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "FILE_ID.DIZ").write_bytes(DIZ)
            subprocess.run([archives.find_program("bsdtar"), "--format=7zip", "-cf", "alt.7z", "FILE_ID.DIZ"], cwd=d, check=True)
            self.check(Path(d) / "alt.7z")

    @unittest.skipUnless(any(archives.find_program(p) for p in ("7zz", "7z", "bsdtar")), "kein Entpacker")
    def test_command_fills_empty_descriptions(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "config").mkdir()
            (base / "config" / "bbs.json").write_text("{}")
            (base / "data").mkdir()
            db = Database(base / "data" / "bbs.db")
            area = db.file_area_by_tag("general") or db.create_file_area("alt", "Alt", "") or db.file_area_by_tag("alt")
            uid = db.create_user("a", "x")
            src = base / "alt.lha"
            make_lha(src, "FILE_ID.DIZ", DIZ)
            fid = db.add_file(area["id"], "alt.lha", "", src.stat().st_size, "h", uid, "ok")
            Storage(base, db).place(fid, src, area["id"], "alt.lha")
            db.close()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["descriptions", "--dir", d, "--apply"]), 0)
            db = Database(base / "data" / "bbs.db")
            self.assertEqual(db.get_file(fid)["description"], "Alte Datei aus dem Archiv")
            db.close()

    def test_warning_names_missing_formats(self):
        with mock.patch.object(archives, "find_program", lambda name: None):
            names = archives.missing(archives.DEFAULT_ARCHIVERS)
            self.assertEqual(names, ["7z", "arj", "lha", "lzh", "rar"])
            with tempfile.TemporaryDirectory() as d:
                texts = [e["text"] for e in gui_overview.attention(Path(d), Config(), {})]
            self.assertTrue(any("Kein Entpacker für 7Z, ARJ" in t for t in texts))
        with mock.patch.object(archives, "find_program", lambda name: "/x/" + name):
            self.assertEqual(archives.missing(archives.DEFAULT_ARCHIVERS), [])


if __name__ == "__main__":
    unittest.main()
