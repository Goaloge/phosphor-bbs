"""Beschreibungen aus Audio-Metadaten."""
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import audiometa, descriptions       # noqa: E402
from phosphor.config import Config                 # noqa: E402


def mp3(title="Song", artist="Band", seconds=10):
    frames = b""
    for fid, text in ((b"TIT2", title), (b"TPE1", artist), (b"TALB", "Disk"), (b"TCON", "(9)")):
        body = b"\x03" + text.encode("utf-8")
        frames += fid + struct.pack(">I", len(body)) + b"\0\0" + body
    tag = b"ID3\x03\x00\x00" + bytes([0, 0, len(frames) >> 7, len(frames) & 127]) + frames
    return tag + b"\xff\xfb\x90\x00" + b"\0" * (16000 * seconds - 4)         # 128 kbit/s


def wav(seconds=2):
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 8000, 1, 8)
    info = b"INFOINAM" + struct.pack("<I", 4) + b"Beep"
    body = (b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"LIST" + struct.pack("<I", len(info)) + info
            + b"data" + struct.pack("<I", 8000 * seconds) + b"\0" * (8000 * seconds))
    return b"RIFF" + struct.pack("<I", len(body)) + body


def flac():
    info = bytearray(34)
    info[10:18] = ((44100 << 44) | (44100 * 65)).to_bytes(8, "big")
    vc = struct.pack("<I", 1) + b"x" + struct.pack("<I", 1) + struct.pack("<I", 9) + b"TITLE=Lied"[:9]
    return b"fLaC" + b"\x00\x00\x00\x22" + bytes(info) + b"\x84" + len(vc).to_bytes(3, "big") + vc


class AudioMetaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def put(self, name, data):
        path = self.dir / name
        path.write_bytes(data)
        return path

    def test_mp3(self):
        text = audiometa.describe(self.put("a.mp3", mp3()), "a.mp3")
        self.assertEqual(text.split("\n"), ["Band - Song", "Disk · Metal", "MP3 · 0:10 · 128 kbit/s"])

    def test_wav_flac_module(self):
        self.assertIn("Beep", audiometa.describe(self.put("b.wav", wav()), "b.wav"))
        self.assertIn("0:02", audiometa.describe(self.put("b.wav", wav()), "b.wav"))
        self.assertIn("1:05", audiometa.describe(self.put("c.flac", flac()), "c.flac"))
        xm = b"Extended Module: " + b"My Tune".ljust(20, b"\0") + b"\x1a" * 40
        self.assertEqual(audiometa.describe(self.put("d.xm", xm), "d.xm"), "My Tune\nXM module")

    def test_zip_track_list(self):
        path = self.dir / "album.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("x/02.mp3", mp3("Two"))
            zf.writestr("x/01.mp3", mp3("One"))
            zf.writestr("x/readme.txt", "hi")
        self.assertEqual(audiometa.describe(path, "album.zip").split("\n"),
                         ["Band - Disk", "01. One (0:10)", "02. Two (0:10)"])

    def test_broken_and_foreign_files(self):
        for name in ("a.mp3", "a.wav", "a.flac", "a.ogg", "a.m4a", "a.mod", "a.it", "a.zip", "a.txt"):
            audiometa.describe(self.put(name, b"ID3\x04\0\0\x7f\x7f\x7f\x7f" + b"\xff" * 50), name)
        self.assertEqual(audiometa.describe(self.put("n.txt", b"hello"), "n.txt"), "")

    def test_setting_and_order(self):
        path = self.put("upload", mp3())
        cfg = Config()
        self.assertEqual(descriptions.describe(path, cfg.desc_sources, "a.mp3", index_cfg=cfg)[1], "audio")
        cfg.desc_audio = False
        self.assertEqual(descriptions.describe(path, cfg.desc_sources, "a.mp3", index_cfg=cfg), ("", ""))
        cfg.desc_audio = True
        song = self.put("s.mp3", mp3())
        self.put("s.mp3.desc", b"Handmade")
        self.assertEqual(descriptions.describe(song, cfg.desc_sources, index_cfg=cfg), ("Handmade", "desc"))

class MassUploadLimitTests(unittest.TestCase):
    def test_more_than_2000_files(self):
        from phosphor import filetools
        from phosphor.db import Database
        from phosphor.storage import Storage
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "bbs.db")
            self.addCleanup(db.close)
            db.create_file_area("viele", "Viele", "")
            storage = Storage(Path(d), db)
            folder = storage.area_dir([a for a in db.all_areas("f") if a["tag"] == "viele"][0])
            folder.mkdir(parents=True, exist_ok=True)
            for i in range(2100):
                (folder / ("f%04d.txt" % i)).write_bytes(b"%d" % i)
            self.assertEqual(len(filetools.scan_areas(storage, Config())), 2100)

    def test_background_job_returns_result(self):
        import time
        from phosphor.gui_admin import Data
        data = Data.__new__(Data)
        data.progress = {}
        data.mass_upload = lambda dry_run: {"report": [], "dry": dry_run}
        for dry in (True, False):
            data.mass_start(dry)
            for _ in range(100):
                if not data.progress.get("running"):
                    break
                time.sleep(0.01)
            self.assertEqual(data.progress, {"dry": dry, "result": {"report": [], "dry": dry}})


if __name__ == "__main__":
    unittest.main()
