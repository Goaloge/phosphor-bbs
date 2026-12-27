"""FTP-Server für die Dateibereiche (und QWK-Pakete).

`/<bereich>/<datei>` zum Laden und Hochladen, `/qwk/<ID>.QWK` und `/qwk/<ID>.REP` für die Offline-Post.
Es gelten dieselben Regeln wie am Telefon: Sichtbarkeit, Download-/Upload-Rechte, Tageslimit, Ratio, Virenscan,
Dubletten, Freigabe. Nur passiver Modus; die Datenverbindung muss von derselben Adresse kommen. Umbenennen und
Löschen gibt es nicht. Anmeldung nur über TLS (implizites FTPS) oder von dieser Maschine aus.
"""
from __future__ import annotations

import asyncio
import logging
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import access, files, qwk, qwknet
from .lineserver import IDLE, LineServer, read_line
from .storage import StorageError
from .terminal import esc

log = logging.getLogger("phosphor.ftp")
CHUNK = 65536
QWK_DIR = "qwk"


class FtpServer(LineServer):
    name = "FTP"
    busy = b"421 Try again later\r\n"

    async def session(self, reader, writer, ip: str) -> None:
        conn = _Conn(self, reader, writer, ip)
        try:
            await conn.run()
        finally:
            conn.drop_data()


class _Conn:
    def __init__(self, srv: FtpServer, reader, writer, ip: str):
        self.srv, self.r, self.w, self.ip = srv, reader, writer, ip
        self.bbs, self.db, self.cfg = srv.bbs, srv.bbs.db, srv.cfg
        self.user: Optional[Dict[str, Any]] = None
        self.name = ""
        self.cwd = ""                               # "" = Wurzel, sonst Bereichskürzel oder "qwk"
        self.data_server = None
        self.data: Optional[asyncio.Future] = None

    def out(self, line: str) -> None:
        self.w.write((line + "\r\n").encode("utf-8", "replace"))

    # --- virtuelle Verzeichnisse ---
    def areas(self) -> Dict[str, Dict[str, Any]]:
        return {a["tag"].lower(): a for a in self.db.file_areas(self.user["level"], self.user["id"])
                if a["tag"].lower() != QWK_DIR}

    def resolve(self, arg: str) -> Tuple[str, str]:
        """Pfad -> (Verzeichnis, Dateiname). Alles andere als zwei Ebenen ist unbekannt (ValueError)."""
        path = arg.strip()
        parts = [] if path.startswith("/") else ([self.cwd] if self.cwd else [])
        for p in path.split("/"):
            if p in ("", "."):
                continue
            if p == "..":
                parts = parts[:-1]
            else:
                parts.append(p)
        if not parts:
            return "", ""
        first = parts[0].lower()
        if len(parts) > 2 or (first != QWK_DIR and first not in self.areas()):
            raise ValueError("unknown path")
        return first, parts[1] if len(parts) > 1 else ""

    def listing(self, folder: str) -> List[Tuple[str, bool, int, int]]:
        """(Name, ist Verzeichnis, Größe, Zeit)."""
        if not folder:
            return [(tag, True, 0, 0) for tag in sorted(self.areas())] + [(QWK_DIR, True, 0, 0)]
        if folder == QWK_DIR:
            return [(qwk.bbs_id(self.cfg) + ".QWK", False, 0, int(time.time()))]
        out, seen = [], set()
        for f in self.db.list_files(self.areas()[folder]["id"]):
            if f["name"].lower() not in seen and self.bbs.storage.available(f):
                seen.add(f["name"].lower())
                out.append((f["name"], False, f["size"], f["uploaded"]))
        return out

    def find(self, folder: str, name: str) -> Optional[Dict[str, Any]]:
        area = self.areas().get(folder)
        if not area:
            return None
        rows = self.db.list_files(area["id"])
        return next((f for f in rows if f["name"] == name), None) or \
            next((f for f in rows if f["name"].lower() == name.lower()), None)

    # --- Datenverbindung ---
    def drop_data(self) -> None:
        if self.data_server:
            self.data_server.close()
            self.data_server = None
        if self.data and self.data.done() and not self.data.cancelled():
            self.data.result()[1].close()
        self.data = None

    async def passive(self, extended: bool) -> None:
        self.drop_data()
        got: asyncio.Future = asyncio.get_running_loop().create_future()

        def accept(reader, writer) -> None:
            peer = writer.get_extra_info("peername")
            if got.done() or not peer or peer[0] != self.ip:           # nur der angemeldete Rechner
                writer.close()
            else:
                got.set_result((reader, writer))

        host = self.w.get_extra_info("sockname")[0]
        lo, hi = self.cfg.ftp_pasv_min, self.cfg.ftp_pasv_max
        ports = range(lo, hi + 1) if 0 < lo <= hi else [0]
        for port in ports:
            try:
                self.data_server = await asyncio.start_server(accept, host, port, ssl=self.srv.ssl)
                break
            except OSError:
                continue
        if not self.data_server:
            return self.out("425 No free data port")
        self.data = got
        port = self.data_server.sockets[0].getsockname()[1]
        if extended:
            self.out("229 Entering Extended Passive Mode (|||%d|)" % port)
        elif "." in host:
            self.out("227 Entering Passive Mode (%s,%d,%d)" % (host.replace(".", ","), port >> 8, port & 255))
        else:
            self.out("425 Use EPSV")

    async def open_data(self):
        if not self.data:
            self.out("425 Use PASV first")
            return None
        self.out("150 Opening data connection")
        await self.w.drain()
        try:
            return await asyncio.wait_for(asyncio.shield(self.data), 30)
        except asyncio.TimeoutError:
            self.out("425 No data connection")
            self.drop_data()
            return None

    async def send_bytes(self, chunks) -> bool:
        pair = await self.open_data()
        if not pair:
            return False
        writer = pair[1]
        try:
            for chunk in chunks:
                writer.write(chunk)
                await asyncio.wait_for(writer.drain(), IDLE)
            writer.close()
            await writer.wait_closed()
        except (ConnectionError, OSError, asyncio.TimeoutError):
            self.out("426 Transfer aborted")
            return False
        finally:
            self.drop_data()
        return True

    async def receive(self, path: Path, limit: int) -> bool:
        pair = await self.open_data()
        if not pair:
            return False
        size = 0
        try:
            with path.open("wb") as fh:
                while True:
                    chunk = await asyncio.wait_for(pair[0].read(CHUNK), IDLE)
                    if not chunk:
                        return True
                    size += len(chunk)
                    if size > limit:
                        self.out("552 File too large")
                        return False
                    fh.write(chunk)
        finally:
            self.drop_data()

    # --- Befehle ---
    async def run(self) -> None:
        self.out("220 %s FTP ready" % "".join(c for c in self.cfg.bbs_name if c.isprintable()))
        while True:
            await self.w.drain()
            text = await read_line(self.r)
            if text is None:
                return
            cmd, _, arg = text.partition(" ")
            cmd = cmd.upper()
            if cmd == "QUIT":
                self.out("221 Goodbye")
                return await self.w.drain()
            if cmd in ("USER", "PASS"):
                await self.sign_in(cmd, arg)
            elif cmd == "FEAT":
                self.out("211-Features:\r\n EPSV\r\n SIZE\r\n UTF8\r\n211 End")
            elif cmd in ("SYST", "NOOP", "OPTS", "TYPE", "MODE", "STRU", "PBSZ", "PROT"):
                self.out("215 UNIX Type: L8" if cmd == "SYST" else "200 OK")
            elif self.user is None:
                self.out("530 Log in first")
            else:
                user = self.db.get_user(self.user["id"]) if self.user["id"] else self.user   # Sperre und Stufe gelten sofort
                if not self.user["id"] and (cmd == "STOR" or not self.cfg.ftp_anonymous):
                    self.out("550 Permission denied")
                    continue
                if not user or user["locked"]:
                    self.out("530 Account locked")
                    return await self.w.drain()
                self.user = user
                try:
                    await self.command(cmd, arg)
                except ValueError:
                    self.out("550 No such file or directory")

    async def sign_in(self, cmd: str, arg: str) -> None:
        anon_name = arg.strip() if cmd == "USER" else self.name
        if not self.srv.secure(self.ip) and not (self.cfg.ftp_anonymous and anon_name.lower() in ("anonymous", "ftp")):
            return self.out("530 Encryption required: use FTPS or connect locally")
        anonymous = self.cfg.ftp_anonymous and (arg.strip().lower() in ("anonymous", "ftp") if cmd == "USER"
                                                else self.name.lower() in ("anonymous", "ftp"))
        if anonymous:                                    # kein Geheimnis im Spiel, deshalb auch ohne TLS
            if cmd == "USER":
                self.name, self.user = arg.strip(), None
                return self.out("331 Send anything as password")
            self.name = ""
            self.user = {"id": 0, "handle": "anonymous", "level": 0, "locked": 0}
            return self.out("230 Anonymous login, download only")
        if cmd == "USER":
            self.name, self.user = arg.strip(), None
            return self.out("331 Password required")
        name, self.name = self.name, ""
        self.user = await self.srv.login(name, arg, self.ip) if name else None
        self.out("230 Logged in" if self.user else "530 Login incorrect")

    async def command(self, cmd: str, arg: str) -> None:
        if cmd in ("PWD", "XPWD"):
            self.out('257 "/%s"' % self.cwd)
        elif cmd in ("CWD", "CDUP", "XCWD"):
            folder, name = self.resolve(".." if cmd == "CDUP" else arg)
            if name:
                raise ValueError("not a directory")
            self.cwd = folder
            self.out("250 OK")
        elif cmd in ("PASV", "EPSV"):
            await self.passive(cmd == "EPSV")
        elif cmd in ("LIST", "NLST", "MLSD"):
            if cmd == "MLSD":
                return self.out("502 Use LIST")
            words = [w for w in arg.split() if not w.startswith("-")]
            folder, only = self.resolve(" ".join(words) or ".")
            rows = [r for r in self.listing(folder) if not only or r[0] == only]
            if cmd == "NLST":
                lines = [r[0] for r in rows]
            else:
                lines = ["%s 1 bbs bbs %12d %s %s" % ("drwxr-xr-x" if d else "-rw-r--r--", size,
                         time.strftime("%b %d  %Y", time.localtime(t)), n) for n, d, size, t in rows]
            if await self.send_bytes([("".join(l + "\r\n" for l in lines)).encode("utf-8", "replace")]):
                self.out("226 Done")
        elif cmd == "SIZE":
            folder, name = self.resolve(arg)
            f = self.find(folder, name)
            self.out("213 %d" % f["size"] if f and self.bbs.storage.available(f) else "550 No such file")
        elif cmd == "RETR":
            await self.retrieve(*self.resolve(arg))
        elif cmd == "STOR":
            await self.store(*self.resolve(arg))
        else:
            self.out("502 Not supported")

    async def retrieve(self, folder: str, name: str) -> None:
        cfg, db, user = self.cfg, self.db, self.user
        if folder == QWK_DIR:
            if name.upper() != qwk.bbs_id(cfg) + ".QWK":
                return self.out("550 No such file")
            data, count, pointers = qwknet.hub_packet(db, cfg, user)
            if data is None:
                return self.out("550 No new messages")
            if await self.send_bytes([data]):
                qwk.commit_pointers(db, user["id"], pointers)
                self.bbs.audit("%s downloaded QWK packet via FTP (%d messages)" % (user["handle"], count))
                self.out("226 Done")
            return
        f = self.find(folder, name)
        if not f or not self.bbs.storage.available(f):
            return self.out("550 No such file")
        if user["level"] < f["download_level"] or not db.acs_ok(f.get("download_acs", ""), user["id"], user["level"]):
            return self.out("550 Permission denied")
        if not user["id"]:                                # anonym: kein Konto, also kein Limit und keine Ratio
            with self.bbs.storage.path(f).open("rb") as fh:
                if not await self.send_bytes(iter(lambda: fh.read(CHUNK), b"")):
                    return
            db.count_download(f["id"])
            return self.out("226 Done")
        left = self.bbs.download_remaining(user)
        if left is not None and f["size"] > left:
            return self.out("550 Daily download limit reached")
        cost = access.download_cost(cfg, db, user, [f])
        if cost and cost > access.balance(cfg, db, user["id"]):
            return self.out("550 Not enough upload credit")
        with self.bbs.storage.path(f).open("rb") as fh:
            if not await self.send_bytes(iter(lambda: fh.read(CHUNK), b"")):
                return
        db.count_download(f["id"])
        db.add_usage(user["id"], time.strftime("%Y-%m-%d"), dl_bytes=f["size"])
        access.charge_download(cfg, db, db.get_user(user["id"]), [f])
        self.out("226 Done")

    async def store(self, folder: str, name: str) -> None:
        cfg, db, user = self.cfg, self.db, self.user
        if not name:
            return self.out("553 File name required")
        with tempfile.TemporaryDirectory(dir=str(self.bbs.tmp_dir)) as tmp:
            path = Path(tmp) / "upload"
            if folder == QWK_DIR:
                if name.upper() != qwk.bbs_id(cfg) + ".REP":
                    return self.out("553 Only %s.REP" % qwk.bbs_id(cfg))
                if not await self.receive(path, qwk.MAX_REP_BYTES):
                    return
                try:
                    done, problems = qwknet.hub_import(db, cfg, user, path.read_bytes())
                except qwk.RepError as exc:
                    return self.out("550 Bad REP packet: %s" % exc)
                self.bbs.audit("%s uploaded QWK reply via FTP (%d messages, %d rejected)" % (user["handle"], done, len(problems)))
                return self.out("226 %d imported, %d rejected" % (done, len(problems)))
            area = self.areas().get(folder)
            if not area:
                return self.out("553 Choose a file area")
            if user["level"] < area["upload_level"] or not db.acs_ok(area.get("upload_acs", ""), user["id"], user["level"]):
                return self.out("550 Permission denied")
            room = files.upload_limit(cfg, path.parent, self.bbs.storage.area_dir(area))
            if not room:
                return self.out("452 Not enough free disk space")
            if not await self.receive(path, room):
                return
            why = await self.add_upload(area, files.safe_name(name), path)
            self.out("550 " + why if why else "226 Upload stored")

    async def add_upload(self, area: Dict[str, Any], name: str, path: Path) -> str:
        """Wie ein Upload am Telefon; liefert "" oder den Ablehnungsgrund."""
        cfg, db, user = self.cfg, self.db, self.user
        size = path.stat().st_size
        if size == 0:
            return "Empty file"
        sha = await asyncio.get_running_loop().run_in_executor(None, files._sha256, path)
        if db.find_file_by_hash(sha):
            return "Duplicate file"
        ok, _why, description = await files.verify_upload(self, name, path)
        if not ok:
            return "Rejected by the upload check"
        status = "pending" if cfg.upload_approval and user["level"] < 200 else "ok"
        fid = db.add_file(area["id"], name, description[:2000], size, sha, user["id"], status)
        try:
            self.bbs.storage.place(fid, path, area["id"], name)
        except (OSError, StorageError) as exc:
            db.delete_file(fid)
            log.error("Upload %s konnte nicht gespeichert werden: %s", name, exc)
            return "Could not store the file"
        if status == "ok":
            access.award_upload(cfg, db, user["id"], size)
        log.info("Upload per FTP: %s (%d Bytes) von %s, Status %s", name, size, user["handle"], status)
        await self.bbs.plugins.emit("file_uploaded", session=self, file_id=fid, name=name, status=status)
        return ""

    @property
    def server(self):                                # files.verify_upload und Plugins erwarten `session.server`
        return self.bbs
