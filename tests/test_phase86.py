"""Schutz: Sperre nach zu vielen Verbindungen, Länder sperren, Login-Zeit, Sperrtext, Sperr-Programm."""
import asyncio_quiet  # noqa: F401
import asyncio
import io
import time
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from phosphor import geoblock
from phosphor.config import Config
from phosphor.server import BBSServer, Guard
Server = BBSServer


class GeoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config" / "countries").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        (self.base / "config" / "countries" / name).write_text(text)

    def test_codes(self):
        self.assertEqual(geoblock.parse_codes("RU, cn;ru  X1 abc de"), ["ru", "cn", "de"])
        self.assertEqual(geoblock.parse_codes(""), [])

    def test_blocks_listed_ranges_v4_and_v6(self):
        self.put("ru.zone", "# Kommentar\n198.51.100.0/24\n203.0.113.0/25\nquatsch\n")
        self.put("ru.v6.zone", "2001:db8::/32\n")
        g = geoblock.CountryBlock(self.base, "RU")
        self.assertEqual(g.blocked("198.51.100.77"), "ru")
        self.assertEqual(g.blocked("203.0.113.10"), "ru")
        self.assertIsNone(g.blocked("203.0.113.200"))
        self.assertEqual(g.blocked("2001:db8::1"), "ru")
        self.assertEqual(g.blocked("::ffff:198.51.100.5"), "ru")               # IPv4 in IPv6-Schreibweise
        self.assertIsNone(g.blocked("192.0.2.1"))
        self.assertIsNone(g.blocked("kein-ip"))

    def test_missing_lists_block_nothing_and_are_reported(self):
        g = geoblock.CountryBlock(self.base, "ru cn")
        self.assertEqual(g.missing(), ["ru", "cn"])
        self.assertIsNone(g.blocked("198.51.100.77"))
        self.put("cn.zone", "198.51.100.0/24\n")
        g.set_codes("ru cn")
        self.assertEqual(g.missing(), ["ru"])
        self.assertEqual(g.blocked("198.51.100.1"), "cn")

    def test_changed_list_is_reread(self):
        self.put("ru.zone", "198.51.100.0/24\n")
        g = geoblock.CountryBlock(self.base, "ru")
        self.assertEqual(g.blocked("198.51.100.1"), "ru")
        self.put("ru.zone", "192.0.2.0/24\n")
        g._checked = float("-inf")
        self.assertIsNone(g.blocked("198.51.100.1"))
        self.assertEqual(g.blocked("192.0.2.9"), "ru")

    def test_fetch_writes_lists_and_reports_errors(self):
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(url, timeout=0):
            if "/ru.zone" in url and "ipv6" not in url:
                return Resp(b"198.51.100.0/24\n")
            if "ipv6" in url:
                raise OSError("keine IPv6-Liste")
            return Resp(b"Fehlerseite, keine Adressen")
        res = geoblock.fetch(self.base, ["ru", "zz", "1"], opener=opener)
        self.assertEqual(res["ru"], "ok")
        self.assertIn("keine Adressbereiche", res["zz"])
        self.assertEqual(res["1"], "kein Länderkürzel")
        self.assertTrue((self.base / "config" / "countries" / "ru.zone").is_file())
        self.assertFalse((self.base / "config" / "countries" / "zz.zone").exists())


class GuardTests(unittest.TestCase):
    def test_too_many_connections_ban(self):
        g = Guard(Config(conn_ban_count=3, conn_ban_window=60, ban_minutes=5))
        calls = []
        g.on_ban = lambda ip, why: calls.append((ip, why))
        self.assertEqual([g.connect("198.51.100.1") for _ in range(3)], [True, True, True])
        self.assertFalse(g.connect("198.51.100.1"))                       # die vierte in kurzer Zeit
        self.assertTrue(g.banned_now("198.51.100.1"))
        self.assertEqual(calls, [("198.51.100.1", "rate")])
        self.assertTrue(g.connect("198.51.100.2"))                        # andere Adressen bleiben frei

    def test_own_machine_is_never_rate_banned(self):
        g = Guard(Config(conn_ban_count=1, conn_ban_window=120))
        for ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(all(g.connect(ip) for _ in range(20)), ip)

    def test_off_by_default(self):
        g = Guard(Config())
        self.assertTrue(all(g.connect("198.51.100.1") for _ in range(50)))
        self.assertFalse(g.banned_now("198.51.100.1"))

    def test_window_expires(self):
        g = Guard(Config(conn_ban_count=2, conn_ban_window=10))
        with mock.patch("phosphor.server.time.time", return_value=1000.0):
            g.connect("198.51.100.1"); g.connect("198.51.100.1")
        with mock.patch("phosphor.server.time.time", return_value=1100.0):
            self.assertTrue(g.connect("198.51.100.1"))

    def test_fail_ban_also_calls_the_hook(self):
        g = Guard(Config(ban_after_fails=2, ban_minutes=1))
        calls = []
        g.on_ban = lambda ip, why: calls.append(why)
        g.fail("198.51.100.5"); g.fail("198.51.100.5")
        self.assertEqual(calls, ["fails"])


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        cfg = Config(); cfg.save(self.base / "config" / "bbs.json")

    def tearDown(self):
        self.tmp.cleanup()

    def server(self, **kw):
        return Server(self.base, Config(**kw))

    def test_blocked_text_file_replaces_default(self):
        s = self.server()
        self.assertEqual(s._blocked_bytes("Default"), b"Default\r\n")
        (self.base / "config" / "blocked.txt").write_bytes(b"Gesperrt.\nKontakt: sysop\n")
        self.assertEqual(s._blocked_bytes("Default"), b"Gesperrt.\r\nKontakt: sysop\r\n")
        (self.base / "config" / "blocked.txt").write_bytes(b"  \n")
        self.assertEqual(s._blocked_bytes("Default"), b"Default\r\n")

    def test_ban_command_runs_without_shell_and_replaces_ip(self):
        out = self.base / "got.txt"
        s = self.server(ban_command="%s -c 'import sys;open(sys.argv[1],\"w\").write(sys.argv[2])' %s {ip}" % (__import__("sys").executable, out))

        async def go():
            s._run_ban_command("198.51.100.9", "rate")
            await asyncio.sleep(1.5)
        asyncio.run(go())
        self.assertEqual(out.read_text(), "198.51.100.9")

    def test_ban_command_ignores_non_addresses_and_empty(self):
        s = self.server(ban_command="/bin/echo {ip}")
        with mock.patch("asyncio.create_subprocess_exec") as m:
            s._run_ban_command("x; rm -rf /", "rate")
            s2 = self.server()
            s2._run_ban_command("198.51.100.9", "rate")
        m.assert_not_called()

    def test_settings_are_in_the_panel_and_documented(self):
        from phosphor import gui
        keys = [f[0] for g in gui.GROUPS for f in g[1]]
        for k in ("conn_ban_count", "conn_ban_window", "login_timeout", "block_countries", "ban_command"):
            self.assertIn(k, keys)


class WireTests(unittest.IsolatedAsyncioTestCase):
    """Mit echten Verbindungen auf einem freien Port."""

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.server = None

    async def asyncTearDown(self):
        if self.server:
            await self.server.stop()
            self.server.db.close()
        self.tmp.cleanup()

    async def start(self, **kw):
        cfg = Config(host="127.0.0.1", port=0, **kw)
        cfg.save(self.base / "config" / "bbs.json")
        self.server = BBSServer(self.base, cfg)
        await self.server.start()
        return self.server._server.sockets[0].getsockname()[1]

    async def read_all(self, port, wait=3.0):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        data = b""
        try:
            while True:
                chunk = await asyncio.wait_for(r.read(4096), wait)
                if not chunk:
                    return data, True
                data += chunk
        except asyncio.TimeoutError:
            return data, False
        finally:
            w.close()

    async def test_country_block_rejects_with_the_blocked_text(self):
        (self.base / "config" / "countries").mkdir(parents=True)
        (self.base / "config" / "countries" / "xx.zone").write_text("127.0.0.0/8\n")
        (self.base / "config" / "blocked.txt").write_text("Dein Land ist gesperrt.\n")
        port = await self.start(block_countries="XX")
        data, closed = await self.read_all(port)
        self.assertIn(b"Dein Land ist gesperrt.", data)
        self.assertTrue(closed)

    @mock.patch.object(Guard, "local", staticmethod(lambda ip: False))     # die Testanrufer kommen von 127.0.0.1
    async def test_connection_flood_gets_banned_then_rejected(self):
        port = await self.start(conn_ban_count=2, conn_ban_window=60, ban_minutes=5)
        for _ in range(2):
            data, _ = await self.read_all(port, wait=0.5)
            self.assertNotIn(b"Too many", data)
        data, closed = await self.read_all(port)
        self.assertIn(b"Too many connections", data)
        data, closed = await self.read_all(port)                                # und bleibt gesperrt
        self.assertIn(b"Too many failed attempts", data)

    async def test_login_timeout_hangs_up(self):
        port = await self.start(login_timeout=1)
        t0 = time.monotonic()
        data, closed = await self.read_all(port, wait=5.0)
        self.assertTrue(closed)
        self.assertLess(time.monotonic() - t0, 4.5)


if __name__ == "__main__":
    unittest.main()
