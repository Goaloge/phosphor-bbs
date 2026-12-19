"""Phase 8: FidoNet-Hub - Echomail-Weiterleitung, Netmail-Routing, AreaFix."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from phosphor import auth, ftn
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase5a import Base, free_port

ME = "2:240/9999"
A, B, C, U = "2:240/10", "2:240/11", "2:240/12", "2:1/1"


def hub_config(hub=True):
    links = [
        {"name": "A", "address": A, "password": "pwA", "packet_password": "pkA", "areas": ["TEST_ECHO"],
         "netmail": True, "areafix_password": "afA", "areafix_allow": ["NEW_*"], "route": ["2:250/*"]},
        {"name": "B", "address": B, "password": "pwB", "packet_password": "pkB", "areas": ["TEST_ECHO"], "netmail": True},
        {"name": "C", "address": C, "password": "pwC", "packet_password": "pkC", "areas": [], "netmail": False},
        {"name": "U", "address": U, "password": "pwU", "packet_password": "pkU", "areas": ["TEST_ECHO"],
         "netmail": True, "default_route": True},
    ]
    areas = {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}, "NEW_ECHO": {"area": "newecho", "name": "New"},
             "SECRET": {"area": "secret", "name": "Secret"}}
    return {"enabled": True, "address": ME, "origin": "Hub BBS", "hub": hub, "links": links, "areas": areas}


PK = {A: "pkA", B: "pkB", C: "pkC", U: "pkU"}
_counter = iter(range(1, 10 ** 6))


def echo_msg(orig, area="TEST_ECHO", subject="Hello", text="body text", seenby=None, path=None, msgid=None, frm="Bob"):
    mid = msgid or "%s %08x" % (orig, next(_counter))
    n = ftn.Addr.parse(orig)
    seenby = seenby if seenby is not None else ["%d/%d" % (n.net, n.node)]
    path = path if path is not None else ["%d/%d" % (n.net, n.node)]
    body = ftn.format_message(text, ["MSGID: " + mid, "CHRS: CP437 2"], seenby, path, area=area, tear="T",
                              origin="Somewhere (%s)" % orig)
    return (n, ftn.Addr.parse(ME), 0, "All", frm, subject, body)


def net_msg(orig, dest, to="Someone", subject="Private", text="netmail body", vias=(), frm="Carol", private=1):
    o, d = ftn.Addr.parse(orig), ftn.Addr.parse(dest)
    kl = ["INTL %d:%d/%d %d:%d/%d" % (d.zone, d.net, d.node, o.zone, o.net, o.node),
          "MSGID: %s %08x" % (orig, next(_counter)), "CHRS: CP437 2"] + ["Via " + v for v in vias]
    return (o, d, private, to, frm, subject, ftn.format_message(text, kl, [], [], tear="T"))


class HubBase(Base):
    hub = True

    def prepare(self):
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "ftn.json").write_text(json.dumps(hub_config(self.hub)))

    @property
    def mgr(self):
        return self.server.ftn

    async def deliver(self, orig, msgs, password=None):
        pkt = ftn.write_packet(ftn.Addr.parse(orig), ftn.Addr.parse(ME), PK[orig] if password is None else password, msgs)
        (self.mgr.inbound / ("p%d.pkt" % next(_counter))).write_bytes(pkt)
        return await self.mgr.toss()

    def out(self, addr):
        link = self.mgr.link_for(ftn.Addr.parse(addr))
        msgs = []
        for f in self.mgr.outbound_files(link):
            msgs += ftn.read_packet(f.read_bytes())[3]
        return msgs

    def clear_out(self):
        for l in self.mgr.cfg.links:
            for f in self.mgr.outbound_files(l):
                f.unlink()


class HubEchoTests(HubBase):
    async def test_forwarded_to_other_subscribers_only(self):
        res = await self.deliver(A, [echo_msg(A, subject="Spread me", text="line1\nline2", msgid="2:240/10 e0000001")])
        self.assertEqual((res["echo"], res["forwarded"], res["bad"]), (1, 2, 0))
        # lokal gespeichert
        area = self.db.area_by_tag("testecho")
        self.assertEqual([self.db.get_message(i)["subject"] for i in self.db.message_ids(area["id"])], ["Spread me"])
        self.assertEqual(self.out(A), [])                                   # nicht zurück an den Absender
        self.assertEqual(self.out(C), [])                                   # C hat den Echo nicht abonniert
        for dest in (B, U):
            msgs = self.out(dest)
            self.assertEqual(len(msgs), 1, dest)
            m = msgs[0]
            self.assertEqual((m.area, m.subject, m.frm, m.msgid), ("TEST_ECHO", "Spread me", "Bob", "2:240/10 e0000001"))
            self.assertEqual(str(m.dest), dest)
            self.assertIn("line1", m.body)
            self.assertIn("line2", m.body)
            self.assertTrue(any("Origin" in l for l in m.body))              # Tearline/Origin des Verfassers bleiben
            self.assertEqual(m.path, ["240/10", "240/9999"])
            # SEEN-BY enthält Absender, uns und alle Abonnenten
            nodes = ftn.parse_nodes(m.seenby)
            self.assertEqual(nodes, {(240, 10), (240, 9999), (240, 11), (1, 1)})

    async def test_seenby_and_path_prevent_loops(self):
        # B steht schon in SEEN-BY -> bekommt die Nachricht nicht; U steht im PATH -> auch nicht
        res = await self.deliver(A, [echo_msg(A, seenby=["240/10 11"], path=["1/1", "240/10"], msgid="2:240/10 e0000002")])
        self.assertEqual(res["forwarded"], 0)
        self.assertEqual((self.out(B), self.out(U)), ([], []))
        # wir stehen im PATH -> Schleife, wird verworfen
        res = await self.deliver(A, [echo_msg(A, path=["240/10", "240/9999"], msgid="2:240/10 e0000003")])
        self.assertEqual((res["dupes"], res["forwarded"]), (1, 0))

    async def test_dupes_are_not_forwarded_twice(self):
        m = echo_msg(A, msgid="2:240/10 e0000004")
        await self.deliver(A, [m])
        self.clear_out()
        res = await self.deliver(B, [echo_msg(B, msgid="2:240/10 e0000004")])        # selbe MSGID über anderen Weg
        self.assertEqual((res["dupes"], res["forwarded"]), (1, 0))
        self.assertEqual(self.out(U), [])

    async def test_unsubscribed_echo_from_link_is_rejected(self):
        res = await self.deliver(C, [echo_msg(C)])                                  # C abonniert nichts
        self.assertEqual((res["echo"], res["held"], res["forwarded"]), (0, 1, 0))
        res = await self.deliver(A, [echo_msg(A, area="SECRET")])                   # A hat SECRET nicht
        self.assertEqual((res["echo"], res["held"]), (0, 1))
        self.assertEqual((self.out(B), self.out(U)), ([], []))

    async def test_bad_packet_forwards_nothing(self):
        res = await self.deliver(A, [echo_msg(A)], password="wrong")
        self.assertEqual((res["bad"], res["forwarded"]), (1, 0))
        self.assertEqual((self.out(B), self.out(U)), ([], []))

    async def test_local_posts_list_all_subscribers_in_seenby(self):
        area = self.db.area_by_tag("testecho")
        self.db.post_message(area["id"], self.alice, "From our user", "hello net")
        self.assertEqual(self.mgr.scan(), 1)
        for dest in (A, B, U):
            m = self.out(dest)[0]
            self.assertEqual(ftn.parse_nodes(m.seenby), {(240, 9999), (240, 10), (240, 11), (1, 1)})
            self.assertEqual(m.path, ["240/9999"])
        self.assertEqual(self.out(C), [])


class LeafModeTests(HubBase):
    hub = False

    async def test_leaf_does_not_forward_or_route(self):
        res = await self.deliver(A, [echo_msg(A)])
        self.assertEqual((res["echo"], res["forwarded"]), (1, 0))
        self.assertEqual((self.out(B), self.out(U)), ([], []))
        res = await self.deliver(A, [net_msg(A, B)])
        self.assertEqual((res["routed"], res["bad"]), (0, 1))
        res = await self.deliver(A, [net_msg(A, ME, to="AreaFix", subject="afA", text="+NEW_ECHO")])
        self.assertEqual(res["areafix"], 0)                                          # kein AreaFix ohne Hub-Betrieb


class HubNetmailTests(HubBase):
    async def test_routing_rules(self):
        # direkter Link
        res = await self.deliver(A, [net_msg(A, B, text="to bee", vias=["2:240/10 @20260101.000000 X"])])
        self.assertEqual(res["routed"], 1)
        m = self.out(B)[0]
        self.assertEqual((str(m.dest), str(m.orig), m.attr & 1, m.to, m.frm), (B, A, 1, "Someone", "Carol"))
        self.assertIn("to bee", m.body)
        self.assertEqual(len(m.vias), 2)                                              # alter Eintrag + unserer
        self.assertIn(ME, m.vias[1])
        self.clear_out()
        # Muster (A ist zuständig für Net 250), vom Uplink kommend
        await self.deliver(U, [net_msg(U, "2:250/7")])
        self.assertEqual(str(self.out(A)[0].dest), "2:250/7")
        self.clear_out()
        # Standardroute
        await self.deliver(A, [net_msg(A, "2:5/5")])
        self.assertEqual(str(self.out(U)[0].dest), "2:5/5")
        self.clear_out()
        # nie zurück an den Absender
        res = await self.deliver(A, [net_msg(A, "2:250/9")])
        self.assertEqual((res["routed"], res["bad"]), (0, 1))
        self.assertEqual([m.subject.split(":")[0] for m in self.out(A)], ["Undeliverable"])   # nicht weiter, aber Rückmeldung
        self.clear_out()
        # Link ohne netmail-Recht darf nicht routen
        res = await self.deliver(C, [net_msg(C, B)])
        self.assertEqual((res["routed"], res["bad"]), (0, 1))
        # Hop-Limit
        res = await self.deliver(B, [net_msg(B, "2:5/5", vias=["2:1/%d @x" % i for i in range(20)])])
        self.assertEqual((res["routed"], res["bad"]), (0, 1))
        # Dubletten werden nicht doppelt geroutet
        m = net_msg(A, "2:5/5")
        await self.deliver(A, [m])
        self.clear_out()
        res = await self.deliver(B, [(m[0], m[1], m[2], m[3], m[4], m[5], m[6])])
        self.assertEqual((res["routed"], res["dupes"]), (0, 1))

    async def test_local_netmail_still_delivered_and_user_netmail_routed(self):
        res = await self.deliver(A, [net_msg(A, ME, to="alice", text="for our user")])
        self.assertEqual((res["netmail"], res["routed"]), (1, 0))
        self.assertEqual(self.db.inbox(self.alice)[0]["subject"], "Private")
        # Benutzer-Netmail folgt den Routen
        self.db.add_netmail_out(self.alice, "Far Away", "2:250/33", "Hi", "text")
        self.db.add_netmail_out(self.alice, "Other", "2:7/7", "Hi2", "text")
        self.mgr.scan()
        self.assertEqual([str(m.dest) for m in self.out(A)], ["2:250/33"])
        self.assertEqual([str(m.dest) for m in self.out(U)], ["2:7/7"])

    async def test_route_link_unit(self):
        r = lambda d, ex=None: (lambda l: l and l.name)(self.mgr.route_link(ftn.Addr.parse(d), ex))
        self.assertEqual((r(B), r("2:250/1"), r("2:99/1"), r("2:250/1", self.mgr.link_for(ftn.Addr.parse(A)))),
                         ("B", "A", "U", None))


class AreaFixTests(HubBase):
    def reply_text(self, addr=A):
        msgs = [m for m in self.out(addr) if m.frm == "AreaFix"]
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].attr & 1, 1)
        return "\n".join(msgs[0].body)

    def request(self, subject="afA", text="+NEW_ECHO", orig=A, to="AreaFix"):
        return net_msg(orig, ME, to=to, subject=subject, text=text, frm="A Sysop")

    async def test_echo_groups(self):
        link = self.mgr.link_for(ftn.Addr.parse(A))
        self.mgr.cfg.areas["SECRET"]["group"] = "Intern"
        self.mgr.cfg.areas["TEST_ECHO"]["group"] = "Intern"
        link.areafix_allow = ["@INTERN"]
        await self.deliver(A, [self.request(text="+@intern\n%LIST")])
        text = self.reply_text()
        self.assertEqual(sorted(link.areas), ["SECRET", "TEST_ECHO"])
        self.assertIn("1 subscribed", text)
        self.assertIn("@INTERN", text)
        self.assertNotIn("NEW_ECHO", text)                    # ohne Gruppe nicht über "@…" freigegeben
        self.clear_out()
        await self.deliver(A, [self.request(text="-@INTERN\n+@\n+@GIBTSNICHT")])
        self.assertEqual(link.areas, [])
        self.assertIn("2 unsubscribed", self.reply_text())

    async def test_subscribe_unsubscribe_query_and_persistence(self):
        link = self.mgr.link_for(ftn.Addr.parse(A))
        res = await self.deliver(A, [self.request(text="+NEW_ECHO\nSECRET\n-TEST_ECHO\n-UNKNOWN\n%QUERY\n%FOO\n--- sig")])
        self.assertEqual((res["areafix"], res["netmail"], res["bad"]), (1, 0, 0))
        text = self.reply_text()
        for expect in ("NEW_ECHO", "subscribed", "SECRET", "not available", "TEST_ECHO", "unsubscribed",
                       "UNKNOWN", "was not subscribed", "unknown command"):
            self.assertIn(expect, text)
        self.assertEqual(link.areas, ["NEW_ECHO"])
        self.assertEqual(json.loads(self.mgr.subs_file.read_text())[link.key], {"add": ["NEW_ECHO"], "remove": ["TEST_ECHO"]})
        # Nachrichten in NEW_ECHO werden jetzt an A geliefert, TEST_ECHO nicht mehr
        self.clear_out()
        res = await self.deliver(B, [echo_msg(B, area="TEST_ECHO")])
        self.assertEqual(self.out(A), [])
        res = await self.deliver(A, [echo_msg(A, area="TEST_ECHO")])                 # nicht mehr abonniert: zurückgehalten
        self.assertEqual((res["held"], res["bad"]), (1, 0))
        # Neustart (neuer Manager) behält die Abos
        again = ftn.FtnManager(self.server)
        self.assertEqual(again.link_for(ftn.Addr.parse(A)).areas, ["NEW_ECHO"])
        # Wieder anmelden
        self.clear_out()
        await self.deliver(A, [self.request(text="%LIST\n+TEST_ECHO")])
        text = self.reply_text()
        self.assertIn("NEW_ECHO", text)
        self.assertNotIn("SECRET", text)                                             # nur erlaubte Echos in der Liste

    async def test_denied_requests(self):
        link = self.mgr.link_for(ftn.Addr.parse(A))
        res = await self.deliver(A, [self.request(subject="wrong")])
        self.assertEqual((res["areafix"], res["bad"]), (0, 1))
        self.assertIn("denied", self.reply_text())
        self.assertEqual(link.areas, ["TEST_ECHO"])
        self.clear_out()
        # B hat kein AreaFix-Passwort: stillschweigend abgelehnt, keine Antwort
        res = await self.deliver(B, [self.request(orig=B, subject="", text="+NEW_ECHO")])
        self.assertEqual((res["areafix"], res["bad"]), (0, 1))
        self.assertEqual(self.out(B), [])
        # A gibt sich als B aus: Absender passt nicht zum Link
        res = await self.deliver(A, [self.request(orig=B, subject="afA")])
        self.assertEqual((res["areafix"], res["bad"]), (0, 1))
        self.assertEqual(self.mgr.link_for(ftn.Addr.parse(B)).areas, ["TEST_ECHO"])
        # andere Namen für AreaFix gehen, normaler Empfänger "alice" bleibt normale Post
        res = await self.deliver(A, [self.request(to="AreaMgr", text="%HELP")])
        self.assertEqual(res["areafix"], 1)

    async def test_replayed_request_is_not_executed_twice(self):
        m = self.request(text="+NEW_ECHO")
        await self.deliver(A, [m])
        self.clear_out()
        res = await self.deliver(A, [m])
        self.assertEqual((res["areafix"], res["dupes"]), (0, 1))


# --- Drei BBS über echtes BinkP: Leaf1 -> Hub -> Leaf2 -----------------------------------------
class HubBinkpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        h = auth.hash_password("password1")
        L1, L2, HUB = "2:240/21", "2:240/22", "2:240/1"
        areas = {"TEST_ECHO": {"area": "testecho", "name": "Test Echo"}}

        def write(name, cfg):
            (root / name / "config").mkdir(parents=True)
            (root / name / "config" / "ftn.json").write_text(json.dumps(cfg))

        write("hub", {"enabled": True, "address": HUB, "hub": True, "binkp_port": free_port(), "binkp_host": "127.0.0.1",
                      "areas": areas, "links": [
                          {"name": "L1", "address": L1, "password": "pw1", "packet_password": "k1", "areas": ["TEST_ECHO"]},
                          {"name": "L2", "address": L2, "password": "pw2", "packet_password": "k2", "areas": ["TEST_ECHO"]}]})
        hub_port = json.loads((root / "hub" / "config" / "ftn.json").read_text())["binkp_port"]
        for name, addr, pw, pk in (("leaf1", L1, "pw1", "k1"), ("leaf2", L2, "pw2", "k2")):
            write(name, {"enabled": True, "address": addr, "origin": name, "areas": areas, "links": [
                {"name": "Hub", "address": HUB, "host": "127.0.0.1", "port": hub_port, "password": pw,
                 "packet_password": pk, "areas": ["TEST_ECHO"]}]})
        self.servers = {}
        for name in ("hub", "leaf1", "leaf2"):
            s = BBSServer(root / name, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
            await s.start()
            s.db.create_user("sysop", h, level=255)
            self.servers[name] = s
        self.user1 = self.servers["leaf1"].db.create_user("leafone", h, level=10)

    async def asyncTearDown(self):
        for s in self.servers.values():
            await s.stop()
        for s in self.servers.values():
            s.db.close()
        self.tmp.cleanup()

    async def test_message_travels_through_the_hub(self):
        hub, l1, l2 = (self.servers[n] for n in ("hub", "leaf1", "leaf2"))
        area = l1.db.area_by_tag("testecho")
        l1.db.post_message(area["id"], self.user1, "Across the hub", "from leaf one to leaf two")
        self.assertEqual(await l1.ftn.poll(l1.ftn.cfg.links[0]), "ok: sent 1, received 0")
        await asyncio.sleep(0.5)                                                      # Hub tosst und leitet weiter
        harea = hub.db.area_by_tag("testecho")
        self.assertEqual([hub.db.get_message(i)["subject"] for i in hub.db.message_ids(harea["id"])], ["Across the hub"])
        self.assertEqual(await l2.ftn.poll(l2.ftn.cfg.links[0]), "ok: sent 0, received 1")
        a2 = l2.db.area_by_tag("testecho")
        got = [l2.db.get_message(i) for i in l2.db.message_ids(a2["id"])]
        self.assertEqual([(m["subject"], m["from_handle"], m["net_status"]) for m in got],
                         [("Across the hub", "leafone", "in")])
        self.assertIn("from leaf one to leaf two", got[0]["body"])
        # Nichts läuft im Kreis: weder zurück an Leaf1 noch erneut an Leaf2
        self.assertEqual(await l1.ftn.poll(l1.ftn.cfg.links[0]), "ok: sent 0, received 0")
        self.assertEqual(await l2.ftn.poll(l2.ftn.cfg.links[0]), "ok: sent 0, received 0")
        self.assertEqual(l2.ftn.scan(), 0)


if __name__ == "__main__":
    unittest.main()
