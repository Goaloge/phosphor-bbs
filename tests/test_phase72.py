"""Passwort per E-Mail zurücksetzen."""
import asyncio
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from phosphor import auth, verify
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client


class ResetTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_looks_the_same_and_known_can_reset(self):
        mails = []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(
                verify, "send_via_relay", lambda cfg, to, subject, body, *a, **k: mails.append((to, body))):
            cfg = Config(host="127.0.0.1", port=0, detect_terminal=False, password_reset=True, email_verify=True,
                         relay_host="localhost", relay_from="bbs@example.org", login_attempts=6)
            server = BBSServer(Path(d), cfg)
            await server.start()
            try:
                db = server.db
                uid = db.create_user("alice", auth.hash_password("oldsecret1"), email="a@example.org")
                db.update_user(uid, email_verified=1)
                c = Client(*await asyncio.open_connection("127.0.0.1", server.port))
                await c.expect("Language"); c.send("E")
                await c.expect("Choose"); c.send("3")
                await c.expect("Handle"); c.send("nobody\r\0")
                await c.expect("assword"); c.send("?\r\0")
                await c.expect("on its way")
                await c.expect("Code from"); c.send("123456\r\0")
                await c.expect("wrong or no longer")
                await c.expect("Code from"); c.send("\r\0")
                self.assertEqual(mails, [])
                await c.expect("Handle"); c.send("alice\r\0")
                await c.expect("assword"); c.send("?\r\0")
                await c.expect("on its way")
                await c.expect("Code from")
                await asyncio.sleep(0.3)
                self.assertEqual(mails[0][0], "a@example.org")
                code = re.search(r"\b\d{6}\b", mails[0][1]).group(0)
                c.send(code + "\r\0")
                await c.expect(":"); c.send("newsecret1\r\0")
                await c.expect(":"); c.send("newsecret1\r\0")
                await c.expect("New password saved")
                self.assertTrue(auth.verify_password("newsecret1", db.get_user(uid)["pw_hash"]))
                c.w.close()
                await asyncio.sleep(0.5)
            finally:
                await server.stop()
                server.db.close()


if __name__ == "__main__":
    unittest.main()
