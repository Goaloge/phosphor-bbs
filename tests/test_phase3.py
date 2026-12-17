"""Phase 3: Dateibereiche - Upload, Freigabe, Download über die echte Telnet-Verbindung."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import auth, xfer
from phosphor.config import Config
from phosphor.files import parse_numbers, safe_name
from phosphor.server import BBSServer
from phosphor.telnet import Disconnected
from test_phosphor import Client

ENTER = "\r\0"
IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240


class ClientChannel:
    """Telnet-Client-Seite für Übertragungen: Binary-Option, IAC-Maskierung."""

    def __init__(self, reader, writer):
        self.r, self.w = reader, writer
        self.raw, self.acc = bytearray(), bytearray()
        # Die Aushandlung des Binärmodus kann schon im Text-Puffer des Tests gelandet sein: vorsorglich antworten.
        self.w.write(bytes([IAC, WILL, 0, IAC, DO, 0]))

    async def _rb(self):
        if not self.raw:
            data = await self.r.read(4096)
            if not data:
                raise Disconnected()
            self.raw += data
        return self.raw.pop(0)

    async def _next(self):
        while True:
            b = await self._rb()
            if b != IAC:
                return b
            cmd = await self._rb()
            if cmd == IAC:
                return IAC
            if cmd in (DO, DONT, WILL, WONT):
                opt = await self._rb()
                if cmd == DO:
                    self.w.write(bytes([IAC, WILL if opt == 0 else WONT, opt]))
                elif cmd == WILL:
                    self.w.write(bytes([IAC, DO if opt == 0 else DONT, opt]))
            elif cmd == SB:
                while not (await self._rb() == IAC and await self._rb() == SE):
                    pass

    async def _fill(self, n):
        while len(self.acc) < n:
            self.acc.append(await self._next())

    async def read(self, n, timeout):
        try:
            await asyncio.wait_for(self._fill(n), timeout)
        except asyncio.TimeoutError:
            return None
        out = bytes(self.acc[:n])
        del self.acc[:n]
        return out

    async def write(self, data):
        self.w.write(data.replace(b"\xff", b"\xff\xff"))
        await self.w.drain()

    async def purge(self):
        self.acc.clear()


class UnitTests(unittest.TestCase):
    def test_parse_numbers(self):
        self.assertEqual(parse_numbers("1,3-5", 10), [1, 3, 4, 5])
        self.assertEqual(parse_numbers("2 2 99 x 0", 5), [2])
        self.assertEqual(parse_numbers("4-9", 6), [4, 5, 6])

    def test_safe_name(self):
        self.assertEqual(safe_name("../../etc/passwd"), "passwd")
        self.assertEqual(safe_name("C:\\dos\\game.zip"), "game.zip")
        self.assertEqual(safe_name("..."), "file")
        self.assertEqual(safe_name("a|b\x1b[31m.txt"), "a_b_[31m.txt")


class FileFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / "src"
        self.src.mkdir()
        self.server = BBSServer(Path(self.tmp.name) / "bbs", Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.alice = self.db.create_user("alice", h, level=10)
        self.sysop = self.db.create_user("sysop", h, level=255)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def login(self, handle):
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
        return c

    async def open_area(self, c):
        c.send("F")
        await c.expect("Files")
        c.send("A")
        await c.expect("Area number")
        c.send("1" + ENTER)
        await c.expect("[Q]uit")

    async def upload(self, c, proto, name, path):
        c.send("U")
        await c.expect("Transfer protocol")
        c.send(proto)
        await c.expect("Ready to receive")
        ch = ClientChannel(c.r, c.w)
        if proto == "Y":
            await xfer.send_ymodem(ch, [(name, path)])
        else:
            await xfer.send_xmodem(ch, path, use_1k=(proto == "1"))

    async def test_upload_approve_view_download(self):
        text = self.src / "hello.txt"
        text.write_bytes(b"Hello from the test file\nSecond line\n")

        # 1. Alice lädt per Ymodem hoch -> wartet auf Freigabe
        c = await self.login("alice")
        await self.open_area(c)
        await self.upload(c, "Y", "hello.txt", text)
        await c.expect("Received hello.txt")
        await c.expect("Description")
        c.send("My test file" + ENTER)
        await c.expect("after the sysop has approved")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("No files here yet")             # noch nicht freigegeben
        pending = self.db.pending_files()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["description"], "My test file")
        stored = self.server.storage.path(pending[0])
        self.assertEqual(stored.read_bytes(), text.read_bytes())

        # Doppelter Upload wird abgelehnt
        await c.expect("[Q]uit")
        await self.upload(c, "Y", "again.txt", text)
        await c.expect("already exists")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        c.send("Q")
        await c.expect("Area number")
        c.send(ENTER)
        await c.expect("Files")
        c.send("Q")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")

        # 2. Sysop gibt frei
        c = await self.login("sysop")
        c.send("S")
        await c.expect("Sysop Tools")
        c.send("P")
        await c.expect("hello.txt")
        await c.expect("[A]pprove")
        c.send("A")
        await c.expect("Approved")
        await c.expect("Sysop Tools")
        c.send("Q")
        await c.expect("Main Menu")
        c.send("Q")
        await c.expect("Thanks for calling")
        self.assertEqual(self.db.pending_files(), [])

        # 3. Alice sieht die Datei, liest sie und lädt sie herunter
        c = await self.login("alice")
        await self.open_area(c)
        c.send("V")
        await c.expect("File number")
        c.send("1" + ENTER)
        await c.expect("Second line")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        c.send("D")
        await c.expect("File number(s)")
        c.send("1" + ENTER)
        await c.expect("Transfer protocol")
        c.send("Y")
        await c.expect("Sending 1 file(s)")
        got = await xfer.receive(ClientChannel(c.r, c.w), self.src / "dl", 1 << 20)
        self.assertEqual([n for n, _ in got], ["hello.txt"])
        self.assertEqual(got[0][1].read_bytes(), text.read_bytes())
        await c.expect("Transfer complete")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.get_file(pending[0]["id"])["downloads"], 1)

    async def test_xmodem_binary_zip_and_rejects(self):
        # Binärdatei mit vielen 0xFF/0x0D/0x00-Bytes über Xmodem-1K (Telnet muss IAC/CR sauber maskieren)
        data = os.urandom(3000) + b"\xff" * 700 + b"\r\r\n\x00\x00" + b"END"
        binf = self.src / "blob.bin"
        binf.write_bytes(data)
        c = await self.login("sysop")                  # Sysop-Uploads sind sofort sichtbar
        await self.open_area(c)
        await self.upload(c, "1", "ignored", binf)
        await c.expect("File name")
        c.send("blob.bin" + ENTER)
        await c.expect("Description")
        c.send("Binary" + ENTER)
        await c.expect("is now available")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("blob.bin")
        f = self.db.list_files(1)[0]
        self.assertEqual(self.server.storage.path(f).read_bytes(), data)

        # ZIP mit FILE_ID.DIZ: Beschreibung wird vorgeschlagen und mit Enter übernommen
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("FILE_ID.DIZ", "Cool Tool v1.0\nDoes cool things\n")
            zf.writestr("tool.exe", os.urandom(500))
        good = self.src / "tool.zip"
        good.write_bytes(buf.getvalue())
        await c.expect("[Q]uit")
        await self.upload(c, "Y", "tool.zip", good)
        await c.expect("Description")
        await c.expect("Cool Tool v1.0")                # Vorschlag im Prompt
        c.send(ENTER)
        await c.expect("is now available")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(self.db.list_files(1)[-1]["description"], "Cool Tool v1.0\nDoes cool things")

        # Defektes ZIP wird abgelehnt
        bad = self.src / "bad.zip"
        bad.write_bytes(os.urandom(2000))
        await self.upload(c, "Y", "bad.zip", bad)
        await c.expect("damaged")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.assertEqual(len(self.db.list_files(1)), 2)

    async def test_cancel_and_access(self):
        c = await self.login("alice")
        await self.open_area(c)
        c.send("U")
        await c.expect("Transfer protocol")
        c.send("Q")                                     # Abbruch vor dem Start
        await c.expect("press any key")
        c.send(" ")
        await c.expect("[Q]uit")
        self.db.create_file_area("vip", "VIP", "", upload_level=100)
        c.send("Q")
        await c.expect("Area number")
        c.send("3" + ENTER)
        await c.expect("No files here yet")
        await c.expect("[Q]uit")
        c.send("U")
        await c.expect("not allowed")

    async def test_search_and_new_files(self):
        fid = self.db.add_file(1, "Tetris_Clone.zip", "classic block game", 10, "ab" * 32, self.sysop)
        (self.server.files_dir / str(fid)).write_bytes(b"x" * 10)
        self.assertEqual([r["name"] for r in self.db.search_files("tetris", 10)], ["Tetris_Clone.zip"])
        self.assertEqual(self.db.search_files("100%", 10), [])
        self.assertEqual(self.db.unread_files(self.alice, 10), 1)
        c = await self.login("alice")
        c.send("F")
        await c.expect("Files")
        c.send("S")
        await c.expect("Search for")
        c.send("block" + ENTER)
        await c.expect("Tetris_Clone.zip")
        await c.expect("[Q]uit")
        c.send("Q")
        await c.expect("Files")
        c.send("N")
        await c.expect("Tetris_Clone.zip")
        await c.expect("[Q]uit")
        c.send("Q")
        await c.expect("Files")
        self.assertEqual(self.db.unread_files(self.alice, 10), 0)


if __name__ == "__main__":
    unittest.main()
