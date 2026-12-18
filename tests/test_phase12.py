"""Phase 12: Nodediffs."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import difflib
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from phosphor import nodediff
from phosphor.nodelist import Nodelist, NodelistError, crc16
from test_phase10 import BODY, NodelistBase, make_list

ROOT = Path(__file__).resolve().parent.parent
NEW_BODY = (BODY.replace(b"Alpha_BBS", b"Alpha_Renamed")
            .replace(b"Down,13,Gone_BBS,L\xfcbeck,Gina_G,-Unpublished-,300,CM,IBN,INA:gone.example.org\r\n", b"")
            + b",30,Newcomer,Ulm,Nina_N,-Unpublished-,300,CM,IBN:newcomer.example.org\r\n")


def lines_of(data):
    ls = data.replace(b"\x1a", b"").split(b"\r\n")
    return ls[:-1] if ls and ls[-1] == b"" else ls


def make_diff(old, new, day=10, with_crc=True, header=None):
    """Erzeugt eine Nodediff nach FTS-5000 aus zwei Listen (gleiches Verfahren wie ein echter Differ)."""
    a, b = lines_of(old), lines_of(new)
    cmds = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            cmds.append(b"C%d" % (i2 - i1))
        else:
            if i2 > i1:
                cmds.append(b"D%d" % (i2 - i1))
            if j2 > j1:
                cmds.append(b"A%d" % (j2 - j1))
                cmds.extend(b[j1:j2])
    body = b"\r\n".join(cmds) + b"\r\n"
    head = header or (";A Differential Nodelist for Friday, January 10, 2025 -- Day number %03d" % day).encode()
    if with_crc and header is None:
        head += b" : %d" % crc16(body)
    return head + b"\r\n" + body


OLD = make_list(day=3)
NEW = make_list(day=10, body=NEW_BODY)


class ApplyTests(unittest.TestCase):
    def test_roundtrip_reproduces_the_new_list(self):
        diff = make_diff(OLD, NEW)
        result = nodediff.apply(OLD, diff)
        self.assertEqual(result, NEW)
        nl = Nodelist.parse(result)
        self.assertEqual((nl.day, nl.crc_ok, len(nl)), (10, True, 16))
        self.assertEqual(nl.get(2, 240, 10).name, "Alpha Renamed")
        self.assertIsNone(nl.get(2, 240, 13))
        self.assertEqual(nl.get(1, 100, 30).inet(), ("newcomer.example.org", 24554))
        self.assertTrue(nodediff.diff_crc_ok(diff))
        self.assertFalse(nodediff.diff_crc_ok(diff.replace(b"Alpha", b"Omega")))
        self.assertIsNone(nodediff.diff_crc_ok(make_diff(OLD, NEW, with_crc=False)))

    def test_lf_only_and_without_eof_marker(self):
        old = OLD.replace(b"\r\n", b"\n").rstrip(b"\x1a")
        diff = make_diff(OLD, NEW).replace(b"\r\n", b"\n")
        result = nodediff.apply(old, diff)
        self.assertEqual(Nodelist.parse(result).crc_ok, True)
        self.assertFalse(result.endswith(b"\x1a"))

    def test_identical_list_is_a_pure_copy(self):
        diff = make_diff(OLD, OLD)
        self.assertEqual(nodediff.apply(OLD, diff), OLD)

    def test_malformed_diffs_are_rejected(self):
        good = make_diff(OLD, NEW)
        n = len(lines_of(OLD))
        bad = {
            "no header": b"C%d\r\n" % n,
            "empty": b"",
            "unknown command": b";h\r\nX5\r\nC%d\r\n" % n,
            "garbage": b";h\r\nhello\r\n",
            "negative": b";h\r\nC-1\r\n",
            "copy beyond end": b";h\r\nC%d\r\n" % (n + 1),
            "delete beyond end": b";h\r\nD%d\r\n" % (n + 5),
            "add block cut off": b";h\r\nA5\r\nonly one\r\n",
            "does not cover list": b";h\r\nC%d\r\n" % (n - 3),
            "empty result": b";h\r\nD%d\r\n" % n,
            "huge number": b";h\r\nC99999999\r\n",
            "truncated": good[: len(good) // 2],
        }
        for name, diff in bad.items():
            with self.assertRaises(NodelistError, msg=name):
                nodediff.apply(OLD, diff)

    def test_commands_are_case_insensitive_and_blank_lines_are_ignored(self):
        n = len(lines_of(OLD))
        result = nodediff.apply(OLD, b";h\r\n\r\nc%d\r\n\r\n" % n)
        self.assertEqual(result, OLD)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "nl"
        self.dir.mkdir()
        self.diff = Path(self.tmp.name) / "NODEDIFF.010"
        (self.dir / "nodelist.003").write_bytes(OLD)

    def test_apply_file_writes_new_list_and_prunes(self):
        for i in range(5):
            p = self.dir / ("nodelist.00%d" % (4 + i if i else 1))
            if not p.exists():
                p.write_bytes(OLD)
            os.utime(p, (100 + i, 100 + i))
        os.utime(self.dir / "nodelist.003", (time.time() - 100, time.time() - 100))
        self.diff.write_bytes(make_diff(OLD, NEW))
        target, nl, again = nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        self.assertEqual((target.name, nl.day, again), ("nodelist.010", 10, False))
        self.assertEqual(target.read_bytes(), NEW)
        self.assertLessEqual(len([p for p in self.dir.iterdir()]), 4)
        self.assertFalse(any(p.name.endswith(".part") for p in self.dir.iterdir()))

    def test_applying_twice_is_harmless(self):
        self.diff.write_bytes(make_diff(OLD, NEW))
        nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        # Jetzt ist die neue Liste die aktuelle; dieselbe Diff passt nicht mehr -> Ablehnung, nichts geht kaputt
        before = sorted(p.name for p in self.dir.iterdir())
        with self.assertRaises(NodelistError):
            nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before)

    def test_reapplying_to_the_old_base_reports_already_present(self):
        self.diff.write_bytes(make_diff(OLD, NEW))
        nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        os.utime(self.dir / "nodelist.003", (time.time() + 50, time.time() + 50))      # alte Liste wieder die neueste
        target, nl, again = nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        self.assertTrue(again)

    def test_wrong_base_or_tampering_changes_nothing(self):
        other = make_list(day=3, body=BODY.replace(b"Beta_BBS", b"Beta_XXX"))
        (self.dir / "nodelist.003").write_bytes(other)
        self.diff.write_bytes(make_diff(OLD, NEW))
        with self.assertRaises(NodelistError):
            nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        (self.dir / "nodelist.003").write_bytes(OLD)
        self.diff.write_bytes(make_diff(OLD, NEW).replace(b"Newcomer", b"Evilcomer"))
        with self.assertRaises(NodelistError):
            nodediff.apply_file(self.dir, "nodelist.*", self.diff)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["nodelist.003"])

    def test_no_base_list_and_zip(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        self.diff.write_bytes(make_diff(OLD, NEW))
        with self.assertRaises(NodelistError):
            nodediff.apply_file(empty, "nodelist.*", self.diff)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("README", b"x")
            z.writestr("NODEDIFF.010", make_diff(OLD, NEW))
        zpath = Path(self.tmp.name) / "NODEDIFF.Z10"
        zpath.write_bytes(buf.getvalue())
        target, nl, again = nodediff.apply_file(self.dir, "nodelist.*", zpath)
        self.assertEqual(nl.day, 10)
        (self.dir / "nodelist.003").write_bytes(OLD)
        os.utime(self.dir / "nodelist.003", (time.time() + 10, time.time() + 10))
        (Path(self.tmp.name) / "bad.z10").write_bytes(b"PK\x03\x04 broken")
        with self.assertRaises(NodelistError):
            nodediff.apply_file(self.dir, "nodelist.*", Path(self.tmp.name) / "bad.z10")

    def test_cli(self):
        base = Path(self.tmp.name) / "inst"
        (base / "data" / "ftn" / "nodelist").mkdir(parents=True)
        (base / "data" / "ftn" / "nodelist" / "nodelist.003").write_bytes(OLD)
        self.diff.write_bytes(make_diff(OLD, NEW))
        run = lambda f: subprocess.run([sys.executable, "-m", "phosphor", "nodediff", str(f), "--dir", str(base)],
                                       cwd=str(ROOT), capture_output=True, text=True)
        r = run(self.diff)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nodelist.010", r.stdout)
        self.assertTrue((base / "data" / "ftn" / "nodelist" / "nodelist.010").exists())
        bad = Path(self.tmp.name) / "bad"
        bad.write_bytes(b";x\r\nC1\r\n")
        r = run(bad)
        self.assertEqual(r.returncode, 1)
        self.assertIn("abgelehnt", r.stderr)


class InboundTests(NodelistBase):
    ftn_extra = {"nodelist_accept_inbound": True}

    async def test_diff_arrives_and_list_is_updated(self):
        self.assertEqual(self.mgr.nodelist.get(2, 240, 10).name, "Alpha BBS")
        (self.mgr.inbound / "NODEDIFF.010").write_bytes(make_diff(OLD, NEW))
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (1, 0))
        nl = self.mgr.nodelist
        self.assertEqual((nl.day, nl.path, nl.get(2, 240, 10).name), (10, "nodelist.010", "Alpha Renamed"))
        self.assertFalse((self.mgr.inbound / "NODEDIFF.010").exists())
        # Eine zweite Diff baut auf der neuen Liste auf
        newer = make_list(day=17, body=NEW_BODY + b",31,Later,Ulm,Nina_N,-Unpublished-,300,CM\r\n")
        (self.mgr.inbound / "nodediff.z17").write_bytes(make_diff(NEW, newer, day=17))
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (1, 0))
        self.assertEqual(self.mgr.nodelist.get(1, 100, 31).name, "Later")

    async def test_bad_diffs_land_in_the_bad_folder(self):
        (self.mgr.inbound / "NODEDIFF.010").write_bytes(make_diff(OLD, NEW).replace(b"Newcomer", b"Evilcomer"))
        (self.mgr.inbound / "NODEDIFF.011").write_bytes(b"garbage")
        (self.mgr.inbound / "NODEDIFF.012").write_bytes(b";h\r\nC5\r\n")                          # deckt die Liste nicht ab
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (0, 3))
        self.assertEqual(len(list(self.mgr.bad.iterdir())), 3)
        self.assertEqual(self.mgr.nodelist.path, "nodelist.003")


class InboundOffTests(NodelistBase):
    async def test_disabled_by_default(self):
        (self.mgr.inbound / "NODEDIFF.010").write_bytes(make_diff(OLD, NEW))
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (0, 0))     # keine Post: wird abgelegt (other/), nicht als defekt verworfen
        self.assertEqual(self.mgr.nodelist.path, "nodelist.003")
        self.assertEqual([p.name.split("_", 1)[1] for p in self.mgr.other.iterdir()], ["NODEDIFF.010"])


if __name__ == "__main__":
    unittest.main()
