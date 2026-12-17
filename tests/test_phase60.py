"""BinkP über TLS zwischen zwei Instanzen."""
import json
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_phase6 as p6
from phosphor import binkp
from phosphor.config import Config
from phosphor.server import BBSServer


@unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
class BinkpTlsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        tls = root / "hub" / "config" / "tls"
        tls.mkdir(parents=True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(tls / "key.pem"),
                        "-out", str(tls / "cert.pem"), "-days", "2", "-subj", "/CN=localhost"],
                       check=True, capture_output=True)
        self.print = binkp.fingerprint(ssl.PEM_cert_to_DER_cert((tls / "cert.pem").read_text()))
        port = p6.free_port()
        self.servers = []
        for name, cfg in (
            ("hub", {"enabled": True, "address": p6.HUB, "binkp_tls_port": port, "binkp_host": "127.0.0.1",
                     "links": [{"name": "Leaf", "address": p6.ME, "password": "hubsecret"}]}),
            ("leaf", {"enabled": True, "address": p6.ME, "links": [
                {"name": "Hub", "address": p6.HUB, "host": "127.0.0.1", "port": port, "password": "hubsecret",
                 "tls": True}]})):
            (root / name / "config").mkdir(parents=True, exist_ok=True)
            (root / name / "config" / "ftn.json").write_text(json.dumps(cfg))
            server = BBSServer(root / name, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
            await server.start()
            self.servers.append(server)
        self.leaf = self.servers[1]

    async def asyncTearDown(self):
        for server in reversed(self.servers):
            await server.stop()
            server.db.close()
        self.tmp.cleanup()

    async def call(self, fingerprint):
        link = self.leaf.ftn.cfg.links[0]
        link.tls_fingerprint = fingerprint
        return await self.leaf.ftn.poll(link)

    async def test_fingerprint_decides(self):
        self.assertTrue((await self.call(":".join(self.print[i:i + 2].upper() for i in range(0, 64, 2)))).startswith("ok"))
        self.assertIn("fingerprint does not match", await self.call("00" * 32))
        self.assertIn("failed", await self.call("Unsinn"))
        self.assertIn("CERTIFICATE_VERIFY_FAILED", await self.call(""))    # selbst erzeugt: ohne Fingerabdruck nein


if __name__ == "__main__":
    unittest.main()
