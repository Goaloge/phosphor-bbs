"""Archive (Etappe E): Anzeigen, Beschreibung, Entpacken mit Schutzgrenzen, externe Programme."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import archives, descriptions, filetools, gui
from phosphor.config import Config
from phosphor.db import Database
from phosphor.storage import Storage
from test_phase29 import make_instance
from test_phase5a import Base as ServerBase, ENTER


def make_zip(path, members):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            zf.writestr(name, data)


def make_tar(path, members, links=()):
    with tarfile.open(path, "w:gz") as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        for name, dest in links:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = tarfile.SYMTYPE, dest
            tf.addfile(info)


# Ein „externes Programm“ zum Testen: ein Python-Skript mit denselben Platzhaltern
FAKE = '''import sys, os, time
mode, archive = sys.argv[1], sys.argv[2]
if mode == "l":
    print("INHALT von", os.path.basename(archive)); print("a.txt\\x1b[31m  3")
elif mode == "x":
    what = open(archive).read()
    d = sys.argv[3]
    if what == "schlaf": time.sleep(60)
    if what == "viel":
        for i in range(30): open(os.path.join(d, "f%d" % i), "w").write("x")
        time.sleep(60)
    if what == "link": os.symlink("/etc/hosts", os.path.join(d, "boese"))
    if what == "fehler": sys.exit(2)
    open(os.path.join(d, "raus.txt"), "w").write("ausgepackt")
else:
    open(os.path.join(sys.argv[3], sys.argv[4]), "w").write("aus dem fremden Archiv")
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(os.path.realpath(self.tmp.name))
        (self.dir / "fake.py").write_text(FAKE)
        run = "%s %s" % (sys.executable, self.dir / "fake.py")
        self.cfg = Config(archivers=["xyz | %s l {archive} | %s x {archive} {dir} | %s e {archive} {dir} {member}" % (run, run, run)])

    def tearDown(self):
        self.tmp.cleanup()

    def out(self):
        d = Path(tempfile.mkdtemp(dir=str(self.dir)))
        return d

    def reason(self, path, cfg=None):
        with self.assertRaises(archives.ArchiveError) as ctx:
            archives.extract(path, path.name, self.out(), cfg or self.cfg)
        return ctx.exception.reason


class BuiltinTests(Base):
    def test_zip_and_tar(self):
        z, t = self.dir / "a.zip", self.dir / "a.tar.gz"
        make_zip(z, [("eins.txt", "1"), ("sub/zwei.txt", "22")])
        make_tar(t, [("eins.txt", b"1"), ("sub/zwei.txt", b"22")], links=[("ln", "/etc/hosts")])
        for p in (z, t):
            out = self.out()
            got = [f.relative_to(out).as_posix() for f in archives.extract(p, p.name, out, self.cfg)]
            self.assertEqual(got, ["eins.txt", "sub/zwei.txt"], p.name)
            self.assertEqual([e[0] for e in archives.entries(p, p.name, self.cfg)][:2], ["eins.txt", "sub/zwei.txt"])

    def test_paths_leading_out_abort(self):
        for name in ("../raus.txt", "/abs.txt", "a/../../b", "C:\\x", "..\\y"):
            z = self.dir / "b.zip"
            make_zip(z, [(name, "x")])
            self.assertEqual(self.reason(z), "unsafe", name)
        t = self.dir / "b.tar.gz"
        make_tar(t, [("../raus.txt", b"x")])
        self.assertEqual(self.reason(t), "unsafe")
        self.assertFalse((self.dir / "raus.txt").exists())

    def test_limits(self):
        z = self.dir / "c.zip"
        make_zip(z, [("a", "x" * (2 * 1024 * 1024)), ("b", "y")])
        self.assertEqual(self.reason(z, Config(extract_max_mb=1)), "toobig")
        self.assertEqual(self.reason(z, Config(extract_max_files=1)), "toomany")
        bomb = self.dir / "bomb.zip"
        make_zip(bomb, [("a", "\0" * (20 * 1024 * 1024))])
        self.assertEqual(self.reason(bomb), "ratio")
        tarbomb = self.dir / "bomb.tar.gz"
        make_tar(tarbomb, [("a", b"\0" * (20 * 1024 * 1024))])
        self.assertEqual(self.reason(tarbomb), "ratio")

    def test_broken_and_unknown(self):
        (self.dir / "k.zip").write_bytes(b"PK kaputt")
        self.assertEqual(self.reason(self.dir / "k.zip"), "broken")
        (self.dir / "k.bin").write_bytes(b"x")
        self.assertEqual(self.reason(self.dir / "k.bin"), "unknown")
        self.assertEqual(archives.kind("x.RAR"), ".rar")

    def test_description_from_a_tar(self):
        t = self.dir / "d.tgz"
        make_tar(t, [("x/FILE_ID.DIZ", b"aus dem tar")])
        self.assertEqual(descriptions.describe(t, index_cfg=self.cfg), ("aus dem tar", "file_id"))


class ExternalTests(Base):
    def arc(self, content):
        p = self.dir / "t.xyz"
        p.write_text(content)
        return p

    def test_list_extract_and_description(self):
        p = self.arc("ok")
        self.assertEqual(archives.listing(p, p.name, self.cfg), ["INHALT von t.xyz", "a.txt[31m  3"])     # ohne ESC
        self.assertEqual([f.name for f in archives.extract(p, p.name, self.out(), self.cfg)], ["raus.txt"])
        self.assertEqual(descriptions.describe(p, index_cfg=self.cfg), ("aus dem fremden Archiv", "file_id"))

    def test_failures_limits_and_links(self):
        self.assertEqual(self.reason(self.arc("fehler")), "failed")
        self.cfg.extract_max_files = 10
        self.assertEqual(self.reason(self.arc("viel")), "toomany")                # wird dabei abgebrochen, nicht erst danach
        out = self.out()
        p = self.arc("link")
        self.assertEqual([f.name for f in archives.extract(p, p.name, out, self.cfg)], ["raus.txt"])
        self.assertFalse(os.path.lexists(str(out / "boese")))
        old, archives.TIMEOUT = archives.TIMEOUT, 1
        try:
            self.assertEqual(self.reason(self.arc("schlaf")), "timeout")
        finally:
            archives.TIMEOUT = old

    def test_missing_program_and_no_shell(self):
        cfg = Config(archivers=["xyz | gibtesnicht {archive} | gibtesnicht {archive} |"])
        self.assertEqual(self.reason(self.arc("ok"), cfg), "noprogram")
        evil = self.dir / "a; touch HACK.xyz"
        evil.write_text("ok")
        archives.extract(evil, evil.name, self.out(), self.cfg)
        self.assertEqual(list(self.dir.rglob("HACK*")), [])


class SettingsTests(unittest.TestCase):
    def test_gui_validates_the_lines(self):
        cfg = gui.validate_config({"archivers": "abc | x l {archive} | x x {archive} {dir} |\n", "extract_max_mb": "7"}, Config())
        self.assertEqual((len(cfg.archivers), cfg.extract_max_mb), (1, 7))
        for bad in ("abc | nur zwei", "abc | | |", "abc | l | x ohne platzhalter |", 'abc | l | x "{archive} |'):
            with self.assertRaises(gui.ValidationError, msg=bad):
                gui.validate_config({"archivers": bad}, Config())
        gui.validate_config({"archivers": Config().archivers}, Config())


class CliTests(unittest.TestCase):
    def test_unpack_into_an_area(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_instance(tmp)
            db = Database(base / "data" / "bbs.db")
            tag = db.all_areas("f")[0]["tag"]
            db.close()
            z = Path(tmp) / "paket.zip"
            make_zip(z, [("eins.txt", "1"), ("sub/eins.txt", "2"), ("FILE_ID.DIZ", "d")])
            p = subprocess.run([sys.executable, "-m", "phosphor", "unpack", str(z), "--area", tag, "--dir", str(base)],
                               cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            db = Database(base / "data" / "bbs.db")
            st = Storage(base, db)
            area = db.file_area_by_tag(tag)
            names = sorted(st.path(f).name for f in db.list_files(area["id"]))
            db.close()
            self.assertEqual(names, ["eins (2).txt", "eins.txt"])                  # flach, FILE_ID.DIZ wird nicht zur Datei
            self.assertEqual(os.listdir(str(base / "data" / "tmp")), [])
            self.assertTrue(z.exists())


class MenuTests(ServerBase):
    async def test_sysop_views_and_unpacks(self):
        db = self.server.db
        area = db.all_areas("f")[0]
        src = self.server.tmp_dir / "p.zip"
        make_zip(src, [("innen.txt", "hallo")])
        fid = db.add_file(area["id"], "paket.zip", "", src.stat().st_size, "h", self.sysop_id())
        self.server.storage.place(fid, src, area["id"], "paket.zip")
        c = await self.telnet_login("sysop")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        c.send("Z")
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("innen.txt")
        await c.expect("Read a text file")
        c.send(ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        c.send("X")
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("Unpack into which area")
        c.send("1" + ENTER)
        await c.expect("1 ")
        await c.expect("press any key")
        self.assertIn("innen.txt", [f["name"] for f in db.list_files(area["id"])])

    def sysop_id(self):
        return self.server.db.get_user_by_handle("sysop")["id"]


if __name__ == "__main__":
    unittest.main()
