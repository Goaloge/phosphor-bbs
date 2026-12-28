"""Phase 6: QWK-Offline-Mail, FidoNet-Pakete (Tosser/Scanner) und BinkP."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import io
import json
import os
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from phosphor import auth, binkp, ftn, qwk, xfer
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase3 import ClientChannel
from test_phase5a import Base, ENTER, free_port

ME = "2:240/9999"
HUB = "2:240/1"


def build_rep(bbsid, items):
    """items: (Konferenz, an, von, Betreff, Text) -> REP-ZIP-Bytes."""
    out = io.BytesIO()
    out.write(bbsid.encode().ljust(128, b" "))
    for n, (conf, to, frm, subject, text) in enumerate(items, 1):
        body = qwk._body_bytes(text)
        out.write(qwk._header(n, " ", int(time.time()), to, frm, subject, 0, 1 + len(body) // 128, conf))
        out.write(body)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(bbsid + ".MSG", out.getvalue())
    return z.getvalue()


class QwkUnitTests(Base):

    async def test_packet_structure_and_pointers(self):
        db, cfg = self.db, self.server.config
        area = db.area_by_tag("general")
        db.post_message(area["id"], self.sysop, "Hello world", "line one\nline two ä")
        db.post_message(area["id"], self.sysop, "Second", "x" * 300)
        db.post_message(area["id"], self.alice, "My own", "mine")                # eigene Nachrichten sind nicht neu
        db.send_mail(self.sysop, self.alice, "Private", "secret text")
        user = db.get_user(self.alice)
        data, count, pointers = qwk.build_packet(db, cfg, user)
        self.assertEqual(count, 3)
        z = zipfile.ZipFile(io.BytesIO(data))
        self.assertEqual(sorted(z.namelist()), ["BBSNEWS", "CONTROL.DAT", "DOOR.ID", "GOODBYE", "HELLO", "MESSAGES.DAT", "TOREADER.EXT"])
        control = z.read("CONTROL.DAT").decode("cp437").split("\r\n")
        self.assertEqual(control[0], cfg.bbs_name)
        self.assertEqual(control[4], "00000,PHOSPHOR")
        self.assertEqual(control[6], "ALICE")
        self.assertEqual(control[9], "3")
        self.assertIn(str(area["id"]), control)
        dat = z.read("MESSAGES.DAT")
        self.assertEqual(len(dat) % 128, 0)
        self.assertTrue(dat.startswith(b"Produced by"))
        pos, seen = 128, []
        while pos < len(dat):
            h = dat[pos:pos + 128]
            blocks = int(h[116:122])
            self.assertEqual(h[122], 0xE1)
            seen.append((struct.unpack("<H", h[123:125])[0], h[71:96].decode().strip(), h[0:1].decode()))
            pos += blocks * 128
        self.assertEqual(pos, len(dat))
        self.assertEqual(seen, [(0, "Private", "+"), (area["id"], "Hello world", " "), (area["id"], "Second", " ")])
        self.assertIn(bytes([0xE3]), dat)                                        # Zeilenumbruch
        qwk.commit_pointers(db, self.alice, pointers)
        self.assertEqual(qwk.build_packet(db, cfg, db.get_user(self.alice))[1], 0)
        self.assertEqual(db.unread_mail(self.alice), 0)

    async def test_area_selection(self):
        db, cfg = self.db, self.server.config
        general, off = db.area_by_tag("general"), db.area_by_tag("offtopic")
        db.post_message(general["id"], self.sysop, "In general", "a")
        db.post_message(off["id"], self.sysop, "In offtopic", "b")
        db.set_qwk_selection(self.alice, [off["id"]])
        _, count, ptr = qwk.build_packet(db, cfg, db.get_user(self.alice))
        self.assertEqual((count, list(ptr["areas"])), (1, [off["id"]]))
        db.set_qwk_selection(self.alice, [0])                                  # bewusst nichts
        self.assertEqual(qwk.build_packet(db, cfg, db.get_user(self.alice))[1], 0)

    async def test_rep_roundtrip_and_protection(self):
        db = self.db
        general = db.area_by_tag("general")
        sysop_area = {"id": db.create_area("locked", "Locked", write_level=200)}
        user = db.get_user(self.alice)
        rep = build_rep("PHOSPHOR", [
            (general["id"], "ALL", "Somebody Else", "A reply", "Hello from offline\n|15not colored"),
            (0, "sysop", "x", "Private note", "for the sysop"),
            (sysop_area["id"], "ALL", "alice", "Not allowed", "write level too low"),
            (9999, "ALL", "alice", "No such area", "x"),
            (0, "nobody", "alice", "Unknown user", "x"),
            (0, "Network", "alice", "System user", "x"),
            (general["id"], "ALL", "alice", "Empty", "   "),
        ])
        msgs = qwk.parse_rep(rep, "PHOSPHOR")
        self.assertEqual(len(msgs), 7)
        done, problems = qwk.import_messages(db, user, "2026-01-01", msgs, None)
        self.assertEqual(done, 2)
        self.assertEqual(len(problems), 5)
        m = db.get_message(db.message_ids(general["id"])[-1])
        self.assertEqual((m["from_id"], m["from_handle"]), (self.alice, "alice"))      # kein gefälschter Absender
        self.assertEqual(m["subject"], "A reply")
        self.assertEqual(m["body"], "Hello from offline\n|15not colored")
        self.assertEqual(db.unread_mail(self.sysop), 1)
        self.assertEqual(db.usage(self.alice, "2026-01-01")["msgs"], 2)
        # Tageslimit
        done, problems = qwk.import_messages(db, user, "2026-01-01", msgs[:2], 1)
        self.assertEqual((done, len(problems)), (1, 1))

    async def test_rep_validation(self):
        good = build_rep("PHOSPHOR", [(1, "ALL", "a", "s", "t")])
        with self.assertRaises(qwk.RepError):
            qwk.parse_rep(b"not a zip", "PHOSPHOR")
        with self.assertRaises(qwk.RepError):
            qwk.parse_rep(good, "OTHERBBS")                                    # falsche BBS-ID
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("WRONG.MSG", b"x" * 256)
        with self.assertRaises(qwk.RepError):
            qwk.parse_rep(z.getvalue(), "PHOSPHOR")
        # Blockanzahl größer als die Datei
        raw = bytearray(b"PHOSPHOR".ljust(128) + qwk._header(1, " ", 0, "ALL", "a", "s", 0, 99, 1) + b" " * 128)
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("PHOSPHOR.MSG", bytes(raw))
        with self.assertRaises(qwk.RepError):
            qwk.parse_rep(z.getvalue(), "PHOSPHOR")
        # Zip-Bombe: entpackt zu viel
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("PHOSPHOR.MSG", b"PHOSPHOR".ljust(128) + b"\0" * (qwk.MAX_REP_BYTES + 10))
        with self.assertRaises(qwk.RepError):
            qwk.parse_rep(z.getvalue(), "PHOSPHOR")


class QwkFlowTests(Base):
    async def test_download_and_upload_over_telnet(self):
        db = self.db
        area = db.area_by_tag("general")
        db.post_message(area["id"], self.sysop, "For the road", "take me offline")
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("D")
        await c.expect("QWK packet ready: 1 message(s)")
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")
        with tempfile.TemporaryDirectory() as tmp:
            got = await xfer.receive(ClientChannel(c.r, c.w), Path(tmp), 1 << 20)
            self.assertEqual([n for n, _ in got], ["PHOSPHOR.QWK"])
            self.assertIn("MESSAGES.DAT", zipfile.ZipFile(got[0][1]).namelist())
            await c.expect("1 message(s) marked as read")
            await c.expect("press any key")
            c.send(" ")
            await c.expect("Messages")
            self.assertEqual(db.lastread(self.alice, area["id"]), db.message_ids(area["id"])[-1])
            # Zweiter Download: nichts Neues
            c.send("D")
            await c.expect("No new messages")
            # Antwort hochladen
            rep = Path(tmp) / "PHOSPHOR.REP"
            rep.write_bytes(build_rep("PHOSPHOR", [(area["id"], "ALL", "alice", "Re: For the road", "Offline answer")]))
            c.send("U")
            await c.expect("Transfer protocol")
            c.send("Y")
            await c.expect("Ready to receive")
            await xfer.send_ymodem(ClientChannel(c.r, c.w), [("PHOSPHOR.REP", rep)])
            await c.expect("1 message(s) imported, 0 skipped")
        self.assertEqual(db.get_message(db.message_ids(area["id"])[-1])["subject"], "Re: For the road")

    async def test_bad_rep_is_rejected(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("U")
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Ready to receive")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "X.REP"
            bad.write_bytes(b"garbage")
            await xfer.send_ymodem(ClientChannel(c.r, c.w), [("X.REP", bad)])
        await c.expect("not valid")

    async def test_area_chooser(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("S")
        await c.expect("Areas for QWK packets")
        c.send("N" + ENTER)
        await c.expect("Enter = save")
        c.send(ENTER)
        await c.expect("Saved")
        self.assertEqual(self.db.qwk_selection(self.alice), {0})
        c.send("S")
        await c.expect("Areas for QWK packets")
        c.send("A" + ENTER)
        await c.expect("Enter = save")
        c.send(ENTER)
        await c.expect("Saved")
        self.assertIsNone(self.db.qwk_selection(self.alice))


# --- FidoNet ----------------------------------------------------------------
def ftn_config(base, **extra):
    cfg = {"enabled": True, "address": ME, "origin": "Test BBS", "links": [
        {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": 24554, "password": "hubsecret",
         "packet_password": "pktpw", "areas": ["TEST_ECHO"], "netmail": True}],
        "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}}
    cfg.update(extra)
    (base / "config").mkdir(parents=True, exist_ok=True)
    (base / "config" / "ftn.json").write_text(json.dumps(cfg))


class FtnBase(Base):
    def prepare(self):
        ftn_config(self.base)

    @property
    def mgr(self):
        return self.server.ftn

    def packet(self, msgs, password="pktpw", orig=HUB, dest=ME):
        return ftn.write_packet(ftn.Addr.parse(orig), ftn.Addr.parse(dest), password, msgs)

    def echo_msg(self, text, frm="Bob", to="All", subject="Hi", msgid="2:240/1 aaaa0001", area="TEST_ECHO", path=None):
        kl = ["MSGID: " + msgid, "CHRS: CP437 2"] if msgid else []
        body = ftn.format_message(text, kl, ["240/1"], path or ["240/1"], area=area, tear="Test", origin="Hub (2:240/1)")
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        return (a, b, 0, to, frm, subject, body)


class FtnTossTests(FtnBase):
    async def test_areas_created_and_linked(self):
        area = self.db.area_by_tag("testecho")
        self.assertEqual((area["name"], area["echotag"]), ("Test Echo", "TEST_ECHO"))

    async def test_toss_echomail_dupes_and_loops(self):
        (self.mgr.inbound / "a.pkt").write_bytes(self.packet([
            self.echo_msg("hello world\nsecond ä line", subject="Greetings", frm="Bob", to="All"),
            self.echo_msg("same again", msgid="2:240/1 aaaa0001"),                       # Dublette
            self.echo_msg("no msgid", msgid="", subject="nomsgid"),
            self.echo_msg("loop", msgid="2:240/1 aaaa0009", path=["240/1", "240/9999"]),  # wir stehen im PATH
            self.echo_msg("unknown echo", area="OTHER_ECHO", msgid="2:240/1 aaaa0010"),
            self.echo_msg("|15 pipes stay text", msgid="2:240/1 aaaa0011", subject="|CL"),
        ]))
        res = await self.mgr.toss()
        self.assertEqual((res["packets"], res["echo"], res["dupes"], res["held"], res["bad"]), (1, 3, 2, 1, 0))   # unbekanntes Echo wird zurückgehalten
        area = self.db.area_by_tag("testecho")
        msgs = [self.db.get_message(i) for i in self.db.message_ids(area["id"])]
        self.assertEqual([m["subject"] for m in msgs], ["Greetings", "nomsgid", "|CL"])
        m = msgs[0]
        self.assertEqual((m["from_handle"], m["to_name"], m["net_status"], m["origin"]), ("Bob", None, "in", "2:240/1"))
        self.assertIn("hello world\nsecond ä line", m["body"])
        self.assertNotIn("\x01", m["body"])
        self.assertNotIn("AREA:", m["body"])
        self.assertFalse(any((self.mgr.inbound).iterdir()))                              # Eingang leer
        # erneutes Einspielen derselben Pakete: alles Dubletten
        (self.mgr.inbound / "b.pkt").write_bytes(self.packet([self.echo_msg("hello world", msgid="2:240/1 aaaa0001")]))
        self.assertEqual((await self.mgr.toss())["dupes"], 1)
        # Importierte Nachrichten werden nie zurück exportiert
        self.assertEqual(self.mgr.scan(), 0)

    async def test_toss_rejects_bad_packets(self):
        inbound = self.mgr.inbound
        (inbound / "wrongpw.pkt").write_bytes(self.packet([self.echo_msg("x")], password="nope"))
        (inbound / "stranger.pkt").write_bytes(self.packet([self.echo_msg("x")], orig="2:240/777"))
        (inbound / "misdirected.pkt").write_bytes(self.packet([self.echo_msg("x")], dest="2:240/5"))
        (inbound / "garbage.pkt").write_bytes(b"\x00" * 200)
        (inbound / "truncated.pkt").write_bytes(self.packet([self.echo_msg("x")])[:-30])
        (inbound / "partial.pkt.part").write_bytes(b"in progress")                       # wird übersprungen
        res = await self.mgr.toss()
        self.assertEqual((res["bad"], res["other"]), (4, 1))                              # „garbage“ ist gar kein Nachrichtenpaket
        self.assertEqual(res["echo"], 0)
        self.assertEqual((len(list(self.mgr.bad.iterdir())), len(list(self.mgr.other.iterdir()))), (4, 1))
        self.assertEqual([p.name for p in inbound.iterdir()], ["partial.pkt.part"])

    async def test_toss_zip_bundle(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("0001.pkt", self.packet([self.echo_msg("in a bundle", msgid="2:240/1 bbbb0001")]))
            zf.writestr("../evil.txt", b"ignored")
        (self.mgr.inbound / "00f00001.mo0").write_bytes(z.getvalue())
        self.assertEqual((await self.mgr.toss())["echo"], 1)

    async def test_netmail_delivery(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        counter = iter(range(1, 99))
        mk = lambda to, subj, text, dest=b: (a, dest, 1, to, "Fido Friend", subj, ftn.format_message(
            text, ["INTL %s %s" % (dest, HUB), "MSGID: 2:240/1 cccc%04d" % next(counter)], [], [], tear="x"))
        (self.mgr.inbound / "n.pkt").write_bytes(self.packet([
            mk("alice", "Hello Alice", "from far away"),
            mk("ghost", "Lost mail", "nobody here by that name"),
            mk("alice", "Not for us", "x", dest=ftn.Addr.parse("2:240/55")),
        ]))
        res = await self.mgr.toss()
        self.assertEqual((res["netmail"], res["bad"]), (2, 1))
        box = self.db.inbox(self.alice)
        self.assertEqual([(m["subject"], m["from_handle"]) for m in box], [("Hello Alice", "Fido Friend (2:240/1)")])
        sysop_box = self.db.inbox(self.sysop)
        self.assertEqual(sysop_box[0]["subject"], "[for ghost] Lost mail")
        self.assertEqual(self.db.unread_mail(self.alice), 1)


class FtnScanTests(FtnBase):
    async def test_scan_creates_packet_with_kludges(self):
        area = self.db.area_by_tag("testecho")
        plain = self.db.area_by_tag("general")
        mid = self.db.post_message(area["id"], self.alice, "Outbound", "my echo text\nline 2")
        self.db.post_message(plain["id"], self.alice, "Local only", "not networked")
        reply = self.db.post_message(area["id"], self.sysop, "Re: Outbound", "answer", reply_to=mid)
        self.assertEqual(self.mgr.scan(), 2)
        files = self.mgr.outbound_files(self.mgr.cfg.links[0])
        self.assertEqual(len(files), 1)
        orig, dest, pw, msgs = ftn.read_packet(files[0].read_bytes())
        self.assertEqual((str(orig), str(dest), pw), (ME, HUB, "pktpw"))
        self.assertEqual([m.subject for m in msgs], ["Outbound", "Re: Outbound"])
        m = msgs[0]
        self.assertEqual((m.area, m.frm, m.to), ("TEST_ECHO", "alice", "All"))
        self.assertTrue(m.msgid.startswith(ME + " "))
        self.assertEqual(m.path, ["240/9999"])
        self.assertEqual(m.seenby, ["240/1", "9999"])
        self.assertEqual(m.origin_addr, ME)
        self.assertIn("my echo text", m.body)
        self.assertEqual(msgs[1].reply, m.msgid)
        self.assertEqual(self.db.get_message(mid)["net_status"], "sent")
        self.assertEqual(self.mgr.scan(), 0)                                             # nichts doppelt
        # Gegenprobe: derselbe Scan-Output wird von einem zweiten BBS als Echomail akzeptiert
        self.assertEqual(self.db.get_message(reply)["msgid"], msgs[1].msgid)

    async def test_netmail_out_and_unlinked_echo(self):
        self.db.add_netmail_out(self.alice, "Jane Doe", "2:240/1234", "Hi Jane", "netmail text")
        self.db.add_netmail_out(self.alice, "Bad", "garbage", "x", "y")
        orphan = self.db.create_area("lonely", "Lonely")
        self.db.set_echotag(orphan, "UNLINKED")
        mid = self.db.post_message(orphan, self.alice, "No link", "x")
        self.assertEqual(self.mgr.scan(), 1)
        self.assertEqual(self.db.get_message(mid)["net_status"], "local")
        _, _, _, msgs = ftn.read_packet(self.mgr.outbound_files(self.mgr.cfg.links[0])[0].read_bytes())
        m = msgs[0]
        self.assertEqual((m.area, str(m.dest), m.to, m.frm, m.attr & 1), ("", "2:240/1234", "Jane Doe", "alice", 1))
        self.assertEqual([n["status"] for n in self.db.conn.execute("SELECT status FROM netmail_out ORDER BY id")],
                         ["sent", "failed"])

    async def test_bundle_output(self):
        link = self.mgr.cfg.links[0]
        link.bundle = True
        self.db.post_message(self.db.area_by_tag("testecho")["id"], self.alice, "Zipped", "x")
        self.mgr.scan()
        f = self.mgr.outbound_files(link)[0]
        self.assertRegex(f.name, r"^[0-9a-f]{8}\.(mo|tu|we|th|fr|sa|su)0$")
        with zipfile.ZipFile(f) as z:
            self.assertEqual(len(z.namelist()), 1)
            ftn.read_packet(z.read(z.namelist()[0]))

    async def test_user_netmail_flow(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("T")
        await c.expect("Recipient name")
        c.send("Jane Doe" + ENTER)
        await c.expect("Recipient address")
        c.send("2:240/1234" + ENTER)
        await c.expect("Subject")
        c.send("From the BBS" + ENTER)
        await c.expect("01> ")
        c.send("Hello Jane" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Netmail queued")
        self.assertEqual(self.db.pending_netmail()[0]["to_addr"], "2:240/1234")
        c.send(" ")
        await c.expect("Messages")
        c.send("T")
        await c.expect("Recipient name")
        c.send("Jane" + ENTER)
        await c.expect("Recipient address")
        c.send("not an address" + ENTER)
        await c.expect("not a valid FidoNet address")


class FtnPacketTests(unittest.TestCase):
    def test_address_parsing(self):
        self.assertEqual(str(ftn.Addr.parse("2:240/1.5@fidonet")), "2:240/1.5")
        for bad in ("", "240/1", "2:240", "a:b/c", "70000:1/1", "2:240/1; rm"):
            with self.assertRaises(ValueError):
                ftn.Addr.parse(bad)

    def test_point_address_roundtrip_and_seenby(self):
        a, b = ftn.Addr.parse("2:240/1.7"), ftn.Addr.parse("2:240/1")
        pkt = ftn.write_packet(a, b, "", [(a, b, 0, "All", "me", "s", "AREA:X\rtext\r")])
        orig, dest, _, msgs = ftn.read_packet(pkt)
        self.assertEqual((str(orig), str(dest)), ("2:240/1.7", "2:240/1"))
        self.assertEqual(ftn.seen_by([ftn.Addr.parse("2:240/1"), ftn.Addr.parse("2:240/9999"),
                                      ftn.Addr.parse("2:250/3")]), ["240/1", "9999", "250/3"])

    def test_charsets_and_hostile_text(self):
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        text = "AREA:T\r\x01CHRS: UTF-8 4\r\x01MSGID: x y\rcafé €\rfoo\x07bar\x1b[31m\x1b]0;x\x1b[6n\r"
        pkt = ftn.write_packet(a, b, "", [(a, b, 0, "All", "x", "s", text)], "utf-8")
        m = ftn.read_packet(pkt)[3][0]
        self.assertEqual(m.body[0], "café €")
        self.assertNotIn("\x07", m.body[1])
        self.assertEqual(m.body[1], "foobar\x1b[31m]0;x[6n")       # Farbfolgen bleiben, anderes wird entschärft

    def test_limits(self):
        with self.assertRaises(ftn.PacketError):
            ftn.read_packet(b"x" * (ftn.MAX_PACKET + 1))
        a, b = ftn.Addr.parse(HUB), ftn.Addr.parse(ME)
        many = [(a, b, 0, "a", "b", "c", "AREA:X\rt\r")] * (ftn.MAX_MESSAGES_PER_PACKET + 1)
        with self.assertRaises(ftn.PacketError):
            ftn.read_packet(ftn.write_packet(a, b, "", many))


# --- BinkP ------------------------------------------------------------------
class BinkpTests(unittest.IsolatedAsyncioTestCase):
    """Zwei BBS-Instanzen (Hub und Leaf) tauschen echte Post über BinkP aus."""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        h = auth.hash_password("password1")
        # Hub (2:240/1): Antwortseite
        hub_cfg = {"enabled": True, "address": HUB, "binkp_port": free_port(), "binkp_host": "127.0.0.1", "links": [
            {"name": "Leaf", "address": ME, "password": "hubsecret", "packet_password": "pktpw", "areas": ["TEST_ECHO"],
             "netmail": True}], "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}}
        (root / "hub" / "config").mkdir(parents=True)
        (root / "hub" / "config" / "ftn.json").write_text(json.dumps(hub_cfg))
        self.hub = BBSServer(root / "hub", Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.hub.start()
        self.hub_user = self.hub.db.create_user("hubuser", h, level=10)
        self.hub.db.create_user("sysop", h, level=255)
        self.binkp_port = self.hub.ftn._binkp.sockets[0].getsockname()[1]
        # Leaf (2:240/9999): ruft an
        leaf_cfg = {"enabled": True, "address": ME, "origin": "Leaf BBS", "links": [
            {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": self.binkp_port, "password": "hubsecret",
             "packet_password": "pktpw", "areas": ["TEST_ECHO"], "netmail": True}],
            "areas": {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}}
        (root / "leaf" / "config").mkdir(parents=True)
        (root / "leaf" / "config" / "ftn.json").write_text(json.dumps(leaf_cfg))
        self.leaf = BBSServer(root / "leaf", Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.leaf.start()
        self.leaf_user = self.leaf.db.create_user("leafuser", h, level=10)
        self.leaf.db.create_user("sysop", h, level=255)

    async def asyncTearDown(self):
        await self.leaf.stop()
        await self.hub.stop()
        self.leaf.db.close()
        self.hub.db.close()
        self.tmp.cleanup()

    async def test_full_exchange_both_directions(self):
        leaf, hub = self.leaf, self.hub
        # Leaf schreibt in den Echo und schickt Netmail; Hub hat selbst Post für das Leaf (Echo + Netmail)
        area = leaf.db.area_by_tag("testecho")
        leaf.db.post_message(area["id"], self.leaf_user, "From the leaf", "leaf says hi")
        leaf.db.add_netmail_out(self.leaf_user, "hubuser", HUB, "Netmail to hub", "private words")
        harea = hub.db.area_by_tag("testecho")
        hub.db.post_message(harea["id"], self.hub_user, "From the hub", "hub says hi")
        hub.ftn.scan()
        link = leaf.ftn.cfg.links[0]
        text = await leaf.ftn.poll(link)
        self.assertEqual(text, "ok: sent 1, received 1")                       # ein Paket (Echo + Netmail) raus, Hub-Paket rein
        await asyncio.sleep(0.5)                                                 # Hub tosst nach der Sitzung
        # Hub hat beides erhalten und eingeordnet
        hub_msgs = [hub.db.get_message(i)["subject"] for i in hub.db.message_ids(harea["id"])]
        self.assertEqual(hub_msgs, ["From the hub", "From the leaf"])
        self.assertEqual([m["subject"] for m in hub.db.inbox(self.hub_user)], ["Netmail to hub"])
        # Leaf hat das Hub-Paket
        leaf_msgs = [leaf.db.get_message(i) for i in leaf.db.message_ids(area["id"])]
        self.assertEqual([m["subject"] for m in leaf_msgs], ["From the leaf", "From the hub"])
        self.assertEqual(leaf_msgs[1]["net_status"], "in")
        # Ausgangsverzeichnisse sind leer (M_GOT bestätigt), Status vermerkt
        self.assertEqual(leaf.ftn.outbound_files(link), [])
        self.assertEqual(hub.ftn.outbound_files(hub.ftn.cfg.links[0]), [])
        self.assertIn("ok", leaf.ftn.status()[0]["last"])
        # Nichts wird doppelt: zweiter Anruf sendet und empfängt nichts
        self.assertEqual(await leaf.ftn.poll(link), "ok: sent 0, received 0")

    async def test_wrong_password_and_unknown_address(self):
        link = self.leaf.ftn.cfg.links[0]
        link.password = "wrong"
        self.assertIn("failed", await self.leaf.ftn.poll(link))
        link.password = "hubsecret"
        link.address = ftn.Addr.parse("2:240/2")                                  # Hub meldet sich als 240/1
        self.assertIn("expected", await self.leaf.ftn.poll(link))
        self.assertEqual(len(self.hub.ftn.cfg.links), 1)

    async def test_failed_auth_counts_for_ip_ban(self):
        link = self.leaf.ftn.cfg.links[0]
        link.password = "wrong"
        for _ in range(self.hub.config.ban_after_fails):
            await self.leaf.ftn.poll(link)
        self.assertTrue(self.hub.guard.banned_now("127.0.0.1"))
        link.password = "hubsecret"
        self.assertIn("failed", await self.leaf.ftn.poll(link))

    async def test_no_cram_plain_password_and_hostile_files(self):
        """Ein selbstgebauter Client: Klartext-Passwort, bösartiger Dateiname, Übergröße."""
        r, w = await asyncio.open_connection("127.0.0.1", self.binkp_port)
        s = binkp.Session(r, w, self.leaf.ftn, True, self.leaf.ftn.cfg.links[0])
        await s.handshake_originator()                                           # normaler Login (CRAM)
        hub_mgr = self.hub.ftn
        s.send_cmd(binkp.M_FIL, "../../evil.pkt 5 1700000000 0")
        s.send_data(b"12345")
        s.send_cmd(binkp.M_FIL, "huge.pkt %d 1700000000 0" % (binkp.MAX_FILE + 1))
        s.send_cmd(binkp.M_EOB)
        await w.drain()
        got = []
        for _ in range(20):
            try:
                is_cmd, data = await s.read_frame()
            except (asyncio.IncompleteReadError, asyncio.TimeoutError):
                break
            if is_cmd and data:
                got.append((data[0], data[1:].decode()))
        w.close()
        cmds = [c for c, _ in got]
        self.assertIn(binkp.M_GOT, cmds)                                         # sauber angenommen ...
        self.assertIn(binkp.M_SKIP, cmds)                                        # ... Übergröße abgelehnt
        await asyncio.sleep(0.3)
        names = [p.name for p in hub_mgr.inbound.iterdir()] + [p.name for p in hub_mgr.bad.iterdir()]
        self.assertFalse(any("evil" == n or ".." in n or "/" in n for n in names), names)
        self.assertFalse((Path(self.tmp.name) / "evil.pkt").exists())
        self.assertFalse((Path(self.tmp.name) / "hub" / "evil.pkt").exists())

    async def test_unreachable_uplink_is_reported(self):
        link = self.leaf.ftn.cfg.links[0]
        link.port = 1                                                            # nichts hört dort zu
        self.assertIn("failed", await self.leaf.ftn.poll(link))
        self.assertIn("failed", self.leaf.ftn.status()[0]["last"])


class FtnDisabledTests(Base):
    async def test_without_config_nothing_runs(self):
        self.assertFalse(self.server.ftn.cfg.enabled)
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("T")
        await c.expect("not set up")


if __name__ == "__main__":
    unittest.main()
