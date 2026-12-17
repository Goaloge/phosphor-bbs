"""POP3, FTP, FileFix und das QWK-Netz zwischen BBSen."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import ftplib
import io
import json
import poplib
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import auth, qwk, qwknet
from phosphor.config import Config
from phosphor.ftpd import FtpServer
from phosphor.pop3d import Pop3Server
from phosphor.server import BBSServer
from test_phase5a import Base
from test_phase8 import A, HubBase, hub_config, net_msg, ME


def run(fn, *args):
    return asyncio.get_running_loop().run_in_executor(None, fn, *args)


class Pop3Tests(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.db.send_mail(self.sysop, self.alice, "Grüße", "Zeile eins\n.punkt\nZeile drei")
        self.db.send_mail(self.sysop, self.alice, "zwei", "zweite")
        self.pop = Pop3Server(self.server, "127.0.0.1", 0, False)
        await self.pop.start()

    async def asyncTearDown(self):
        await self.pop.stop()
        await super().asyncTearDown()

    def client(self, password="password1"):
        p = poplib.POP3("127.0.0.1", self.pop.port, timeout=10)
        p.user("alice")
        p.pass_(password)
        return p

    async def test_fetch_and_delete_only_on_quit(self):
        def work():
            p = self.client()
            count = p.stat()[0]
            text = b"\n".join(p.retr(1)[1]).decode("utf-8")
            top = p.top(1, 1)[1]
            p.dele(2)
            left = p.stat()[0]
            p.rset()
            p.dele(2)
            p.quit()
            return count, text, top, left
        count, text, top, left = await run(work)
        self.assertEqual((count, left), (2, 1))
        self.assertIn("\n.punkt\n", text)
        self.assertIn("Subject: =?utf-8?", text)
        self.assertEqual(top[-1], b"Zeile eins")
        box = self.db.inbox(self.alice)
        self.assertEqual([(m["subject"], m["is_read"]) for m in box], [("Grüße", 1)])

    async def test_no_quit_no_change_and_wrong_password(self):
        def work():
            p = self.client()
            p.dele(1)
            p.close()
            with self.assertRaises(poplib.error_proto):
                self.client("falsch")
        await run(work)
        self.assertEqual(len(self.db.inbox(self.alice)), 2)


class FtpTests(Base):
    config_kw = {"upload_approval": False}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.area = self.db.create_file_area("tools", "Tools", download_level=10, upload_level=10)
        self.secret = self.db.create_file_area("chef", "Chef", read_level=100)
        self.ftpd = FtpServer(self.server, "127.0.0.1", 0, False)
        await self.ftpd.start()

    async def asyncTearDown(self):
        await self.ftpd.stop()
        await super().asyncTearDown()

    def client(self):
        f = ftplib.FTP()
        f.connect("127.0.0.1", self.ftpd.port, timeout=10)
        f.login("alice", "password1")
        return f

    async def test_upload_list_download_and_rules(self):
        def work():
            f = self.client()
            listed = f.nlst()
            self.assertIn("tools", listed)
            self.assertNotIn("chef", listed)
            f.cwd("tools")
            f.storbinary("STOR hallo.txt", io.BytesIO(b"inhalt"))
            with self.assertRaises(ftplib.error_perm):                    # Dublette
                f.storbinary("STOR kopie.txt", io.BytesIO(b"inhalt"))
            got = io.BytesIO()
            f.retrbinary("RETR hallo.txt", got.write)
            names, size = f.nlst(), f.size("hallo.txt")
            for bad in ("RETR ../chef/x", "RETR /chef/x", "RETR ../../config/bbs.json", "RETR /etc/passwd"):
                with self.assertRaises(ftplib.error_perm, msg=bad):
                    f.retrbinary(bad, lambda b: None)
            with self.assertRaises(ftplib.error_perm):
                f.cwd("/chef")
            with self.assertRaises(ftplib.error_perm):
                f.delete("hallo.txt")
            f.quit()
            return got.getvalue(), names, size
        data, names, size = await run(work)
        self.assertEqual((data, names, size), (b"inhalt", ["hallo.txt"], 6))
        row = self.db.list_files(self.area)[0]
        self.assertEqual((row["downloads"], row["uploader_id"]), (1, self.alice))

    async def test_download_level_and_lock(self):
        self.db.conn.execute("UPDATE file_areas SET download_level=50 WHERE id=?", (self.area,))

        def work():
            f = self.client()
            f.storbinary("STOR /tools/a.txt", io.BytesIO(b"x"))
            with self.assertRaises(ftplib.error_perm):
                f.retrbinary("RETR /tools/a.txt", lambda b: None)
            return f
        f = await run(work)
        self.db.update_user(self.alice, locked=1)
        with self.assertRaises(ftplib.error_perm):
            await run(f.nlst)


class FtpApprovalTests(Base):
    async def test_uploads_wait_for_approval(self):
        area = self.db.create_file_area("tools", "Tools")
        ftpd = FtpServer(self.server, "127.0.0.1", 0, False)
        await ftpd.start()

        def work():
            f = ftplib.FTP()
            f.connect("127.0.0.1", ftpd.port, timeout=10)
            f.login("alice", "password1")
            f.storbinary("STOR /tools/neu.txt", io.BytesIO(b"abc"))
            names = f.nlst("/tools")
            f.quit()
            return names
        self.assertEqual(await run(work), [])
        self.assertEqual([x["name"] for x in self.db.pending_files()], ["neu.txt"])
        await ftpd.stop()


class QwkNetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hub = BBSServer(Path(self.tmp.name) / "hub", Config(host="127.0.0.1", port=0, qwk_id="HUB", qwk_net_accounts=["node1"]))
        self.node = BBSServer(Path(self.tmp.name) / "node", Config(host="127.0.0.1", port=0, qwk_id="NODE"))
        await self.hub.start()
        await self.node.start()
        h = auth.hash_password("password1")
        self.account = self.hub.db.create_user("node1", h, level=20)
        self.anna = self.hub.db.create_user("anna", h, level=10)
        self.ben = self.node.db.create_user("ben", h, level=10)
        self.hub_area = self.hub.db.create_area("netz", "Netz")
        self.node_area = self.node.db.create_area("netz", "Netz")
        self.ftpd = FtpServer(self.hub, "127.0.0.1", 0, False)
        await self.ftpd.start()
        self.cfg = {"name": "Hub", "id": "HUB", "host": "127.0.0.1", "port": self.ftpd.port, "tls": False, "verify": True,
                    "user": "node1", "password": "password1", "poll_minutes": 0, "areas": {self.hub_area: "netz"}}

    async def asyncTearDown(self):
        await self.ftpd.stop()
        for s in (self.hub, self.node):
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    def texts(self, server, area):
        return [(m["from_handle"], m["subject"]) for m in map(server.db.get_message, server.db.message_ids(area))]

    async def test_messages_travel_both_ways_once(self):
        self.hub.db.post_message(self.hub_area, self.anna, "vom hub", "hallo knoten")
        self.assertIn("1 received", await qwknet.poll(self.node, self.cfg))
        self.assertEqual(self.texts(self.node, self.node_area), [("anna@HUB", "vom hub")])
        self.node.db.post_message(self.node_area, self.ben, "vom knoten", "hallo hub")
        self.assertIn("0 received, 0 skipped, 1 sent", await qwknet.poll(self.node, self.cfg))
        self.assertEqual(self.texts(self.hub, self.hub_area), [("anna", "vom hub"), ("ben@node1", "vom knoten")])
        self.assertIn("0 received, 0 skipped, 0 sent", await qwknet.poll(self.node, self.cfg))
        self.assertEqual(len(self.texts(self.node, self.node_area)), 2)

    async def test_bad_password_and_plain_text_to_strangers(self):
        self.assertIn("failed", await qwknet.poll(self.node, dict(self.cfg, password="nein")))
        self.assertIn("failed", await qwknet.poll(self.node, dict(self.cfg, host="example.org")))

    async def test_normal_user_cannot_choose_a_sender(self):
        msg = {"conf": self.hub_area, "to": "ALL", "from": "Chef", "subject": "s", "ref": 0, "body": "b"}
        blocks = io.BytesIO()
        blocks.write(b"HUB".ljust(128))
        body = qwk._body_bytes("b")
        blocks.write(qwk._header(1, " ", 0, "ALL", "Chef", "s", 0, 2, self.hub_area) + body)
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("HUB.MSG", blocks.getvalue())
        anna = self.hub.db.get_user(self.anna)
        self.assertEqual(qwknet.hub_import(self.hub.db, self.hub.config, anna, z.getvalue())[0], 1)
        self.assertEqual(self.texts(self.hub, self.hub_area), [("anna", "s")])


def filefix_config():
    cfg = hub_config()
    cfg["links"][0].update(filefix_password="ffA", filefix_allow=["UTIL*"], tic_areas=["BASE"], tic_password="t")
    cfg["tic"] = {"enabled": True, "areas": {"BASE": {"area": "base"}, "UTIL1": {"area": "util"}, "GEHEIM": {"area": "geheim"}}}
    return cfg


class FileFixTests(HubBase):
    def prepare(self):
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "ftn.json").write_text(json.dumps(filefix_config()))

    async def ask(self, text, subject="ffA"):
        self.clear_out()
        res = await self.deliver(A, [net_msg(A, ME, to="FileFix", subject=subject, text=text)])
        return res, "\n".join(l for m in self.out(A) if m.frm == "FileFix" for l in m.body)

    async def test_subscribe_unsubscribe_and_permissions(self):
        link = lambda: self.mgr.link_for(self.mgr.cfg.links[0].address)
        res, reply = await self.ask("+UTIL1\n+GEHEIM\n-BASE\n%LIST")
        self.assertEqual(res["areafix"], 1)
        self.assertIn("+UTIL1: subscribed", reply)
        self.assertIn("+GEHEIM: not available", reply)
        self.assertEqual((link().receives("UTIL1"), link().receives("BASE"), link().receives("GEHEIM")), (True, False, False))
        self.assertEqual(link().tic_areas, ["BASE"])                       # Senderechte bleiben unverändert
        self.mgr._load_subs()
        self.assertTrue(link().receives("UTIL1"))

    async def test_wrong_password_changes_nothing(self):
        res, reply = await self.ask("+UTIL1", subject="falsch")
        self.assertEqual((res["areafix"], res["bad"]), (0, 1))
        self.assertIn("wrong password", reply)
        self.assertFalse(self.mgr.cfg.links[0].receives("UTIL1"))


if __name__ == "__main__":
    unittest.main()
