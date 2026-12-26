"""Phase 5 Teil 1: Plugins, Telnet über TLS, SSH."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path

from phosphor import auth, xfer
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client

try:
    import asyncssh
    HAVE_SSH = True
except ImportError:
    HAVE_SSH = False

ENTER = "\r\0"

PLUGIN = '''
def setup(api):
    api.strings("en", {"my.title": "My plug", "my.hi": "|10Plugin says hi to |15|UN"})

    @api.on("login")
    def on_login(session):
        api.set("last", session.user["handle"])

    @api.on("login")
    def boom(session):
        raise RuntimeError("hook bug")

    @api.on("message_posted")
    async def on_post(session, area, message_id, subject):
        api.set("post", [subject, area["tag"]])

    @api.action("hi")
    async def hi(s, arg):
        await s.say("my.hi")
        await s.pause()

    @api.action("crash")
    async def crash(s, arg):
        raise ValueError("oops")

    api.menu_item("main", "X", "my.title", "myplug.hi")
    api.menu_item("main", "Z", "Crash it", "myplug.crash")
'''


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Base(unittest.IsolatedAsyncioTestCase):
    config_kw = {}

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        self.prepare()
        kw = dict(self.config_kw)
        for key in ("tls_port", "ssh_port", "web_port", "nntp_port", "smtp_port"):
            if kw.get(key) == "auto":
                kw[key] = free_port()           # pro Test ein frischer Port
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0, **kw))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.alice = self.db.create_user("alice", h, level=10)
        self.sysop = self.db.create_user("sysop", h, level=255)

    def prepare(self):
        pass

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def telnet_login(self, handle, reader=None, writer=None):
        if reader is None:
            reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(reader, writer)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        while "press any key" not in c.buf and "Read your new mail" not in c.buf:     # Frage bei ungelesener Post
            c.buf += (await asyncio.wait_for(c.r.read(4096), 12)).decode("latin-1") or "press any key"
        if "Read your new mail" in c.buf:
            c.send("n")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c


class PluginTests(Base):
    def prepare(self):
        (self.base / "plugins").mkdir(parents=True)
        (self.base / "plugins" / "myplug.py").write_text(PLUGIN)
        (self.base / "plugins" / "broken.py").write_text("def setup(api):\n    api.menu_item('main', 'M', 'dup', 'x')\n")
        (self.base / "plugins" / "syntax.py").write_text("def setup(api) oops")
    config_kw = {"plugins_enabled": ["myplug", "broken", "syntax", "nothere", "../evil"]}

    async def test_loading_and_isolation(self):
        pm = self.server.plugins
        self.assertEqual(sorted(pm.loaded), ["myplug"])
        self.assertEqual(sorted(pm.errors), ["../evil", "broken", "nothere", "syntax"])
        self.assertIn("already used", pm.errors["broken"])

    async def test_actions_hooks_and_storage(self):
        c = await self.telnet_login("alice")
        api = self.server.plugins.loaded["myplug"]
        self.assertEqual(api.get("last"), "alice")             # Hook lief, obwohl ein anderer Hook abstürzte
        await c.expect("My plug")                              # Menüpunkt wurde ergänzt
        c.send("X")
        await c.expect("Plugin says hi to alice")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("Z")                                            # Plugin-Aktion stürzt ab -> Anruf läuft weiter
        await c.expect("had a problem")
        await c.expect("Main Menu")
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("Write the first message?")
        c.send("y")
        await c.expect("Subject: ")
        c.send("From plugin test" + ENTER)
        await c.expect("01> ")
        c.send("x" + ENTER)
        await c.expect("02> ")
        c.send("/S" + ENTER)
        await c.expect("Message saved")
        self.assertEqual(api.get("post"), ["From plugin test", "general"])

    async def test_admin_overview(self):
        c = await self.telnet_login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        c.send("X")
        await c.expect("Plugins")
        await c.expect("OK  myplug")
        await c.expect("ERR broken")


class BuiltinPluginTests(Base):
    config_kw = {"plugins_enabled": ["hello", "quote"], "plugins": {"quote": {"extra": ["Extra line"]}}}

    async def test_hello_and_quote(self):
        c = await self.telnet_login("alice")
        c.send("I")
        await c.expect("Hello, alice! This menu was opened 1 time(s); the board has counted 1 login(s)")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("D")
        await c.expect("Quote of the day")
        await c.expect("press any key")


@unittest.skipUnless(shutil.which("openssl"), "openssl fehlt")
class TlsTests(Base):
    def prepare(self):
        d = self.base / "config" / "tls"
        d.mkdir(parents=True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(d / "key.pem"),
                        "-out", str(d / "cert.pem"), "-days", "2", "-subj", "/CN=localhost"],
                       check=True, capture_output=True)

    config_kw = {"tls_port": "auto"}

    async def test_login_over_tls(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        r, w = await asyncio.open_connection("127.0.0.1", self.server.tls_port, ssl=ctx)
        self.assertTrue(w.get_extra_info("ssl_object").version().startswith("TLS"))
        c = await self.telnet_login("alice", r, w)
        self.assertEqual(self.server.nodes[1].via, "tls")
        c.send("Q")
        await c.expect("Thanks for calling")

    async def test_plain_port_still_works_and_missing_cert_is_not_fatal(self):
        c = await self.telnet_login("alice")
        c.send("Q")
        await c.expect("Thanks for calling")


@unittest.skipUnless(HAVE_SSH, "asyncssh nicht installiert")
class SshTests(Base):
    config_kw = {"ssh_port": "auto"}

    async def connect(self, username, password=None):
        conn = await asyncssh.connect("127.0.0.1", self.server.ssh_port, username=username,
                                      password=password, known_hosts=None, public_key_auth=False,
                                      kbdint_auth=False)
        proc = await conn.create_process(term_type="xterm", term_size=(100, 30), encoding=None)
        return conn, proc, Client(proc.stdout, proc.stdin)

    async def prompts(self, c):
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")

    async def test_login_menu_resize_logout(self):
        conn, proc, c = await self.connect("alice", "password1")
        await self.prompts(c)
        await c.expect("press any key")                       # kein Login-Dialog: SSH hat schon angemeldet
        c.send(" ")
        await c.expect("Main Menu")
        node = self.server.nodes[1]
        self.assertEqual((node.via, node.stream.width, node.stream.height), ("ssh", 100, 30))
        proc.change_terminal_size(60, 40)
        await asyncio.sleep(0.5)
        self.assertEqual((node.stream.width, node.stream.height), (60, 40))
        c.send("W")
        await c.expect("alice")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        conn.close()
        await conn.wait_closed()

    async def test_wrong_password_rejected(self):
        with self.assertRaises(asyncssh.PermissionDenied):
            await asyncssh.connect("127.0.0.1", self.server.ssh_port, username="alice", password="nope",
                                   known_hosts=None, public_key_auth=False, kbdint_auth=False)
        self.db.update_user(self.alice, locked=1)
        with self.assertRaises(asyncssh.PermissionDenied):
            await asyncssh.connect("127.0.0.1", self.server.ssh_port, username="alice", password="password1",
                                   known_hosts=None, public_key_auth=False, kbdint_auth=False)

    async def test_commands_and_no_pty_refused(self):
        async with asyncssh.connect("127.0.0.1", self.server.ssh_port, username="alice", password="password1",
                                    known_hosts=None, public_key_auth=False, kbdint_auth=False) as conn:
            res = await conn.run("ls", check=False)
            self.assertNotEqual(res.exit_status, 0)
            self.assertIn("interactive terminal", res.stdout)
            res = await conn.run(check=False)                  # Shell ohne PTY
            self.assertIn("terminal is required", res.stdout)

    async def test_registration_via_new_user(self):
        conn, proc, c = await self.connect("new")
        await self.prompts(c)
        await c.expect("Choose a handle")
        c.send("sshuser" + ENTER)
        await c.expect("Choose a password")
        c.send("secret123" + ENTER)
        await c.expect("Repeat password")
        c.send("secret123" + ENTER)
        for _ in range(3):
            await c.expect("(optional): ")
            c.send(ENTER)
        await c.expect("Account created")
        await c.expect("Read your new mail")           # die Willkommens-Post
        c.send("n")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        self.assertIsNotNone(self.db.get_user_by_handle("sshuser"))
        conn.close()

    async def test_old_terminal_clients_can_connect_with_rsa_or_ecdsa_and_cbc(self):
        """SyncTERM & Co. können oft kein Ed25519 und keine GCM/CTR-Chiffren: Der Server bietet RSA, ECDSA und CBC zusätzlich an."""
        cfg = self.base / "config"
        for name in ("ssh_host_key", "ssh_host_key_rsa", "ssh_host_key_ecdsa"):
            self.assertTrue((cfg / name).exists(), name)
        conn = await asyncssh.connect("127.0.0.1", self.server.ssh_port, username="alice", password="password1",     # genau das Angebot von SyncTERM (cryptlib)
                                      known_hosts=None, public_key_auth=False, kbdint_auth=False, kex_algs=["ecdh-sha2-nistp256"],
                                      server_host_key_algs=["rsa-sha2-256"], encryption_algs=["aes256-ctr"], mac_algs=["hmac-sha2-256"])
        conn.close()
        for alg in ("ssh-rsa", "rsa-sha2-256", "ecdsa-sha2-nistp256", "ssh-ed25519"):
            conn = await asyncssh.connect("127.0.0.1", self.server.ssh_port, username="alice", password="password1",
                                          known_hosts=None, public_key_auth=False, kbdint_auth=False,
                                          server_host_key_algs=[alg], encryption_algs=["aes128-cbc"])
            self.assertEqual(conn.get_extra_info("send_cipher"), "aes128-cbc")
            conn.close()

    async def test_binary_upload_over_ssh(self):
        data = os.urandom(2500) + b"\xff\xff\xff" + b"\r\n\r\x00" * 50 + b"END"
        src = Path(self.tmp.name) / "blob.bin"
        src.write_bytes(data)
        conn, proc, c = await self.connect("sysop", "password1")
        await self.prompts(c)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        c.send("U")
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Ready to receive")
        ch = xfer.StreamChannel(proc.stdout, proc.stdin)
        await xfer.send_ymodem(ch, [("blob.bin", src)])
        await c.expect("Description")
        c.send("ssh upload" + ENTER)
        await c.expect("is now available")
        f = self.db.list_files(1)[0]
        self.assertEqual(self.server.storage.path(f).read_bytes(), data)
        conn.close()


if __name__ == "__main__":
    unittest.main()
