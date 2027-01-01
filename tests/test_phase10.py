"""Phase 10: FidoNet-Nodelist - Parser, Suche, Routing, Host-Auflösung, Import, Benutzeroberfläche."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from phosphor import auth, ftn, nodelist
from phosphor.config import Config
from phosphor.nodelist import Nodelist, NodelistError, crc16, find_latest
from phosphor.server import BBSServer
from test_phase5a import Base, ENTER, free_port

BODY = (
    ";\r\n"
    "Zone,2,Europe,Somewhere,Zone_Coord,-Unpublished-,300,CM,XA\r\n"
    "Region,24,Germany,Berlin,Reg_Coord,-Unpublished-,300,CM\r\n"
    "Host,240,Test_Net,Hamburg,Net_Coord,-Unpublished-,300,CM,IBN:binkp.net240.example,INA:net240.example\r\n"
    "Hub,1,Hub_BBS,Hamburg,Hub_Sysop,-Unpublished-,300,CM,IBN,INA:hub1.example.org\r\n"
    ",10,Alpha_BBS,Hamburg,Alice_A,-Unpublished-,300,CM,IBN:24555,INA:alpha.example.org\r\n"
    ",11,Beta_BBS,Bremen,Bob_B,-Unpublished-,300,CM,IBN:beta.example.org:2400\r\n"
    "Pvt,12,Private_BBS,Kiel,Pat_P,000-000-0000,300,CM\r\n"
    "Down,13,Gone_BBS,Lübeck,Gina_G,-Unpublished-,300,CM,IBN,INA:gone.example.org\r\n"
    "Hold,14,Held_BBS,Rostock,Hal_H,-Unpublished-,300,CM\r\n"
    "Hub,20,Second_Hub,Kassel,Sam_S,-Unpublished-,300,CM,IBN,INA:h20.example.org\r\n"
    ",21,Node21,Kassel,Ned_N,-Unpublished-,300,CM,IBN,INA:bad host;rm\r\n"
    "Host,250,Other_Net,Wien,Oto_O,-Unpublished-,300,CM\r\n"
    ",5,Five_BBS,Wien,Fay_F,-Unpublished-,300,CM\r\n"
    "Zone,1,North_America,Elsewhere,Zed_Z,-Unpublished-,300,CM\r\n"
    "Host,100,NA_Net,Boston,Nan_N,-Unpublished-,300,CM\r\n"
    ",1,US_BBS,Boston,Ula_U,-Unpublished-,300,CM\r\n"
).encode("latin-1")


def make_list(day=3, crc=True, body=BODY, tail=b"\x1a"):
    head = ";A FidoNet Nodelist for Friday, January 3, 2025 -- Day number %03d" % day
    if crc:
        head += " : %d" % crc16(body)
    return head.encode("latin-1") + b"\r\n" + body + tail


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.nl = Nodelist.parse(make_list())

    def test_structure_and_header(self):
        nl = self.nl
        self.assertEqual((len(nl), nl.day, nl.crc_ok, nl.skipped), (16, 3, True, 0))
        self.assertTrue(nl.title.startswith("A FidoNet Nodelist"))
        self.assertEqual(nl.get(2, 2, 0).kind, "Zone")
        self.assertEqual((nl.get(2, 24, 0).kind, nl.get(2, 240, 0).kind), ("Region", "Host"))
        a = nl.get(2, 240, 10)
        self.assertEqual((a.name, a.sysop, a.location, a.hub, a.kind, a.address), ("Alpha BBS", "Alice A", "Hamburg", 1, "", "2:240/10"))
        self.assertEqual(nl.get(2, 240, 21).hub, 20)                       # gehört zum zweiten Hub
        self.assertEqual(nl.get(2, 250, 5).hub, 0)                         # neuer Host: Hub zurückgesetzt
        self.assertEqual(nl.get(1, 100, 1).address, "1:100/1")             # zweite Zone
        self.assertIsNone(nl.get(2, 100, 1))
        self.assertEqual((nl.hub_of(a).address, nl.host_of(a).address), ("2:240/1", "2:240/0"))
        self.assertIsNone(nl.hub_of(nl.get(2, 250, 5)))
        self.assertEqual((nl.get(2, 240, 12).kind, nl.get(2, 240, 12).down), ("Pvt", False))
        self.assertTrue(nl.get(2, 240, 13).down and nl.get(2, 240, 14).down)
        self.assertEqual(nl.get(2, 240, 13).location, "Lübeck")

    def test_internet_flags(self):
        nl = self.nl
        self.assertEqual(nl.get(2, 240, 10).inet(), ("alpha.example.org", 24555))
        self.assertEqual(nl.get(2, 240, 11).inet(), ("beta.example.org", 2400))
        self.assertEqual(nl.get(2, 240, 1).inet(), ("hub1.example.org", 24554))
        self.assertEqual(nl.get(2, 240, 0).inet(), ("binkp.net240.example", 24554))
        self.assertIsNone(nl.get(2, 240, 12).inet())                         # kein IBN
        self.assertIsNone(nl.get(2, 240, 21).inet())                         # ungültiger Hostname wird nicht übernommen

    def test_crc_variants(self):
        self.assertIsNone(Nodelist.parse(make_list(crc=False)).crc_ok)
        self.assertTrue(Nodelist.parse(make_list(tail=b"")).crc_ok)
        bad = make_list().replace(b"Alpha_BBS", b"Alpha_BBX")
        self.assertFalse(Nodelist.parse(bad).crc_ok)
        self.assertEqual(crc16(b"123456789"), 0x31C3)                          # Standardwert für CRC-16/XMODEM
        lf = make_list(body=BODY.replace(b"\r\n", b"\n")).replace(b"\r\n", b"\n")
        self.assertTrue(Nodelist.parse(lf).crc_ok)                             # reine LF-Datei

    def test_search(self):
        nl = self.nl
        addrs = lambda q, **kw: [n.address for n in nl.search(q, **kw)]
        self.assertEqual(addrs("2:240/10"), ["2:240/10"])
        self.assertEqual(addrs("alpha"), ["2:240/10"])
        self.assertEqual(addrs("bob"), ["2:240/11"])
        self.assertEqual(addrs("bremen"), ["2:240/11"])
        self.assertIn("2:240/21", addrs("2:240/2"))
        self.assertEqual(len(addrs("2:240/*")), 9)
        self.assertEqual(len(addrs("2:240/*", limit=3)), 3)
        self.assertEqual(addrs("   "), [])
        self.assertEqual(addrs("zzzz"), [])
        self.assertEqual(addrs("ALICE"), ["2:240/10"])                         # ohne Groß-/Kleinschreibung

    def test_hostile_and_broken_input(self):
        junk = (BODY + b"garbage line\r\nFoo,1,2,3,4,5,6\r\n,99999,x,y,z,1,2\r\n,notnum,x,y,z,1,2\r\nZone,70000,a,b,c,d,e\r\n"
                + b",7,Short\r\n" + b"\x00\xff\xfe binary \x01\r\n")
        nl = Nodelist.parse(make_list(body=junk))
        self.assertEqual(len(nl), 16)
        self.assertEqual(nl.skipped, 7)
        # Einträge vor der ersten Zone/Host-Zeile werden ignoriert
        orphan = Nodelist.parse(b",5,Early,X,Y,1,2\r\nZone,2,Z,a,b,c,d\r\nHost,5,H,a,b,c,d\r\n,1,N,a,b,c,d\r\n")
        self.assertEqual(sorted(orphan.nodes), [(2, 2, 0), (2, 5, 0), (2, 5, 1)])
        self.assertEqual(orphan.skipped, 1)
        for bad in (b"", b"; only comments\r\n;more\r\n", b"\x00" * 100, b"hello world"):
            with self.assertRaises(NodelistError):
                Nodelist.parse(bad)
        with self.assertRaises(NodelistError):
            Nodelist.parse(b"x" * (nodelist.MAX_FILE + 1))
        with self.assertRaises(NodelistError):
            Nodelist.parse(b"\n" * (nodelist.MAX_LINES + 2))
        # zu lange Felder werden gekürzt, Steuerzeichen schaden nicht
        long = Nodelist.parse(b"Zone,2,Z,a,b,c,d\r\nHost,3,H,a,b,c,d\r\n,1," + b"N" * 500 + b",l,s,p,300," + b"F" * 500 + b"\r\n")
        n = long.get(2, 3, 1)
        self.assertEqual((len(n.name), len(n.flags[0])), (60, 60))


class FileTests(unittest.TestCase):
    def test_load_zip_plain_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "nodelist.003").write_bytes(make_list())
            self.assertEqual(len(Nodelist.load(d / "nodelist.003")), 16)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("README.TXT", b"hello")
                z.writestr("NODELIST.010", make_list(day=10))
            (d / "nodelist.z10").write_bytes(buf.getvalue())
            nl = Nodelist.load(d / "nodelist.z10")
            self.assertEqual((len(nl), nl.day, nl.path), (16, 10, "nodelist.z10"))
            (d / "bad.z01").write_bytes(b"PK\x03\x04 not really a zip")
            with self.assertRaises(NodelistError):
                Nodelist.load(d / "bad.z01")
            empty = io.BytesIO()
            with zipfile.ZipFile(empty, "w"):
                pass
            (d / "empty.zip").write_bytes(empty.getvalue())
            with self.assertRaises(NodelistError):
                Nodelist.load(d / "empty.zip")
            os.symlink(d / "nodelist.003", d / "link.003")
            with self.assertRaises(NodelistError):
                Nodelist.load(d / "link.003")
            with self.assertRaises(NodelistError):
                Nodelist.load(d / "missing")

    def test_find_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.assertIsNone(find_latest(d, "nodelist.*"))
            self.assertIsNone(find_latest(d / "nope", "nodelist.*"))
            for i, name in enumerate(["NODELIST.001", "nodelist.010", "other.txt", "nodelist.020.part"]):
                (d / name).write_bytes(b"x")
                os.utime(d / name, (1000 + i, 1000 + i))
            self.assertEqual(find_latest(d, "nodelist.*").name, "nodelist.010")          # .part wird ignoriert
            self.assertEqual(find_latest(d, "NODELIST.*").name, "nodelist.010")


# --- Anbindung an den FTN-Manager -------------------------------------------------------------
ME = "2:240/9999"


def hub_cfg(extra=None, links=None, **kw):
    cfg = {"enabled": True, "address": ME, "hub": True, "origin": "Test", "areas": {}, "links": links or [
        {"name": "Hub1", "address": "2:240/1", "password": "p1", "netmail": True},
        {"name": "Net250", "address": "2:250/0", "password": "p2", "netmail": True},
        {"name": "Up", "address": "2:1/1", "password": "p3", "netmail": True, "default_route": True},
        {"name": "Alpha", "address": "2:240/10", "password": "p4", "netmail": True, "use_nodelist": True},
        {"name": "Fixed", "address": "2:240/11", "password": "p5", "host": "fixed.example", "port": 1234, "use_nodelist": True},
        {"name": "Gone", "address": "2:240/13", "password": "p6", "use_nodelist": True},
        {"name": "Plain", "address": "2:240/12", "password": "p7", "use_nodelist": True},
        {"name": "Nowhere", "address": "2:240/77", "password": "p8", "use_nodelist": True}]}
    cfg.update(kw)
    return cfg


class NodelistBase(Base):
    ftn_extra = {}

    def prepare(self):
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "ftn.json").write_text(json.dumps(hub_cfg(**self.ftn_extra)))
        d = self.base / "data" / "ftn" / "nodelist"
        d.mkdir(parents=True, exist_ok=True)
        (d / "nodelist.003").write_bytes(make_list())

    @property
    def mgr(self):
        return self.server.ftn

    def link(self, addr):
        return self.mgr.link_for(ftn.Addr.parse(addr))


class IntegrationTests(NodelistBase):
    async def test_loaded_at_start(self):
        nl = self.mgr.nodelist
        self.assertEqual((len(nl), nl.path), (16, "nodelist.003"))

    async def test_routing_prefers_nodelist_over_default(self):
        r = lambda d: (lambda l: l and l.name)(self.mgr.route_link(ftn.Addr.parse(d)))
        self.assertEqual(r("2:240/21"), "Up")                     # hängt am Hub 20 und Host 240/0: beides keine Links
        self.assertEqual(r("2:240/10"), "Alpha")                  # direkter Link gewinnt
        self.assertEqual(r("2:250/5"), "Net250")                  # Host des Netzes 250 ist ein Link
        self.assertEqual(r("2:99/1"), "Up")                       # unbekannt -> Standardroute

    async def test_hub_membership_routing(self):
        r = lambda d: (lambda l: l and l.name)(self.mgr.route_link(ftn.Addr.parse(d)))
        # 2:240/14 (Hold) hängt am Hub 1 -> Hub1 ist ein Link und bekommt die Post
        self.assertEqual(r("2:240/14"), "Hub1")
        self.assertEqual(r("2:240/22"), "Up")                     # nicht in der Liste, Host 240/0 ist kein Link
        self.mgr.nodelist = None
        self.assertEqual(r("2:250/5"), "Up")                      # ohne Nodelist nur Muster und Standardroute

    async def test_endpoint_resolution(self):
        ep = lambda a: self.mgr.endpoint(self.link(a))
        self.assertEqual(ep("2:240/10"), ("alpha.example.org", 24555))
        self.assertEqual(ep("2:240/11"), ("fixed.example", 1234))      # eingetragener Host schlägt Nodelist
        self.assertIsNone(ep("2:240/13"))                             # down
        self.assertIsNone(ep("2:240/12"))                             # kein IBN
        self.assertIsNone(ep("2:240/77"))                             # nicht in der Liste
        self.assertIsNone(ep("2:240/1"))                              # use_nodelist nicht gesetzt
        self.assertEqual(await self.mgr.poll(self.link("2:240/12")), "no host configured")
        st = {s["name"]: s["host"] for s in self.mgr.status()}
        self.assertEqual((st["Alpha"], st["Plain"], st["Hub1"]), ("(nodelist)", "(nodelist)", ""))

    async def test_reload_on_change_and_keeps_old_on_error(self):
        d = self.mgr.nodelist_dir
        self.assertEqual(self.mgr.reload_nodelist(), "unchanged")
        newer = make_list(day=10, body=BODY + b",30,Newcomer,Ulm,Nina_N,-Unpublished-,300,CM\r\n")
        (d / "nodelist.010").write_bytes(newer)
        os.utime(d / "nodelist.010", (time.time() + 10, time.time() + 10))
        self.assertIn("loaded nodelist.010", self.mgr.reload_nodelist())
        self.assertEqual(len(self.mgr.nodelist), 17)
        (d / "nodelist.011").write_bytes(b"garbage only")
        os.utime(d / "nodelist.011", (time.time() + 20, time.time() + 20))
        self.assertTrue(self.mgr.reload_nodelist().startswith("error"))
        self.assertEqual(len(self.mgr.nodelist), 17)               # alte Liste bleibt aktiv
        self.assertEqual(self.mgr.reload_nodelist(), "unchanged")  # und wird nicht dauernd neu versucht
        self.assertTrue(self.mgr.reload_nodelist(force=True).startswith("error"))    # force liest die kaputte 011 erneut
        self.assertEqual(len(self.mgr.nodelist), 17)


class InboundTests(NodelistBase):
    ftn_extra = {"nodelist_accept_inbound": True}

    async def test_valid_list_is_taken_over_and_old_ones_pruned(self):
        d = self.mgr.nodelist_dir
        for i in range(5):
            (d / ("nodelist.00%d" % i)).write_bytes(b"x")
            os.utime(d / ("nodelist.00%d" % i), (100 + i, 100 + i))
        fresh = make_list(day=17, body=BODY + b",31,Fresh,Ulm,Nina_N,-Unpublished-,300,CM\r\n")
        (self.mgr.inbound / "NODELIST.017").write_bytes(fresh)
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (1, 0))
        self.assertEqual(self.mgr.nodelist.get(1, 100, 31).name, "Fresh")
        self.assertEqual(len([p for p in d.iterdir()]), 4)                         # nur die letzten vier bleiben
        self.assertFalse((self.mgr.inbound / "NODELIST.017").exists())

    async def test_wrong_crc_missing_crc_and_garbage_are_rejected(self):
        tampered = make_list(day=18).replace(b"Alpha_BBS", b"Evil_BBS_")
        (self.mgr.inbound / "NODELIST.018").write_bytes(tampered)
        (self.mgr.inbound / "NODELIST.019").write_bytes(make_list(day=19, crc=False))
        (self.mgr.inbound / "nodelist.z20").write_bytes(b"garbage")
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["bad"]), (0, 3))
        self.assertEqual(self.mgr.nodelist.get(2, 240, 10).name, "Alpha BBS")        # alte Liste unverändert
        self.assertEqual(len(list(self.mgr.bad.iterdir())), 3)

    async def test_other_names_are_still_treated_as_packets(self):
        (self.mgr.inbound / "nodelist.txt").write_bytes(make_list())
        (self.mgr.inbound / "nodelist.0031").write_bytes(make_list())
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["other"]), (0, 2))


class InboundOffTests(NodelistBase):
    async def test_disabled_by_default(self):
        (self.mgr.inbound / "NODELIST.017").write_bytes(make_list(day=17))
        res = await self.mgr.toss()
        self.assertEqual((res["nodelist"], res["other"]), (0, 1))                     # wie jede Datei, die keine Post ist
        self.assertEqual(self.mgr.nodelist.path, "nodelist.003")


class UserInterfaceTests(NodelistBase):
    ftn_extra = {"nodelist_strict": False}

    async def to_messages(self, name="alice"):
        c = await self.telnet_login(name)
        c.send("M")
        await c.expect("Messages")
        return c

    async def test_search(self):
        c = await self.to_messages()
        c.send("L")
        await c.expect("(16 nodes)")
        await c.expect("Search")
        c.send("alpha" + ENTER)
        await c.expect("2:240/10")
        await c.expect("Alpha BBS")
        await c.expect("Alice A")
        await c.expect("Hamburg")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Messages")
        c.send("L")
        await c.expect("Search")
        c.send("nosuchthing" + ENTER)
        await c.expect("Nothing found")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Messages")
        c.send("L")
        await c.expect("Search")
        c.send("2:240/*" + ENTER)
        await c.expect("Hits 1-6 of 9")                          # mehr Treffer als eine Seite: weiterblättern
        c.send(ENTER)
        await c.expect("2:240/21")
        await c.expect("press any key")

    async def test_netmail_checks(self):
        c = await self.to_messages()
        # bekannter Knoten: Empfänger wird angezeigt
        c.send("T")
        await c.expect("Recipient name")
        c.send("Alice" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/10" + ENTER)
        await c.expect("To: Alpha BBS")
        await c.expect("Subject")
        c.send(ENTER)                                   # ohne Betreff -> Abbruch
        await c.expect("Cancelled")
        # Knoten, der down ist: Nachfrage, Nein bricht ab
        c.send("T")
        await c.expect("Recipient name")
        c.send("Gina" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/13" + ENTER)
        await c.expect("listed as down")
        c.send("N")
        await c.expect("Cancelled")
        # unbekannter Knoten: Nachfrage (nicht strikt)
        c.send("T")
        await c.expect("Recipient name")
        c.send("Nobody" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/4242" + ENTER)
        await c.expect("not in the nodelist. Send anyway")
        c.send("N")
        await c.expect("Cancelled")
        # Punkt-Adresse: es zählt der Boss-Knoten
        c.send("T")
        await c.expect("Recipient name")
        c.send("Pointy" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/10.3" + ENTER)
        await c.expect("To: Alpha BBS")


class StrictTests(NodelistBase):
    ftn_extra = {"nodelist_strict": True}

    async def test_unknown_node_is_refused(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("T")
        await c.expect("Recipient name")
        c.send("Nobody" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/4242" + ENTER)
        await c.expect("That node is not in the nodelist.")


class NoNodelistTests(Base):
    async def test_search_without_nodelist(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("L")
        await c.expect("No FidoNet nodelist is loaded")


class SysopStatusTests(NodelistBase):
    async def test_admin_shows_and_reloads(self):
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        c.send("W")
        await c.expect("Nodelist:")
        await c.expect("nodelist.003, 16 nodes")
        c.send("N")
        await c.expect("loaded nodelist.003 (16 nodes)")


# --- BinkP über einen Host aus der Nodelist -----------------------------------------------------------
class NodelistPollTests(unittest.IsolatedAsyncioTestCase):
    async def test_poll_uses_address_from_nodelist(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        h = auth.hash_password("password1")
        port = free_port()
        hub_cfg_ = {"enabled": True, "address": "2:240/1", "hub": True, "binkp_port": port, "binkp_host": "127.0.0.1",
                    "areas": {"TEST_ECHO": {"area": "testecho", "name": "T"}},
                    "links": [{"name": "Leaf", "address": "2:240/10", "password": "pw", "packet_password": "k",
                               "areas": ["TEST_ECHO"]}]}
        # Das Blatt hat KEINEN Host eingetragen - der kommt aus der Nodelist (IBN:127.0.0.1:port)
        leaf_cfg = {"enabled": True, "address": "2:240/10", "areas": {"TEST_ECHO": {"area": "testecho", "name": "T"}},
                    "links": [{"name": "Hub", "address": "2:240/1", "password": "pw", "packet_password": "k",
                               "areas": ["TEST_ECHO"], "use_nodelist": True}]}
        body = ("Zone,2,Z,a,b,c,300\r\nHost,240,H,a,b,c,300\r\n,1,Hub,Ham,Sys,-Unpublished-,300,CM,IBN:127.0.0.1:%d\r\n"
                % port).encode()
        for name, cfg in (("hub", hub_cfg_), ("leaf", leaf_cfg)):
            (root / name / "config").mkdir(parents=True)
            (root / name / "config" / "ftn.json").write_text(json.dumps(cfg))
        (root / "leaf" / "data" / "ftn" / "nodelist").mkdir(parents=True)
        (root / "leaf" / "data" / "ftn" / "nodelist" / "nodelist.001").write_bytes(make_list(body=body))
        hub = BBSServer(root / "hub", Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        leaf = BBSServer(root / "leaf", Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await hub.start()
        await leaf.start()
        try:
            user = leaf.db.create_user("leafy", h, level=10)
            area = leaf.db.area_by_tag("testecho")
            leaf.db.post_message(area["id"], user, "Via nodelist", "found the hub by its nodelist entry")
            self.assertEqual(leaf.ftn.endpoint(leaf.ftn.cfg.links[0]), ("127.0.0.1", port))
            self.assertEqual(await leaf.ftn.poll(leaf.ftn.cfg.links[0]), "ok: sent 1, received 0")
            await asyncio.sleep(0.5)
            harea = hub.db.area_by_tag("testecho")
            self.assertEqual([hub.db.get_message(i)["subject"] for i in hub.db.message_ids(harea["id"])], ["Via nodelist"])
        finally:
            await leaf.stop()
            await hub.stop()
            leaf.db.close()
            hub.db.close()


if __name__ == "__main__":
    unittest.main()
