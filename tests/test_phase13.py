"""Phase 13: TIC-Dateiverteilung und FREQ."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import os
import tempfile
import time
import unittest
import zlib
from pathlib import Path

from phosphor import auth, ftn, tic
from phosphor.config import Config
from phosphor.server import BBSServer
from phosphor.tic import Tic, TicError, format_tic, parse
from test_phase5a import Base, free_port
from test_phase10 import make_list

HUB = "2:240/1"
PAYLOAD = b"hello fidonet files " * 50


def crc(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def make_tic(name="utils1.zip", data=PAYLOAD, frm="2:240/21", to=HUB, pw="tp1", area="UTILS", **kw):
    t = Tic(area=area, file=name, size=len(data), crc=crc(data), desc="Short text", ldesc=["Long text", "second line"],
            origin="2:240/21", from_=frm, to=to, pw=pw, seenby=["2:240/21"], path=["2:240/21 1700000000 Tue Nov 14 22:13:20 2023 UTC Sender"])
    for k, v in kw.items():
        setattr(t, k, v)
    return t


class ParseTests(unittest.TestCase):
    def test_roundtrip(self):
        t = make_tic(replaces="utils*.zip", magic="UTILSNEW", areadesc="Utilities")
        back = parse(format_tic(t))
        self.assertEqual(back, t)
        self.assertEqual(back.crc, crc(PAYLOAD))
        self.assertIn(b"\r\n", format_tic(t))

    def test_tolerant_syntax(self):
        raw = (b"area utils\nFILE Test.zip\nsize 12\ncrc 0000abcd\nFrom 2:240/21@fidonet\nPw SECRET\n"
               b"desc one\ndesc two\nSeenby 240/1\nSeenby 240/2\n;comment\n\n")
        t = parse(raw)
        self.assertEqual((t.area, t.file, t.size, t.crc, t.pw, t.desc), ("UTILS", "Test.zip", 12, 0xABCD, "SECRET", "one"))
        self.assertEqual(t.seenby, ["240/1", "240/2"])
        self.assertEqual(parse(b"Area A\rFile f.zip\rCrc 1\r").file, "f.zip")                # reine CR-Zeilen

    def test_invalid_tics(self):
        good = b"Area A\r\nFile f.zip\r\nCrc 00000001\r\n"
        parse(good)
        bad = {
            "no area": b"File f.zip\r\nCrc 1\r\n",
            "no file": b"Area A\r\nCrc 1\r\n",
            "no crc": b"Area A\r\nFile f.zip\r\n",
            "bad crc": b"Area A\r\nFile f.zip\r\nCrc zzzz\r\n",
            "long crc": b"Area A\r\nFile f.zip\r\nCrc 123456789\r\n",
            "traversal": b"Area A\r\nFile ../etc/passwd\r\nCrc 1\r\n",
            "subdir": b"Area A\r\nFile sub/f.zip\r\nCrc 1\r\n",
            "backslash": b"Area A\r\nFile ..\\f.zip\r\nCrc 1\r\n",
            "dotdot": b"Area A\r\nFile ..\r\nCrc 1\r\n",
            "space name": b"Area A\r\nFile a b.zip\r\nCrc 1\r\n",
            "bad area": b"Area A/B\r\nFile f.zip\r\nCrc 1\r\n",
            "too large": b"Area A\r\n" + b"x" * (tic.TIC_MAX + 1),
            "empty": b"",
        }
        for name, data in bad.items():
            with self.assertRaises(TicError, msg=name):
                parse(data)

    def test_replaces_pattern_and_control_chars(self):
        t = parse(b"Area A\r\nFile f.zip\r\nCrc 1\r\nReplaces ../*\r\nDesc a\x01b\x1bc\r\n")
        self.assertEqual(t.replaces, "")                                         # ungültiges Muster wird verworfen
        self.assertEqual(t.desc, "abc")
        self.assertEqual(parse(b"Area A\r\nFile f.zip\r\nCrc 1\r\nReplaces tool*.zip\r\n").replaces, "tool*.zip")


def cfg_json(hub=True, extra_links=None, freq=True, tic_on=True, import_area=""):
    return {"enabled": True, "address": HUB, "hub": hub, "origin": "Hub",
            "tic": {"enabled": tic_on, "areas": {"UTILS": {"area": "utils", "name": "Utilities"},
                                                 "OTHER": {"area": "other", "name": "Other"}}},
            "freq": {"enabled": freq, "areas": ["utils"], "max_files": 3, "max_mb": 1, "daily": 5,
                     "import_area": import_area},
            "links": [
                {"name": "L1", "address": "2:240/21", "password": "pw1", "tic_password": "tp1", "tic_areas": ["UTILS"],
                 "freq": True, "freq_password": "fp1"},
                {"name": "L2", "address": "2:240/22", "password": "pw2", "tic_password": "tp2", "tic_areas": ["UTILS"]},
                {"name": "L3", "address": "2:240/23", "password": "pw3", "tic_password": "tp3", "tic_areas": ["OTHER"],
                 "freq": True},
                {"name": "L4", "address": "2:240/24", "password": "pw4", "tic_password": "tp4", "tic_areas": ["*"]},
                {"name": "NoPw", "address": "2:240/25", "password": "pw5", "tic_areas": ["UTILS"]}] + (extra_links or [])}


class TicBase(Base):
    hub = True
    tic_on = True
    import_area = ""

    def prepare(self):
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg_json(self.hub, tic_on=self.tic_on,
                                                                          import_area=self.import_area)))

    @property
    def mgr(self):
        return self.server.ftn

    def link(self, addr):
        return self.mgr.link_for(ftn.Addr.parse(addr))

    def drop(self, t=None, data=PAYLOAD, name=None, write_tic=True, file_name=None):
        t = t or make_tic()
        if file_name != "":
            (self.mgr.inbound / (file_name or name or t.file)).write_bytes(data)
        if write_tic:
            (self.mgr.inbound / ((name or t.file) + ".tic")).write_bytes(format_tic(t))
        return t

    def files_in(self, tag="utils"):
        return self.db.list_files(self.db.file_area_by_tag(tag)["id"])

    def out(self, addr):
        return sorted(p.name for p in self.mgr.outbound_files(self.link(addr)))


class TicReceiveTests(TicBase):
    async def test_accepted_file_lands_in_the_area(self):
        self.drop()
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["bad"], res["dupes"]), (1, 0, 0))
        f = self.files_in()[0]
        self.assertEqual((f["name"], f["size"], f["status"], f["description"]), ("utils1.zip", len(PAYLOAD), "ok", "Long text\nsecond line"))
        self.assertEqual(self.server.storage.path(f).read_bytes(), PAYLOAD)
        self.assertEqual(list(self.mgr.inbound.iterdir()), [])
        self.assertEqual(self.db.file_area_by_tag("other")["upload_level"], 255)                  # neu angelegte Bereiche: nur Sysop lädt hoch

    async def test_file_may_arrive_under_a_prefixed_name(self):
        self.drop(file_name="123456_utils1.zip")
        self.assertEqual((await self.mgr.toss())["tic"], 1)

    async def test_hub_forwards_to_subscribers_only(self):
        self.drop()
        await self.mgr.toss()
        self.assertEqual(self.out("2:240/21"), [])                       # nicht zurück an den Absender
        self.assertEqual(self.out("2:240/23"), [])                       # anderer Bereich
        self.assertEqual(self.out("2:240/25"), [])                       # ohne TIC-Passwort
        names = self.out("2:240/22")
        self.assertEqual(len(names), 2)
        self.assertEqual(len(self.out("2:240/24")), 2)
        d = self.mgr.out_dir(self.link("2:240/22"))
        self.assertEqual((d / "utils1.zip").read_bytes(), PAYLOAD)
        t = parse((d / next(n for n in names if n.endswith(".tic"))).read_bytes())
        self.assertEqual((t.from_, t.to, t.pw, t.area, t.crc, t.size), (HUB, "2:240/22", "tp2", "UTILS", crc(PAYLOAD), len(PAYLOAD)))
        self.assertEqual(t.ldesc, ["Long text", "second line"])
        self.assertTrue(t.path[-1].startswith(HUB + " "))
        self.assertEqual(len(t.path), 2)
        self.assertEqual({tic._addr_of(x) for x in t.seenby}, {HUB, "2:240/21", "2:240/22", "2:240/24"})

    async def test_not_forwarded_to_links_that_already_saw_it(self):
        self.drop(make_tic(seenby=["2:240/21", "2:240/22"], path=["2:240/21 1 x", "2:240/22 2 y"]))
        await self.mgr.toss()
        self.assertEqual(self.out("2:240/22"), [])
        self.assertEqual(len(self.out("2:240/24")), 2)

    async def test_leaf_does_not_forward(self):
        self.mgr.cfg.hub = False
        self.drop()
        self.assertEqual((await self.mgr.toss())["tic"], 1)
        self.assertEqual(self.out("2:240/22"), [])

    async def test_rejections(self):
        cases = {
            "wrong password": make_tic(pw="nope"),
            "empty password": make_tic(pw=""),
            "unknown sender": make_tic(frm="2:240/99"),
            "no sender": make_tic(frm=""),
            "no tic password configured": make_tic(frm="2:240/25", pw=""),
            "area not allowed for link": make_tic(area="OTHER"),
            "unknown area": make_tic(area="NOSUCH"),
            "crc mismatch": make_tic(crc=crc(PAYLOAD) ^ 1),
            "size mismatch": make_tic(size=len(PAYLOAD) + 1),
        }
        for n, (why, t) in enumerate(cases.items()):
            t.file = "case%d.zip" % n
            self.drop(t, name=t.file)
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, len(cases)))
        self.assertEqual(self.files_in(), [])
        self.assertEqual(len(list(self.mgr.bad.iterdir())), 2 * len(cases))                      # TIC und Datei je Fall
        self.assertEqual(list(self.mgr.inbound.iterdir()), [])
        for link in ("2:240/22", "2:240/24"):
            self.assertEqual(self.out(link), [])                         # nichts davon wird verteilt

    async def test_wildcard_area_link_and_case_insensitive_password(self):
        self.drop(make_tic(frm="2:240/24", pw="TP4", area="OTHER"))
        self.assertEqual((await self.mgr.toss())["tic"], 1)
        self.assertEqual(len(self.files_in("other")), 1)

    async def test_loop_and_duplicate_detection(self):
        self.drop(make_tic(path=["2:240/21 1 x", HUB + " 2 y"]))
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["dupes"], res["bad"]), (0, 1, 0))
        self.assertEqual((self.files_in(), list(self.mgr.inbound.iterdir())), ([], []))
        self.drop()
        await self.mgr.toss()
        self.drop(make_tic(name="again.zip"), name="again.zip")                 # gleicher Inhalt, anderer Name
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["dupes"]), (0, 1))
        self.assertEqual(len(self.files_in()), 1)

    async def test_waits_for_missing_file_then_expires(self):
        self.drop(file_name="")
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["bad"]), (0, 0))
        self.assertEqual([p.name for p in self.mgr.inbound.iterdir()], ["utils1.zip.tic"])
        (self.mgr.inbound / "utils1.zip").write_bytes(PAYLOAD)
        self.assertEqual((await self.mgr.toss())["tic"], 1)
        # Eine alte TIC ohne Datei wird aufgegeben
        self.drop(make_tic(name="gone.zip"), file_name="")
        old = time.time() - 4 * 86400
        os.utime(self.mgr.inbound / "gone.zip.tic", (old, old))
        res = await self.mgr.toss()
        self.assertEqual(res["bad"], 1)

    async def test_stray_data_files_wait_two_hours(self):
        (self.mgr.inbound / "stray.bin").write_bytes(b"x" * 10)
        res = await self.mgr.toss()
        self.assertEqual((res["bad"], len(list(self.mgr.inbound.iterdir()))), (0, 1))
        old = time.time() - 3 * 3600
        os.utime(self.mgr.inbound / "stray.bin", (old, old))
        self.assertEqual((await self.mgr.toss())["other"], 1)

    async def test_replaces_removes_older_versions_in_that_area_only(self):
        area = self.db.file_area_by_tag("utils")
        other = self.db.file_area_by_tag("other")
        sysop = self.sysop
        from test_phase9 import put_file
        old1 = put_file(self, self.db, area["id"], "tool_1.zip", b"a", sysop)
        old2 = put_file(self, self.db, area["id"], "TOOL_2.ZIP", b"b", sysop)
        keep = put_file(self, self.db, area["id"], "other.zip", b"c", sysop)
        elsewhere = put_file(self, self.db, other["id"], "tool_9.zip", b"d", sysop)
        self.drop(make_tic(name="tool_3.zip", replaces="tool_*.zip"), name="tool_3.zip")
        await self.mgr.toss()
        left = sorted(f["name"] for f in self.files_in())
        self.assertEqual(left, ["other.zip", "tool_3.zip"])
        self.assertFalse((self.server.files_dir / str(old1)).exists())
        self.assertFalse((self.server.files_dir / str(old2)).exists())
        self.assertTrue((self.server.files_dir / str(keep)).exists())
        self.assertEqual([f["name"] for f in self.files_in("other")], ["tool_9.zip"])
        self.assertTrue((self.server.files_dir / str(elsewhere)).exists())

    async def test_replaces_is_capped(self):
        from test_phase9 import put_file
        area = self.db.file_area_by_tag("utils")
        for i in range(30):
            put_file(self, self.db, area["id"], "pack%02d.zip" % i, b"x%d" % i, self.sysop)
        self.drop(make_tic(name="pack99.zip", replaces="pack*.zip"), name="pack99.zip")
        await self.mgr.toss()
        self.assertEqual(len(self.files_in()), 30 - tic.MAX_REPLACE + 1)


class TicDisabledTests(TicBase):
    tic_on = False

    async def test_tic_files_are_not_processed(self):
        self.drop()
        res = await self.mgr.toss()
        self.assertEqual((res["tic"], res["other"]), (0, 2))
        self.assertEqual(self.files_in() if self.db.file_area_by_tag("utils") else [], [])


class FreqServeTests(TicBase):
    def serve(self, addr, text):
        tmp = self.mgr.freq.new_tmp()
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        return sorted(p.name for p in self.mgr.freq.serve(self.link(addr), text, tmp))

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.mgr.cfg.freq_daily = 100
        d = self.mgr.freq.dir
        (d / "readme.txt").write_bytes(b"read me")
        (d / "Tool.ZIP").write_bytes(b"zipdata")
        (d / "big.bin").write_bytes(b"x" * (1024 * 1024 + 1))
        from test_phase9 import put_file
        put_file(self, self.db, self.db.file_area_by_tag("utils")["id"] if self.db.file_area_by_tag("utils") else 1,
                 "fromarea.zip", b"area file", self.sysop)

    async def test_names_wildcards_and_areas(self):
        self.assertEqual(self.serve("2:240/21", "readme.txt !fp1\r\n"), ["readme.txt"])
        self.assertEqual(self.serve("2:240/21", "README.TXT !FP1\r\n"), ["readme.txt"])         # ohne Groß-/Kleinschreibung
        self.assertEqual(self.serve("2:240/21", "*.zip !fp1\r\n"), ["Tool.ZIP", "fromarea.zip"])
        self.assertEqual(self.serve("2:240/21", "fromarea.zip !fp1\r\n"), ["fromarea.zip"])
        self.assertEqual(self.serve("2:240/21", "read??.txt !fp1\r\nnothing.zip !fp1\r\n"), ["readme.txt"])

    async def test_password_and_permission(self):
        self.assertEqual(self.serve("2:240/21", "readme.txt\r\n"), [])                         # Passwort fehlt
        self.assertEqual(self.serve("2:240/21", "readme.txt !wrong\r\n"), [])
        self.assertEqual(self.serve("2:240/23", "readme.txt\r\n"), ["readme.txt"])             # Link ohne Passwort
        self.assertEqual(self.serve("2:240/22", "readme.txt\r\n"), [])                         # Link ohne FREQ-Recht
        self.mgr.cfg.freq_enabled = False
        self.assertEqual(self.serve("2:240/23", "readme.txt\r\n"), [])

    async def test_limits_and_hostile_names(self):
        self.assertEqual(self.serve("2:240/23", "big.bin\r\n"), [])                            # größer als max_mb
        names = ["../../etc/passwd", "..\\x", "/etc/passwd", "a/b", "readme.txt;rm", "$HOME", "*" * 200, "readme.txt\x00"]
        self.assertEqual(self.serve("2:240/23", "\r\n".join(names) + "\r\n"), [])
        (self.mgr.freq.dir / "a.txt").write_bytes(b"1")
        (self.mgr.freq.dir / "b.txt").write_bytes(b"2")
        (self.mgr.freq.dir / "c.txt").write_bytes(b"3")
        self.assertEqual(len(self.serve("2:240/23", "*.txt\r\n")), 3)                          # max_files = 3
        # tägliches Limit (5): drei sind verbraucht, zwei weitere gehen noch
        self.mgr.cfg.freq_daily = 5
        self.assertEqual(len(self.serve("2:240/23", "*\r\n")), 2)
        self.assertEqual(self.serve("2:240/23", "readme.txt\r\n"), [])
        self.assertEqual(self.serve("2:240/21", "readme.txt !fp1\r\n"), ["readme.txt"])          # anderer Link hat sein eigenes Limit

    async def test_symlinks_in_the_freq_folder_are_ignored(self):
        os.symlink("/etc/hosts", self.mgr.freq.dir / "hosts.txt")
        self.assertEqual(self.serve("2:240/23", "hosts.txt\r\n"), [])

    async def test_nodelist_magic_name(self):
        self.assertEqual(self.serve("2:240/23", "NODELIST\r\n"), [])
        (self.mgr.nodelist_dir / "nodelist.003").write_bytes(make_list())
        self.assertEqual(self.serve("2:240/23", "nodelist\r\n"), ["nodelist.003"])


class FreqRequestTests(TicBase):
    async def test_request_and_claim(self):
        link = self.link("2:240/21")
        path = self.mgr.freq.request(link, ["tool.zip", "docs*.txt", "bad/name", "x;y"], "pw1")
        self.assertEqual(path.read_bytes(), b"tool.zip !pw1\r\ndocs*.txt !pw1\r\n")
        self.assertEqual(path.suffix, ".req")
        with self.assertRaises(ValueError):
            self.mgr.freq.request(link, ["../x"], "")
        with self.assertRaises(ValueError):
            self.mgr.freq.request(link, ["ok.zip"], "bad pw!")
        (self.mgr.inbound / "tool.zip").write_bytes(b"1")
        (self.mgr.inbound / "docs1.txt").write_bytes(b"2")
        (self.mgr.inbound / "docs2.txt").write_bytes(b"3")
        (self.mgr.inbound / "unrelated.zip").write_bytes(b"4")
        res = await self.mgr.toss()
        self.assertEqual(res["freq"], 3)
        self.assertEqual(sorted(p.name for p in self.mgr.freq.in_dir.iterdir()), ["docs1.txt", "docs2.txt", "tool.zip"])
        self.assertEqual([p.name for p in self.mgr.inbound.iterdir()], ["unrelated.zip"])
        # Exakte Anforderungen sind erledigt, Platzhalter bleiben offen
        (self.mgr.inbound / "tool.zip").write_bytes(b"again")
        (self.mgr.inbound / "docs3.txt").write_bytes(b"5")
        res = await self.mgr.toss()
        self.assertEqual(res["freq"], 1)
        self.assertTrue((self.mgr.freq.in_dir / "docs3.txt").exists())

    async def test_expired_requests_do_not_claim(self):
        self.mgr.freq.request(self.link("2:240/21"), ["old.zip"], "")
        items = json.loads(self.mgr.freq.pending_file.read_text())
        items[0]["t"] = time.time() - 8 * 86400
        self.mgr.freq.pending_file.write_text(json.dumps(items))
        (self.mgr.inbound / "old.zip").write_bytes(b"1")
        self.assertEqual((await self.mgr.toss())["freq"], 0)


class FreqImportTests(TicBase):
    import_area = "utils"

    async def test_answers_go_into_the_file_area(self):
        self.mgr.freq.request(self.link("2:240/21"), ["answer.zip"], "")
        (self.mgr.inbound / "answer.zip").write_bytes(b"answer data")
        self.assertEqual((await self.mgr.toss())["freq"], 1)
        self.assertEqual([f["name"] for f in self.files_in()], ["answer.zip"])
        self.assertEqual(list(self.mgr.freq.in_dir.iterdir()), [])
        self.mgr.freq.request(self.link("2:240/21"), ["answer2.zip"], "")                      # gleicher Inhalt: Dublette
        (self.mgr.inbound / "answer2.zip").write_bytes(b"answer data")
        await self.mgr.toss()
        self.assertEqual(len(self.files_in()), 1)
        self.assertEqual(list(self.mgr.inbound.iterdir()), [])


# --- Zusammenspiel über echtes BinkP -------------------------------------------------------------------
class NetworkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        h = auth.hash_password("password1")
        port = free_port()
        hub = cfg_json()
        hub.update({"binkp_port": port, "binkp_host": "127.0.0.1"})
        hub["links"] = [l for l in hub["links"] if l["name"] in ("L1", "L2")]
        hub["links"][0].update({"freq": False})                                                   # L1 darf nichts anfordern
        hub["links"][1].update({"freq": True, "freq_password": "fp2"})
        leaf = lambda addr, pw, tp: {
            "enabled": True, "address": addr, "origin": "leaf", "hub": False,
            "tic": {"enabled": True, "areas": {"UTILS": {"area": "utils", "name": "Utilities"}}},
            "freq": {"enabled": True, "areas": [], "import_area": ""},
            "links": [{"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": port, "password": pw,
                       "tic_password": tp, "tic_areas": ["UTILS"]}]}
        for name, cfg in (("hub", hub), ("leaf1", leaf("2:240/21", "pw1", "hubpw1")), ("leaf2", leaf("2:240/22", "pw2", "tp2"))):
            (root / name / "config").mkdir(parents=True)
            (root / name / "config" / "ftn.json").write_text(json.dumps(cfg))
        self.servers = {}
        for name in ("hub", "leaf1", "leaf2"):
            s = BBSServer(root / name, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
            await s.start()
            s.db.create_user("sysop", h, level=255)
            self.servers[name] = s

    async def asyncTearDown(self):
        for s in self.servers.values():
            await s.stop()
        for s in self.servers.values():
            s.db.close()
        self.tmp.cleanup()

    async def test_file_travels_leaf_hub_leaf_with_tic(self):
        hub, l1, l2 = (self.servers[n] for n in ("hub", "leaf1", "leaf2"))
        link1 = l1.ftn.cfg.links[0]
        # Leaf1 verteilt eine Datei: Datei + TIC im Ausgang Richtung Hub (Passwort wie beim Hub für L1 eingetragen)
        t = make_tic(name="net.zip", frm="2:240/21", pw="tp1")
        d = l1.ftn.out_dir(link1)
        (d / "net.zip").write_bytes(PAYLOAD)
        (d / "00000001.tic").write_bytes(format_tic(t))
        self.assertEqual(await l1.ftn.poll(link1), "ok: sent 2, received 0")
        await asyncio.sleep(0.5)
        files = hub.db.list_files(hub.db.file_area_by_tag("utils")["id"])
        self.assertEqual([f["name"] for f in files], ["net.zip"])
        self.assertEqual(hub.storage.path(files[0]).read_bytes(), PAYLOAD)
        # Leaf2 holt sie sich vom Hub ab und importiert sie ebenfalls
        self.assertEqual(await l2.ftn.poll(l2.ftn.cfg.links[0]), "ok: sent 0, received 2")
        got = l2.db.list_files(l2.db.file_area_by_tag("utils")["id"])
        self.assertEqual([(f["name"], f["size"]) for f in got], [("net.zip", len(PAYLOAD))])
        self.assertEqual(l2.storage.path(got[0]).read_bytes(), PAYLOAD)
        # Leaf1 bekommt nichts zurück
        self.assertEqual(await l1.ftn.poll(link1), "ok: sent 0, received 0")

    async def test_freq_over_binkp(self):
        hub, l1, l2 = (self.servers[n] for n in ("hub", "leaf1", "leaf2"))
        (hub.ftn.freq.dir / "info.txt").write_bytes(b"information")
        (hub.ftn.freq.dir / "secret.txt").write_bytes(b"secret")
        link = l2.ftn.cfg.links[0]
        l2.ftn.freq.request(link, ["info.txt"], "fp2")
        self.assertEqual(await l2.ftn.poll(link), "ok: sent 1, received 1")
        self.assertEqual((l2.ftn.freq.in_dir / "info.txt").read_bytes(), b"information")
        # Falsches Passwort: nichts kommt zurück, die Verbindung bleibt heil
        l2.ftn.freq.request(link, ["secret.txt"], "wrong")
        self.assertEqual(await l2.ftn.poll(link), "ok: sent 1, received 0")
        self.assertFalse((l2.ftn.freq.in_dir / "secret.txt").exists())
        await asyncio.sleep(0.5)
        self.assertEqual(list(hub.ftn.freq.out_root.iterdir()), [])                           # keine Reste auf dem Hub
        # Ein Link ohne FREQ-Recht bekommt nichts, die .REQ landet als unbrauchbare Datei im bad-Ordner
        l1.ftn.freq.request(l1.ftn.cfg.links[0], ["info.txt"], "")
        self.assertEqual(await l1.ftn.poll(l1.ftn.cfg.links[0]), "ok: sent 1, received 0")
        await asyncio.sleep(0.3)
        self.assertTrue(any(p.suffix == ".req" for p in hub.ftn.bad.iterdir()))


if __name__ == "__main__":
    unittest.main()
