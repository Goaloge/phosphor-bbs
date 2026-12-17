"""Phase 7: NNTP- und E-Mail-Gateway."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import shutil
import ssl
import subprocess
import time
import unittest
from email import message_from_bytes

from phosphor import mailgw, nntpd
from test_phase5a import Base, ENTER


class NntpClient:
    def __init__(self, r, w):
        self.r, self.w = r, w

    @classmethod
    async def open(cls, port, ssl_ctx=None):
        r, w = await asyncio.open_connection("127.0.0.1", port, ssl=ssl_ctx)
        c = cls(r, w)
        c.greeting = await c.line()
        return c

    async def line(self):
        return (await asyncio.wait_for(self.r.readline(), 5)).decode("utf-8").rstrip("\r\n")

    async def cmd(self, text):
        self.w.write(text.encode() + b"\r\n")
        return await self.line()

    async def multi(self, text):
        first = await self.cmd(text)
        lines = []
        while True:
            l = await self.line()
            if l == ".":
                return first, lines
            lines.append(l[1:] if l.startswith("..") else l)

    async def post(self, text, ok=True):
        first = await self.cmd("POST")
        assert first.startswith("340"), first
        for l in text.split("\n"):
            self.w.write((("." + l) if l.startswith(".") else l).encode() + b"\r\n")
        return await self.cmd(".")

    async def login(self, user="alice", pw="password1"):
        assert (await self.cmd("AUTHINFO USER " + user)).startswith("381")
        return await self.cmd("AUTHINFO PASS " + pw)


class NntpBase(Base):
    config_kw = {"nntp_port": "auto", "nntp_anonymous": True, "gateway_domain": "bbs.test"}

    async def open(self):
        return await NntpClient.open(self.server.nntp.port)

    def seed(self):
        a = self.db.area_by_tag("general")
        self.m1 = self.db.post_message(a["id"], self.sysop, "First post", "hello\n.starts with dot\nlast line")
        self.m2 = self.db.post_message(a["id"], self.alice, "Re: First post", "a reply", reply_to=self.m1)
        self.m3 = self.db.post_message(a["id"], self.sysop, "Third\x07 \x1b[31mred", "x")
        return a


class NntpReadTests(NntpBase):
    async def test_capabilities_list_group_and_articles(self):
        a = self.seed()
        c = await self.open()
        self.assertTrue(c.greeting.startswith("200"))
        first, caps = await c.multi("CAPABILITIES")
        self.assertTrue(first.startswith("101"))
        self.assertIn("READER", caps)
        self.assertIn("AUTHINFO USER", caps)                         # lokal = sicher
        first, lines = await c.multi("LIST")
        self.assertIn("bbs.general %d %d n" % (self.m3, self.m1), lines)
        first, lines = await c.multi("LIST NEWSGROUPS")
        self.assertTrue(any(l.startswith("bbs.general\t") for l in lines))
        self.assertEqual((await c.multi("LIST OVERVIEW.FMT"))[1][0], "Subject:")
        self.assertEqual(await c.cmd("GROUP bbs.general"), "211 3 %d %d bbs.general" % (self.m1, self.m3))
        self.assertTrue((await c.cmd("GROUP bbs.nothing")).startswith("411"))
        # Artikel
        first, lines = await c.multi("ARTICLE %d" % self.m1)
        self.assertEqual(first, "220 %d <m%d@bbs.test>" % (self.m1, self.m1))
        head, body = lines[:lines.index("")], lines[lines.index("") + 1:]
        self.assertIn("Subject: First post", head)
        self.assertIn("Newsgroups: bbs.general", head)
        self.assertIn('From: "sysop" <sysop@bbs.test>', head)
        self.assertEqual(body, ["hello", ".starts with dot", "last line"])         # Dot-Stuffing sauber
        self.assertTrue(any(l.startswith("Date: ") for l in head))
        first, lines = await c.multi("HEAD <m%d@bbs.test>" % self.m2)
        self.assertIn("References: <m%d@bbs.test>" % self.m1, lines)
        self.assertEqual((await c.multi("BODY %d" % self.m2))[1], ["a reply"])
        self.assertEqual(await c.cmd("STAT %d" % self.m1), "223 %d <m%d@bbs.test>" % (self.m1, self.m1))
        self.assertTrue((await c.cmd("STAT 99999")).startswith("430"))
        self.assertTrue((await c.cmd("ARTICLE <m999999@bbs.test>")).startswith("430"))
        self.assertTrue((await c.cmd("ARTICLE <nonsense>")).startswith("430"))
        # Steuerzeichen im Betreff werden entfernt
        _, lines = await c.multi("HEAD %d" % self.m3)
        subj = [l for l in lines if l.startswith("Subject:")][0]
        self.assertNotIn("\x07", subj)
        self.assertNotIn("\x1b", subj)
        # NEXT/LAST
        await c.cmd("GROUP bbs.general")
        self.assertTrue((await c.cmd("LAST")).startswith("422"))
        self.assertEqual((await c.cmd("NEXT")).split()[1], str(self.m2))
        self.assertEqual((await c.cmd("NEXT")).split()[1], str(self.m3))
        self.assertTrue((await c.cmd("NEXT")).startswith("421"))
        self.assertEqual((await c.cmd("LAST")).split()[1], str(self.m2))
        self.assertTrue((await c.multi("ARTICLE"))[0].startswith("220 %d" % self.m2))
        # OVER
        first, lines = await c.multi("OVER %d-" % self.m2)
        self.assertEqual(len(lines), 2)
        f = lines[0].split("\t")
        self.assertEqual((f[0], f[1], f[4], f[5]), (str(self.m2), "Re: First post", "<m%d@bbs.test>" % self.m2,
                                                  "<m%d@bbs.test>" % self.m1))
        self.assertEqual(len((await c.multi("XOVER %d" % self.m1))[1]), 1)
        self.assertTrue((await c.cmd("OVER 9999-10000")).startswith("423"))
        self.assertTrue((await c.cmd("OVER x-y")).startswith("501"))
        first, ids = await c.multi("LISTGROUP bbs.general")
        self.assertEqual(ids, [str(self.m1), str(self.m2), str(self.m3)])
        self.assertTrue((await c.cmd("DATE")).startswith("111 "))
        self.assertTrue((await c.cmd("BOGUS")).startswith("500"))
        self.assertTrue((await c.cmd("QUIT")).startswith("205"))

    async def test_no_group_selected_and_deleted_messages(self):
        self.seed()
        c = await self.open()
        self.assertTrue((await c.cmd("NEXT")).startswith("412"))
        self.assertTrue((await c.cmd("ARTICLE")).startswith("412"))
        self.assertTrue((await c.cmd("OVER")).startswith("412"))
        await c.cmd("GROUP bbs.general")
        self.db.delete_message(self.m2)
        await c.cmd("GROUP bbs.general")
        self.assertEqual((await c.multi("LISTGROUP"))[1], [str(self.m1), str(self.m3)])
        self.assertTrue((await c.cmd("ARTICLE %d" % self.m2)).startswith("430"))

    async def test_read_levels_hide_areas(self):
        secret = self.db.create_area("staff", "Staff", read_level=100)
        self.db.post_message(secret, self.sysop, "Staff only", "secret body")
        mid = self.db.message_ids(secret)[0]
        anon = await self.open()
        self.assertNotIn("bbs.staff", (await anon.multi("LIST"))[1][0])
        self.assertTrue((await anon.cmd("GROUP bbs.staff")).startswith("411"))
        self.assertTrue((await anon.cmd("ARTICLE <m%d@bbs.test>" % mid)).startswith("430"))
        alice = await self.open()
        await alice.login("alice")
        self.assertTrue((await alice.cmd("GROUP bbs.staff")).startswith("411"))
        self.assertTrue((await alice.cmd("ARTICLE <m%d@bbs.test>" % mid)).startswith("430"))
        boss = await self.open()
        await boss.login("sysop")
        self.assertTrue((await boss.cmd("GROUP bbs.staff")).startswith("211"))
        self.assertIn("secret body", (await boss.multi("BODY %d" % mid))[1])


class NntpPrivateTests(NntpBase):
    config_kw = {"nntp_port": "auto", "nntp_anonymous": False, "gateway_domain": "bbs.test"}

    async def test_anonymous_access_is_off_by_default(self):
        self.seed()
        c = await self.open()
        self.assertEqual((await c.multi("LIST"))[1], [])
        self.assertTrue((await c.cmd("GROUP bbs.general")).startswith("411"))
        self.assertTrue((await c.cmd("POST")).startswith("480"))
        self.assertTrue((await c.login()).startswith("281"))
        self.assertTrue((await c.cmd("GROUP bbs.general")).startswith("211"))


class NntpAuthTests(NntpBase):
    async def test_login_failures_ban_and_locked(self):
        c = await self.open()
        self.assertTrue((await c.cmd("AUTHINFO PASS x")).startswith("482"))
        self.assertTrue((await c.cmd("AUTHINFO USER")).startswith("501"))
        for _ in range(self.server.config.ban_after_fails):
            r = await c.login("alice", "wrong")
        self.assertTrue(self.server.guard.banned_now("127.0.0.1"))
        d = await self.open()
        self.assertTrue(d.greeting.startswith("400"))                   # gesperrte IP
        self.server.guard.banned.clear()
        self.db.update_user(self.alice, locked=1)
        e = await self.open()
        self.assertTrue((await e.login("alice")).startswith("481"))
        self.assertTrue((await e.login("Network", "!")).startswith("481"))
        self.assertTrue((await e.login("nobody", "x")).startswith("481"))
        f = await self.open()
        self.assertTrue((await f.login("sysop")).startswith("281"))
        self.assertTrue((await f.cmd("AUTHINFO USER sysop")).startswith("502"))

    async def test_plain_auth_refused_from_remote_hosts(self):
        orig = nntpd.is_local
        nntpd.is_local = lambda ip: False
        try:
            c = await self.open()
            first, caps = await c.multi("CAPABILITIES")
            self.assertNotIn("AUTHINFO USER", caps)
            self.assertTrue((await c.cmd("AUTHINFO USER alice")).startswith("483"))
        finally:
            nntpd.is_local = orig

    async def test_connection_limit_per_ip(self):
        clients = [await self.open() for _ in range(nntpd.MAX_PER_IP)]
        extra = await self.open()
        self.assertTrue(extra.greeting.startswith("400"))
        self.assertTrue(clients[0].greeting.startswith("200"))

    async def test_oversized_line_closes_connection(self):
        c = await self.open()
        c.w.write(b"X" * 200000 + b"\r\n")
        self.assertEqual(await asyncio.wait_for(c.r.read(100), 5), b"")


class NntpPostTests(NntpBase):
    async def test_post_reply_and_spoofing(self):
        a = self.seed()
        c = await self.open()
        self.assertTrue((await c.cmd("POST")).startswith("480"))
        self.assertTrue((await c.login()).startswith("281"))
        article = ("From: Boss <sysop@evil.example>\nNewsgroups: bbs.general\nSubject: Posted by reader\n"
                   "References: <m%d@bbs.test>\nContent-Type: text/plain; charset=utf-8\n\n"
                   "Hello from a newsreader äöü\n.dotted line\n|15 stays text" % self.m1)
        self.assertTrue((await c.post(article)).startswith("240"))
        m = self.db.get_message(self.db.message_ids(a["id"])[-1])
        self.assertEqual((m["from_id"], m["from_handle"], m["subject"], m["reply_to"]), (self.alice, "alice", "Posted by reader", self.m1))
        self.assertEqual(m["body"], "Hello from a newsreader äöü\n.dotted line\n|15 stays text")
        self.assertEqual(self.db.usage(self.alice, time.strftime("%Y-%m-%d"))["msgs"], 1)
        # zu sehen im Newsreader
        await c.cmd("GROUP bbs.general")
        self.assertIn("Hello from a newsreader äöü", (await c.multi("BODY %d" % m["id"]))[1])

    async def test_post_rejections(self):
        self.seed()
        staff = self.db.create_area("staffonly", "Staff only", write_level=100)
        c = await self.open()
        await c.login()
        self.assertTrue((await c.post("Subject: x\n\nbody")).startswith("441"))                      # keine Gruppe
        self.assertTrue((await c.post("Newsgroups: bbs.unknown\nSubject: x\n\nbody")).startswith("441"))
        self.assertTrue((await c.post("Newsgroups: bbs.staffonly\nSubject: x\n\nbody")).startswith("440"))
        self.assertTrue((await c.post("Newsgroups: bbs.general\nSubject: x\n\n")).startswith("441"))  # leer
        big = "Newsgroups: bbs.general\nSubject: big\n\n" + "\n".join("x" * 70 for _ in range(1500))
        self.assertTrue((await c.post(big)).startswith("441"))
        # Verbindung bleibt benutzbar
        self.assertTrue((await c.post("Newsgroups: bbs.general\nSubject: ok\n\nfine")).startswith("240"))

    async def test_daily_limit_and_echo_export(self):
        self.server.config.daily_messages = 1
        c = await self.open()
        await c.login()
        self.assertTrue((await c.post("Newsgroups: bbs.general\nSubject: one\n\na")).startswith("240"))
        self.assertTrue((await c.post("Newsgroups: bbs.general\nSubject: two\n\nb")).startswith("441"))
        s = await self.open()
        await s.login("sysop")                                           # Sysop ist ausgenommen
        for i in range(3):
            self.assertTrue((await s.post("Newsgroups: bbs.general\nSubject: s%d\n\nx" % i)).startswith("240"))
        area = self.db.create_area("echoarea", "Echo")
        self.db.set_echotag(area, "SOME_ECHO")
        self.server.config.daily_messages = 0
        self.assertTrue((await c.post("Newsgroups: bbs.echoarea\nSubject: net\n\nz")).startswith("240"))
        self.assertEqual(self.db.get_message(self.db.message_ids(area)[0])["net_status"], "pending")

    async def test_plugin_hook_gets_none_session(self):
        seen = []
        self.server.plugins.hooks.setdefault("message_posted", []).append(
            ("t", lambda session, area, message_id, subject: seen.append((session, area["tag"], subject))))
        c = await self.open()
        await c.login()
        await c.post("Newsgroups: bbs.general\nSubject: hooked\n\nx")
        self.assertEqual(seen, [(None, "general", "hooked")])


@unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
class NntpTlsTests(NntpBase):
    config_kw = {"nntp_port": "auto", "nntp_tls": True, "nntp_anonymous": True, "gateway_domain": "bbs.test"}

    def prepare(self):
        d = self.base / "config" / "tls"
        d.mkdir(parents=True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(d / "key.pem"),
                        "-out", str(d / "cert.pem"), "-days", "2", "-subj", "/CN=localhost"], check=True, capture_output=True)

    async def test_nntps(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        c = await NntpClient.open(self.server.nntp.port, ctx)
        self.assertTrue(c.greeting.startswith("200"))
        self.assertTrue((await c.login()).startswith("281"))


# --- SMTP -------------------------------------------------------------------
class SmtpClient(NntpClient):
    @classmethod
    async def open(cls, port):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        c = cls(r, w)
        c.greeting = await c.line()
        return c

    async def mail(self, sender, rcpts, data, helo="EHLO test"):
        out = [await self.cmd(helo)]
        while out[-1].startswith("250-"):
            out.append(await self.line())
        out.append(await self.cmd("MAIL FROM:<%s>" % sender))
        for r in rcpts:
            out.append(await self.cmd("RCPT TO:<%s>" % r))
        out.append(await self.cmd("DATA"))
        if not out[-1].startswith("354"):
            return out
        for l in data.split("\n"):
            self.w.write((("." + l) if l.startswith(".") else l).encode("utf-8") + b"\r\n")
        out.append(await self.cmd("."))
        return out


class SmtpInboundTests(Base):
    config_kw = {"smtp_port": "auto", "gateway_domain": "bbs.test", "smtp_max_kb": 4}

    async def open(self):
        return await SmtpClient.open(self.server.smtp.port)

    async def test_delivery_to_private_mail(self):
        self.db.create_user("Some User", "x", level=10)
        c = await self.open()
        self.assertTrue(c.greeting.startswith("220 bbs.test"))
        out = await c.mail("jane@example.org", ["alice@bbs.test", "some.user@bbs.test"],
                           "From: Jane Doe <jane@example.org>\nTo: alice@bbs.test\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\n"
                           "Content-Type: text/plain; charset=utf-8\n\nHi there\n.dot line\n|15 plain")
        self.assertTrue(out[-1].startswith("250 OK queued"), out)
        box = self.db.inbox(self.alice)
        self.assertEqual((box[0]["subject"], box[0]["from_handle"]), ("Grüße", "Jane Doe <jane@example.org>"))
        mail = self.db.get_mail(box[0]["id"], self.alice)
        self.assertEqual(mail["body"], "Hi there\n.dot line\n|15 plain")
        self.assertEqual(self.db.unread_mail(self.db.get_user_by_handle("Some User")["id"]), 1)
        self.assertTrue((await c.cmd("QUIT")).startswith("221"))

    async def test_html_only_mail_and_sanitizing(self):
        c = await self.open()
        out = await c.mail("x@example.org", ["ALICE@BBS.TEST"],
                           "Subject: Newsletter\nContent-Type: text/html\n\n<html><style>p{}</style><body><p>Hello <b>bold</b></p>"
                           "<script>alert(1)</script><br>line\x07two</body></html>")
        self.assertTrue(out[-1].startswith("250"))
        m = self.db.get_mail(self.db.inbox(self.alice)[0]["id"], self.alice)
        self.assertIn("Hello bold", m["body"])
        self.assertNotIn("alert", m["body"])
        self.assertNotIn("<", m["body"])
        self.assertNotIn("\x07", m["body"])

    async def test_no_open_relay_and_recipient_checks(self):
        self.db.update_user(self.db.create_user("banned", "x"), locked=1)
        c = await self.open()
        await c.cmd("HELO x")
        self.assertTrue((await c.cmd("RCPT TO:<alice@bbs.test>")).startswith("503"))
        await c.cmd("MAIL FROM:<a@b.example>")
        self.assertTrue((await c.cmd("RCPT TO:<victim@gmail.com>")).startswith("550"))              # kein offenes Relay
        self.assertTrue((await c.cmd("RCPT TO:<nobody@bbs.test>")).startswith("550"))
        self.assertTrue((await c.cmd("RCPT TO:<banned@bbs.test>")).startswith("550"))
        self.assertTrue((await c.cmd("RCPT TO:<network@bbs.test>")).startswith("550"))              # Systemkonto
        self.assertTrue((await c.cmd("RCPT TO:<alice@bbs.test>")).startswith("250"))
        self.assertTrue((await c.cmd("RCPT")).startswith("501"))
        self.assertTrue((await c.cmd("MAIL nonsense")).startswith("501"))
        self.assertTrue((await c.cmd("VRFY alice")).startswith("252"))
        self.assertTrue((await c.cmd("FOO")).startswith("500"))
        self.assertTrue((await c.cmd("RSET")).startswith("250"))
        self.assertTrue((await c.cmd("DATA")).startswith("503"))
        # zu viele falsche Empfänger -> Verbindung wird beendet
        await c.cmd("MAIL FROM:<a@b.example>")
        self.assertTrue((await c.cmd("RCPT TO:<x@gmail.com>")).startswith("550"))      # 5. falscher Empfänger
        self.assertTrue((await c.line()).startswith("421"))
        self.assertEqual(await asyncio.wait_for(c.r.read(100), 5), b"")
        self.assertEqual(self.db.inbox(self.alice), [])

    async def test_size_recipient_and_rate_limits(self):
        c = await self.open()
        await c.cmd("HELO x")
        self.assertTrue((await c.cmd("MAIL FROM:<a@b.example> SIZE=999999")).startswith("552"))
        out = await c.mail("a@b.example", ["alice@bbs.test"], "Subject: big\n\n" + "\n".join("y" * 70 for _ in range(100)))
        self.assertTrue(out[-1].startswith("552"), out[-1])
        self.assertEqual(self.db.inbox(self.alice), [])
        for _ in range(mailgw.MAX_RCPT):
            self.db.create_user("u%d" % _, "x")
        c2 = await self.open()
        await c2.cmd("HELO x")
        await c2.cmd("MAIL FROM:<a@b.example>")
        res = [await c2.cmd("RCPT TO:<%s@bbs.test>" % n) for n in ["alice", "u0", "u1", "u2", "u3", "u4"]]
        self.assertTrue(res[-1].startswith("452"), res)
        # Rate pro IP
        old = mailgw.MAX_PER_IP_HOUR
        mailgw.MAX_PER_IP_HOUR = 2
        try:
            for i in range(3):
                c3 = await self.open()
                out = await c3.mail("a@b.example", ["alice@bbs.test"], "Subject: n%d\n\nx" % i)
                self.assertTrue(out[-1].startswith("250" if i < 2 else "451"), (i, out[-1]))
        finally:
            mailgw.MAX_PER_IP_HOUR = old

    async def test_full_mailbox(self):
        for i in range(mailgw.MAX_INBOX):
            self.db.send_mail(self.sysop, self.alice, "s%d" % i, "x")
        c = await self.open()
        await c.cmd("HELO x")
        await c.cmd("MAIL FROM:<a@b.example>")
        self.assertTrue((await c.cmd("RCPT TO:<alice@bbs.test>")).startswith("452"))


# --- Versand über Relay ------------------------------------------------------
class FakeRelay:
    def __init__(self):
        self.mails, self.server = [], None

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def handle(self, r, w):
        send = lambda t: w.write(t.encode() + b"\r\n")
        send("220 fake")
        data = None
        while True:
            raw = await r.readline()
            if not raw:
                return
            line = raw.decode().rstrip("\r\n")
            if data is not None:
                if line == ".":
                    self.mails.append("\n".join(data))
                    data = None
                    send("250 queued")
                else:
                    data.append(line)
                continue
            verb = line.split(" ")[0].upper()
            if verb == "EHLO":
                send("250 fake")
            elif verb == "DATA":
                data = []
                send("354 go")
            elif verb == "QUIT":
                send("221 bye")
                await w.drain()
                return
            else:
                send("250 ok")


class EmailSendTests(Base):
    config_kw = {"gateway_domain": "bbs.test", "relay_host": "127.0.0.1", "relay_from": "bbs@example.org",
                 "relay_starttls": False, "email_level": 10, "email_daily": 2}

    async def asyncSetUp(self):
        self.relay = FakeRelay()
        self.relay_port = await self.relay.start()
        await super().asyncSetUp()
        self.server.config.relay_port = self.relay_port

    async def asyncTearDown(self):
        self.relay.server.close()
        await super().asyncTearDown()

    async def compose(self, c, to, subject="Hello", body="Mail body"):
        c.send("I")
        await c.expect("To (e-mail address)")
        c.send(to + ENTER)

    async def test_send_limit_and_validation(self):
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        await self.compose(c, "bad address")
        await c.expect("not a valid e-mail address")
        for evil in ("friend@example.com\nBcc: spy@example.com", "a@b.com\n", "a b@c.com", "a@b"):
            self.assertIsNone(mailgw.ADDR_RE.fullmatch(evil), evil)
        for n in (1, 2):
            c.send("I")
            await c.expect("To (e-mail address)")
            c.send("friend@example.com" + ENTER)
            await c.expect("Subject")
            c.send("Hello %d" % n + ENTER)
            await c.expect("01> ")
            c.send("Mail body %d" % n + ENTER)
            await c.expect("02> ")
            c.send("/S" + ENTER)
            await c.expect("E-mail sent")
            await c.expect("press any key")
            c.send(" ")
            await c.expect("Messages")
        self.assertEqual(len(self.relay.mails), 2)
        m = message_from_bytes(self.relay.mails[0].encode())
        self.assertEqual(m["To"], "friend@example.com")
        self.assertEqual(m["Reply-To"], "alice@bbs.test")
        self.assertIn("bbs@example.org", m["From"])
        self.assertEqual(m["Subject"], "Hello 1")
        self.assertIn("Mail body 1", m.get_payload())
        c.send("I")
        await c.expect("can send 2 e-mail(s) per day")                              # Tageslimit

    async def test_off_without_relay_and_level_check(self):
        self.server.config.relay_host = ""
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("I")
        await c.expect("not set up")
        self.server.config.relay_host = "127.0.0.1"
        self.server.config.email_level = 50
        c.send("I")
        await c.expect("Messages")

    async def test_relay_failure_is_reported(self):
        self.server.config.relay_port = 1
        c = await self.telnet_login("alice")
        c.send("M")
        await c.expect("Messages")
        c.send("I")
        await c.expect("To (e-mail address)")
        c.send("friend@example.com" + ENTER)
        await c.expect("Subject")
        c.send("x" + ENTER)
        await c.expect("01> ")
        c.send("y" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("could not be delivered")
        self.assertEqual(int(self.db.kv_get("email", "u%d:%s" % (self.alice, time.strftime("%Y-%m-%d"))) or 0), 0)


class GatewaysOffByDefault(Base):
    async def test_nothing_listens(self):
        self.assertIsNone(self.server.nntp)
        self.assertIsNone(self.server.smtp)


if __name__ == "__main__":
    unittest.main()
