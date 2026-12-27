"""Zmodem über echte lrzsz-Programme (sz/rz). Läuft nur, wenn lrzsz gefunden wird; sonst übersprungen.

Gesucht wird im PATH (sz/rz bzw. lsz/lrz) oder in dem Ordner, den die Umgebungsvariable LRZSZ_DIR nennt.
"""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from phosphor import auth, xfer
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phase3 import ClientChannel
from test_phase5a import ENTER
from test_phosphor import Client


def _find(*names):
    extra = os.environ.get("LRZSZ_DIR", "")
    return next((p for n in names for p in [shutil.which(n, path=(extra + os.pathsep if extra else "") + os.environ.get("PATH", ""))] if p), None)


SZ, RZ = _find("sz", "lsz"), _find("rz", "lrz")


class PeerChannel(ClientChannel):
    async def read_some(self, n, timeout):
        try:
            first = await asyncio.wait_for(self._next(), timeout)
        except asyncio.TimeoutError:
            return b""
        out = bytearray([first])
        while self.raw and len(out) < n:
            out.append(await self._next())
        return bytes(out)


async def run_peer(ch, argv, cwd, timeout=60):
    """Lässt ein echtes sz/rz auf der Clientseite laufen und verbindet es mit dem Telnet-Kanal."""
    proc = await asyncio.create_subprocess_exec(*argv, cwd=str(cwd), stdin=asyncio.subprocess.PIPE,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

    async def out():
        while True:
            data = await proc.stdout.read(4096)
            if not data:
                return
            await ch.write(data)

    async def inp():
        while True:
            data = await ch.read_some(4096, 0.5)
            if data:
                try:
                    proc.stdin.write(data)
                    await proc.stdin.drain()
                except (BrokenPipeError, ConnectionError):
                    return

    t1, t2 = asyncio.ensure_future(out()), asyncio.ensure_future(inp())
    try:
        await asyncio.wait_for(proc.wait(), timeout)
        await asyncio.wait_for(t1, 5)
    finally:
        t1.cancel()
        t2.cancel()
        await asyncio.gather(t1, t2, return_exceptions=True)          # erst warten, sonst liest der Test doppelt vom Socket
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return proc.returncode, (await proc.stderr.read()).decode("latin-1")


@unittest.skipUnless(SZ and RZ, "lrzsz (sz/rz) nicht gefunden")
class ZmodemTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / "src"
        self.dl = Path(self.tmp.name) / "dl"
        self.src.mkdir()
        self.dl.mkdir()
        self.server = BBSServer(Path(self.tmp.name) / "bbs", Config(host="127.0.0.1", port=0, sz_path=SZ, rz_path=RZ))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.db.create_user("alice", h, level=10)
        self.sysop = self.db.create_user("sysop", h, level=255)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def login(self, handle="sysop"):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")
        return c

    async def test_upload_binary_file(self):
        data = os.urandom(120_000) + b"\xff" * 900 + b"\r\r\n\x00\x18\x18\x11\x13" + b"END"      # Zmodem-Steuerbytes und Telnet-IAC
        (self.src / "blob.bin").write_bytes(data)
        c = await self.login()
        c.send("U")
        await c.expect("Transfer protocol")
        await c.expect("Zmodem")
        c.send("Z")
        await c.expect("Ready to receive")
        rc, err = await run_peer(PeerChannel(c.r, c.w), [SZ, "-b", "-e", "blob.bin"], self.src)
        self.assertEqual(rc, 0, err)
        await c.expect("Received blob.bin")
        await c.expect("Description")
        c.send("Zmodem upload" + ENTER)
        await c.expect("is now available")
        f = self.db.list_files(1)[0]
        self.assertEqual((f["name"], f["size"]), ("blob.bin", len(data)))
        self.assertEqual(self.server.storage.path(f).read_bytes(), data)

    async def test_download_two_files(self):
        from test_phase9 import put_file
        a, b = os.urandom(70_000) + b"\xff\xff\x00", b"second file\r\n" * 300
        put_file(self, self.db, 1, "one.bin", a, self.sysop)
        put_file(self, self.db, 1, "two.txt", b, self.sysop)
        c = await self.login()
        c.send("D")
        await c.expect("File number(s)")
        c.send("1,2" + ENTER)
        await c.expect("Transfer protocol")
        c.send("Z")
        await c.expect("Sending 2 file(s)")
        rc, err = await run_peer(PeerChannel(c.r, c.w), [RZ, "-b", "-e", "-y"], self.dl)
        self.assertEqual(rc, 0, err)
        await c.expect("Transfer complete")
        self.assertEqual((self.dl / "one.bin").read_bytes(), a)
        self.assertEqual((self.dl / "two.txt").read_bytes(), b)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_file(1)["downloads"], 1)

    async def test_aborted_upload_leaves_the_bbs_usable(self):
        (self.src / "big.bin").write_bytes(os.urandom(400_000))
        c = await self.login()
        c.send("U")
        await c.expect("Transfer protocol")
        c.send("Z")
        await c.expect("Ready to receive")
        ch = PeerChannel(c.r, c.w)
        proc = await asyncio.create_subprocess_exec(SZ, "-b", "-e", "big.bin", cwd=str(self.src), stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        sent = 0
        while sent < 20000:                                             # ein Stück übertragen, dann abbrechen
            try:                                                        # sz wartet manchmal auf eine Antwort, die erst
                data = await asyncio.wait_for(proc.stdout.read(4096), 0.5)      # nach dem kurzen Lesen unten eintrifft:
            except asyncio.TimeoutError:                                # ohne Zeitlimit warten dann beide aufeinander
                data = b""
            else:
                self.assertTrue(data, "sz hat sich vorzeitig beendet")
            if data:
                await ch.write(data)
                sent += len(data)
            back = await ch.read_some(4096, 0.2)
            if back:
                proc.stdin.write(back)
        proc.kill()
        await proc.wait()
        await ch.write(b"\x18" * 8 + b"\x08" * 10)                      # Zmodem-Abbruch (Ctrl-X)
        await c.expect("press any key", timeout=40)                     # die BBS meldet sich zurück (Fehlschlag oder Abbruch)
        c.send(" ")
        await c.expect("[Q]uit", timeout=20)
        self.assertEqual(self.db.list_files(1), [])
        self.assertEqual(self.db.pending_files(), [])
        c.send("L")                                                     # der Bildschirm reagiert wieder normal
        await c.expect("[Q]uit", timeout=20)


if __name__ == "__main__":
    unittest.main()
