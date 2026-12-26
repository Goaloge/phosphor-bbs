"""DNSBL, anonymes FTP, STARTTLS, QWKE, BinkP-Wiederaufnahme, Maus, Rechtschreibprüfung."""
import asyncio_quiet  # noqa: F401
import asyncio
import ftplib
import io
import poplib
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import binkp, dnsbl, menus, qwk, spell
from phosphor.config import Config
from phosphor.server import BBSServer
from phosphor.telnet import TelnetStream


class SmallTests(unittest.IsolatedAsyncioTestCase):
    async def test_dnsbl(self):
        async def fake(name):
            return {"4.3.2.1.bad.example": ["127.0.0.2"], "4.3.2.1.err.example": ["127.255.255.254"]}.get(name, [])
        with mock.patch.object(dnsbl, "_lookup", fake):
            self.assertEqual(await dnsbl.listed("1.2.3.4", "err.example, bad.example"), "bad.example")
            self.assertEqual(await dnsbl.listed("192.168.1.1", "bad.example"), "")

    def test_spell(self):
        words = {"haus", "the", "cat"}
        self.assertEqual(spell.next_unknown(["> xyz", "the cats qqq"], 0, 0, words, "en"), (1, 9, "qqq"))
        self.assertIsNone(spell.next_unknown(["the cat"], 0, 0, words, "en"))

    def test_qwke_round_trip(self):
        long = "Ein sehr langer Betreff, viel zu lang"
        msg = {"to": "ALL", "subject": long[:25], "body": "Subject: %s\n\nText" % long}
        qwk._apply_long_lines(msg)
        self.assertEqual((msg["subject"], msg["body"]), (long, "Text"))
        plain = {"to": "ALL", "subject": "Hallo", "body": "Subject: etwas anderes"}
        qwk._apply_long_lines(plain)
        self.assertEqual(plain["subject"], "Hallo")

    async def test_mouse(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"\x1b[<0;120;40M")
        self.assertEqual(await TelnetStream(reader, None).read_key(), "MOUSE:120:40")
        s = SimpleNamespace(t=lambda k: k)
        self.assertEqual(menus._clicked(s, [{"text": "a"}, {"text": "b"}], 3, 4, False, 3, False), 1)

    async def test_binkp_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            out, inbound = Path(d) / "big.pkt", Path(d) / "in"
            inbound.mkdir()
            out.write_bytes(bytes(range(256)) * 200)
            size, mtime = out.stat().st_size, int(out.stat().st_mtime)
            mgr = SimpleNamespace(inbound=inbound)
            partial = inbound / ".partial" / ("x-%d-%d-big.pkt" % (size, mtime))
            partial.parent.mkdir()
            partial.write_bytes(out.read_bytes()[:20000])
            got = []

            async def serve(r, w):
                s = binkp.Session(r, w, mgr, False)
                await s.transfer([])
                got.append(s)
            mgr.freq = SimpleNamespace(allowed=lambda link: False)
            server = await asyncio.start_server(serve, "127.0.0.1", 0)
            r, w = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
            client = binkp.Session(r, w, mgr, True)
            await asyncio.wait_for(client.transfer([out]), 20)
            await asyncio.sleep(0.5)
            self.assertEqual((inbound / "big.pkt").read_bytes(), out.read_bytes())
            self.assertEqual(client.result.sent, [out])
            self.assertLess(got[0].total_in, size)
            w.close()
            server.close()


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
    async def test_stls_and_anonymous_ftp(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config" / "tls").mkdir(parents=True)
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                            "-keyout", d + "/config/tls/key.pem", "-out", d + "/config/tls/cert.pem"],
                           check=True, capture_output=True)
            import socket

            def free():
                with socket.socket() as so:
                    so.bind(("127.0.0.1", 0))
                    return so.getsockname()[1]
            cfg = Config(host="127.0.0.1", port=0, pop3_port=free(), ftp_port=free(), ftp_anonymous=True)
            server = BBSServer(Path(d), cfg)
            await server.start()
            try:
                def client():
                    ctx = ssl._create_unverified_context()
                    p = poplib.POP3("127.0.0.1", server.pop3.port, timeout=10)
                    self.assertIn("STLS", p.capa())
                    p.stls(ctx)
                    self.assertNotIn("STLS", p.capa())
                    p.quit()
                    f = ftplib.FTP()
                    f.connect("127.0.0.1", server.ftp.port, timeout=10)
                    self.assertTrue(f.login().startswith("230"))
                    f.retrlines("LIST", lambda line: None)
                    with self.assertRaises(ftplib.error_perm):
                        f.storbinary("STOR x.txt", io.BytesIO(b"x"))
                    f.quit()
                await asyncio.get_running_loop().run_in_executor(None, client)
            finally:
                await server.stop()
                server.db.close()


if __name__ == "__main__":
    unittest.main()
