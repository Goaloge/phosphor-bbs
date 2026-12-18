"""BinkP (FTS-1026) für den Postaustausch mit FidoNet-Uplinks: Client (Anruf) und Server (Annahme).

Unterstützt: CRAM-MD5 oder Klartext-Passwort, Dateien in beide Richtungen, M_GOT-Bestätigung, Wiederaufnahme (M_GET).
Nicht unterstützt: Kompression (GZ/BZ2), Verschlüsselung - die Verbindung ist
unverschlüsselt, wie bei BinkP üblich (CRAM-MD5 schützt nur das Passwort).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import re
import secrets
import shutil
import ssl
import struct
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

log = logging.getLogger("phosphor.binkp")
M_NUL, M_ADR, M_PWD, M_FIL, M_OK, M_EOB, M_GOT, M_ERR, M_BSY, M_GET, M_SKIP = range(11)
CHUNK = 4096
MAX_FILE = 32 * 1024 * 1024
MAX_SESSION_BYTES = 128 * 1024 * 1024
IDLE_TIMEOUT = 60.0
SESSION_TIMEOUT = 900.0
NAME_OK = re.compile(r"[^A-Za-z0-9._\-]")


class BinkpError(Exception):
    pass


class Result:
    def __init__(self) -> None:
        self.sent: List[Path] = []
        self.received: List[Path] = []
        self.remote = ""


def _safe_name(name: str) -> str:
    base = NAME_OK.sub("_", os.path.basename(name.replace("\\", "/")))[:64].lstrip(".")
    return base or "file"


class Session:
    def __init__(self, reader, writer, mgr, originator: bool, link=None):
        self.r, self.w, self.mgr = reader, writer, mgr
        cfg = getattr(getattr(mgr, "server", None), "config", None)
        self.idle_timeout = float(max(10, min(600, getattr(cfg, "binkp_timeout", IDLE_TIMEOUT))))
        self.session_timeout = float(max(1, min(240, getattr(cfg, "binkp_session_minutes", SESSION_TIMEOUT / 60))) * 60)
        self.originator = originator
        self.link = link                           # Client: bekannt; Server: nach der Anmeldung
        self.challenge = ""
        self.result = Result()
        self.pending: Dict[str, Tuple[Path, int, int]] = {}
        self.remote_eob = self.local_eob = False
        self.remote_eob_evt = asyncio.Event()
        self.tmp_dir: Optional[Path] = None                  # Kopien für FREQ-Antworten (werden nach dem Senden gelöscht)
        self.done = asyncio.Event()
        self.total_in = 0
        self._send_lock = asyncio.Lock()
        self._offsets: Dict[str, int] = {}           # von der Gegenseite per M_GET verlangte Startstellen
        self._resends: List["asyncio.Future"] = []
        self._wanted: Dict[str, Path] = {}           # angeforderte Reste abgebrochener Empfänge
        self._skip_data = False
        self._rx: Optional[Tuple[str, Path, "object", int, int, int]] = None   # Name, Pfad, Datei, erwartet, Zeit, erhalten

    # --- Rahmen ---
    def send_cmd(self, cmd: int, text: str = "") -> None:
        data = bytes([cmd]) + text.encode("utf-8", "replace")[:4000]
        self.w.write(struct.pack(">H", 0x8000 | len(data)) + data)

    def send_data(self, chunk: bytes) -> None:
        self.w.write(struct.pack(">H", len(chunk)) + chunk)

    async def read_frame(self) -> Tuple[bool, bytes]:
        hdr = await asyncio.wait_for(self.r.readexactly(2), self.idle_timeout)
        length = ((hdr[0] & 0x7F) << 8) | hdr[1]
        data = await asyncio.wait_for(self.r.readexactly(length), self.idle_timeout) if length else b""
        return bool(hdr[0] & 0x80), data

    def _nuls(self) -> None:
        cfg = self.mgr.server.config
        for line in ("SYS " + cfg.bbs_name, "ZYZ " + cfg.sysop_name, "LOC Internet", "NDL 115200,TCP,BINKP",
                     "TIME " + time.strftime("%a, %d %b %Y %H:%M:%S %z"), "VER Phosphor/0.1 binkp/1.0"):
            self.send_cmd(M_NUL, line)

    # --- Anmeldung ---
    async def _next_cmd(self) -> Tuple[int, str]:
        while True:
            is_cmd, data = await self.read_frame()
            if not is_cmd:
                raise BinkpError("data before handshake finished")
            if not data:
                continue
            cmd, text = data[0], data[1:].decode("utf-8", "replace")
            if cmd == M_ERR:
                raise BinkpError("remote error: " + text[:100])
            if cmd == M_BSY:
                raise BinkpError("remote busy: " + text[:100])
            return cmd, text

    async def handshake_originator(self) -> None:
        link = self.link
        remote = ""
        while not remote:
            cmd, text = await self._next_cmd()
            if cmd == M_NUL and text.startswith("OPT "):
                m = re.search(r"CRAM-MD5-([0-9a-fA-F]+)", text)
                if m:
                    self.challenge = m.group(1)
            elif cmd == M_ADR:
                remote = text
        from .ftn import Addr
        addrs = []
        for a in remote.split():
            try:
                addrs.append(Addr.parse(a))
            except ValueError:
                pass
        if not any((a.zone, a.net, a.node) == (link.address.zone, link.address.net, link.address.node) for a in addrs):
            raise BinkpError("remote answered as %s, expected %s" % (remote[:60], link.address))
        self.result.remote = remote
        self._nuls()
        self.send_cmd(M_ADR, str(self.mgr.cfg.address))
        pw = link.password or "-"
        if self.challenge and link.password:
            pw = "CRAM-MD5-" + hmac.new(link.password.encode(), bytes.fromhex(self.challenge), hashlib.md5).hexdigest()
        self.send_cmd(M_PWD, pw)
        await self.w.drain()
        while True:
            cmd, text = await self._next_cmd()
            if cmd == M_OK:
                return

    async def handshake_answerer(self, guard_ip: str) -> None:
        from .ftn import Addr
        self.challenge = secrets.token_hex(16)
        self._nuls()
        self.send_cmd(M_NUL, "OPT CRAM-MD5-" + self.challenge)
        self.send_cmd(M_ADR, " ".join(str(m.cfg.address) for m in self.mgr.all()))
        await self.w.drain()
        remote, pw = "", None
        while remote == "" or pw is None:
            cmd, text = await self._next_cmd()
            if cmd == M_ADR:
                remote = text
            elif cmd == M_PWD:
                pw = text
        link, owner = None, self.mgr
        for a in remote.split():
            try:
                owner, link = self.mgr.manager_for(Addr.parse(a))
            except ValueError:
                continue
            if link:
                break
        ok = False
        if link is not None:
            if pw.startswith("CRAM-MD5-"):
                want = hmac.new(link.password.encode(), bytes.fromhex(self.challenge), hashlib.md5).hexdigest()
                ok = bool(link.password) and hmac.compare_digest(pw[9:].lower(), want)
            else:
                ok = hmac.compare_digest(pw.encode(), (link.password or "-").encode())
        if not ok:
            self.mgr.server.guard.fail(guard_ip)
            log.warning("BinkP: Anmeldung von %s als %r abgelehnt", guard_ip, remote[:40])
            self.send_cmd(M_ERR, "Bad password or unknown address")
            await self.w.drain()
            raise BinkpError("authentication failed")
        self.link, self.result.remote = link, remote
        self.mgr = owner                             # ab hier gelten Ordner und Regeln des Netzes dieses Links
        self.send_cmd(M_OK, "secure")
        await self.w.drain()

    # --- Dateiaustausch ---
    def _check_done(self) -> None:
        if not (self.remote_eob and self.local_eob and not self.pending and self._rx is None):
            return
        if self._wanted:                             # angeforderte Reste kommen noch; nicht ewig darauf warten
            asyncio.get_running_loop().call_later(10, self._give_up)
        else:
            self.done.set()

    def _give_up(self) -> None:
        if self._rx is None:
            self.done.set()

    async def _sender(self, files: List[Path]) -> None:
        await self._send_files(files)
        if not self.originator and self.mgr.freq.allowed(self.link):
            # FREQ: erst die Gegenseite ausreden lassen, dann ihre .REQ-Dateien beantworten
            try:
                await asyncio.wait_for(self.remote_eob_evt.wait(), 120)
            except asyncio.TimeoutError:
                pass
            reqs = [p for p in self.result.received if p.suffix.lower() == ".req"]
            if reqs:
                self.tmp_dir = self.mgr.freq.new_tmp()
                await self._send_files(self.mgr.freq.reply(self.link, reqs, self.tmp_dir))
        self.send_cmd(M_EOB)
        await self.w.drain()
        self.local_eob = True
        self._check_done()

    async def _send_files(self, files: List[Path]) -> None:
        for path in files:
            try:
                size, mtime = path.stat().st_size, int(path.stat().st_mtime)
                if size > MAX_FILE:
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            self.pending[path.name] = (path, size, mtime)
            await self._send_one(path.name, data, size, mtime)

    async def _send_one(self, name: str, data: bytes, size: int, mtime: int) -> None:
        async with self._send_lock:
            start = self._offsets.pop(name, 0)
            while True:
                self.send_cmd(M_FIL, "%s %d %d %d" % (name, size, mtime, start))
                for i in range(start, size, CHUNK):
                    if name in self._offsets:
                        break
                    self.send_data(data[i:i + CHUNK])
                    await self.w.drain()
                await self.w.drain()
                if name not in self._offsets:
                    return
                start = self._offsets.pop(name)

    def _get(self, text: str) -> None:
        parts = text.split()
        if len(parts) < 4 or parts[0] not in self.pending or not parts[3].isdigit():
            return
        path, size, mtime = self.pending[parts[0]]
        if not 0 <= int(parts[3]) < size:
            return
        self._offsets[parts[0]] = int(parts[3])
        if not self._send_lock.locked():             # schon fertig gesendet: ab der Stelle noch einmal
            self._resends.append(asyncio.ensure_future(self._send_one(parts[0], path.read_bytes(), size, mtime)))

    def _partial(self, name: str, size: int, mtime: int) -> Path:
        who = NAME_OK.sub("_", str(self.link.address)) if self.link else "x"
        return self.mgr.inbound / ".partial" / ("%s-%d-%d-%s" % (who, size, mtime, _safe_name(name)))

    def _finish_rx(self) -> None:
        name, path, fh, size, mtime, _ = self._rx
        fh.close()
        final = path.with_suffix("")                   # .part entfernen
        os.replace(path, final)
        os.utime(final, (mtime, mtime))
        self.result.received.append(final)
        self.send_cmd(M_GOT, "%s %d %d" % (name, size, mtime))
        self._rx = None
        self._check_done()                           # fortgesetzte Dateien kommen erst nach M_EOB

    async def _reader(self) -> None:
        while not self.done.is_set():
            is_cmd, data = await self.read_frame()
            if not is_cmd:
                if self._rx is None and self._skip_data:     # Reste der Übertragung ab 0, die wir abgelehnt haben
                    continue
                if self._rx is None:
                    raise BinkpError("unexpected data frame")
                name, path, fh, size, mtime, got = self._rx
                got += len(data)
                self.total_in += len(data)
                if got > size or self.total_in > MAX_SESSION_BYTES:
                    raise BinkpError("too much data for %s" % name)
                fh.write(data)
                self._rx = (name, path, fh, size, mtime, got)
                if got == size:
                    self._finish_rx()
                continue
            if not data:
                continue
            cmd, text = data[0], data[1:].decode("utf-8", "replace")
            if cmd == M_FIL:
                if self._rx is not None:
                    raise BinkpError("new file while receiving")
                parts = text.split()
                if len(parts) < 3 or not parts[1].isdigit() or not parts[2].lstrip("-").isdigit():
                    raise BinkpError("bad M_FIL")
                name, size, mtime = parts[0], int(parts[1]), max(0, int(parts[2]))
                offset = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
                if size > MAX_FILE:
                    self.send_cmd(M_SKIP, "%s %d %d" % (name, size, mtime))
                    continue
                self._skip_data = False
                partial = self._partial(name, size, mtime)
                have = partial.stat().st_size if partial.is_file() else 0
                if offset == 0 and 0 < have < size and name not in self._wanted:
                    self._wanted[name] = partial
                    self._skip_data = True
                    self.send_cmd(M_GET, "%s %d %d %d" % (name, size, mtime, have))
                    continue
                if offset != 0 and offset != have:
                    self._skip_data = True
                    self.send_cmd(M_GET, "%s %d %d 0" % (name, size, mtime))
                    continue
                safe = _safe_name(name)
                target = self.mgr.inbound / safe
                if target.exists() or (self.mgr.inbound / (safe + ".part")).exists():
                    target = self.mgr.inbound / ("%d_%s" % (int(time.time() * 1000) % 10 ** 9, safe))
                part = Path(str(target) + ".part")
                if offset:
                    os.replace(partial, part)
                    self._wanted.pop(name, None)
                fh = open(part, "ab" if offset else "wb")
                self._rx = (name, part, fh, size, mtime, offset)
                if size == 0:
                    self._finish_rx()
            elif cmd == M_EOB:
                self.remote_eob = True
                self.remote_eob_evt.set()
            elif cmd == M_GOT:
                self.pending_ack(text, True)
            elif cmd == M_SKIP:
                self.pending_ack(text, False)
            elif cmd in (M_ERR, M_BSY):
                raise BinkpError("remote: " + text[:100])
            elif cmd == M_GET:
                self._get(text)
            # M_NUL, M_ADR, M_OK und Unbekanntes: ignorieren
            self._check_done()

    def pending_ack(self, text: str, delivered: bool) -> None:
        name = text.split(" ", 1)[0]
        item = self.pending.pop(name, None)
        if item and delivered:
            self.result.sent.append(item[0])

    async def transfer(self, outgoing: List[Path]) -> None:
        reader = asyncio.ensure_future(self._reader())
        sender = asyncio.ensure_future(self._sender(outgoing))
        waiter = asyncio.ensure_future(self.done.wait())
        try:
            await asyncio.wait_for(asyncio.wait({reader, sender, waiter}, return_when=asyncio.FIRST_COMPLETED), self.session_timeout)
            while not self.done.is_set():
                # Reader oder Sender ist vorzeitig fertig: Fehler weitergeben, sonst auf done warten
                for t in (reader, sender):
                    if t.done() and t.exception():
                        raise t.exception()
                if reader.done():
                    raise BinkpError("connection ended before both sides finished")
                await asyncio.wait({reader, sender, waiter}, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            await asyncio.sleep(0.2)                    # der Gegenseite Zeit für die letzten Rahmen geben
        finally:
            tasks = [reader, sender, waiter] + self._resends
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for p in self._wanted.values():                 # Gegenseite kann nicht fortsetzen: nächstes Mal ganz neu
                p.unlink(missing_ok=True)
            if self.tmp_dir is not None:
                shutil.rmtree(self.tmp_dir, ignore_errors=True)
            if self._rx is not None:
                name, part, fh, size, mtime, got = self._rx
                fh.close()
                try:                                        # angefangene Datei für die Wiederaufnahme aufheben
                    keep = self._partial(name, size, mtime)
                    keep.parent.mkdir(exist_ok=True)
                    for old in keep.parent.iterdir():
                        if old.stat().st_mtime < time.time() - 7 * 86400:
                            old.unlink()
                    os.replace(part, keep)
                except OSError:
                    pass


def fingerprint(der: bytes) -> str:
    return hashlib.sha256(der).hexdigest()


async def _connect(endpoint, link):
    """Verbinden, bei `link.tls` verschlüsselt. Geprüft wird, bevor etwas (auch das Passwort) gesendet wird."""
    if not link.tls:
        return await asyncio.wait_for(asyncio.open_connection(*endpoint), 30.0)
    want = re.sub(r"[^0-9a-f]", "", link.tls_fingerprint.lower())
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if link.tls_fingerprint:                      # selbst erzeugte Zertifikate: genau dieses eine zulassen
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    r, w = await asyncio.wait_for(asyncio.open_connection(*endpoint, ssl=ctx), 30.0)
    if link.tls_fingerprint:
        got = fingerprint(w.get_extra_info("ssl_object").getpeercert(binary_form=True))
        if not hmac.compare_digest(got, want):
            w.close()
            raise BinkpError("certificate fingerprint does not match (got %s)" % got)
    return r, w


async def call(mgr, link) -> Result:
    """Uplink anrufen: Anmeldung, ausgehende Dateien senden, eingehende empfangen."""
    endpoint = mgr.endpoint(link)
    if endpoint is None:
        raise ConnectionError("no host known for %s" % link.name)
    r, w = await _connect(endpoint, link)
    s = Session(r, w, mgr, True, link)
    try:
        await asyncio.wait_for(s.handshake_originator(), 60.0)
        await s.transfer(mgr.outbound_files(link))
    finally:
        w.close()
        for p in s.result.sent:
            p.unlink(missing_ok=True)
    return s.result


def _handler(mgr):
    sem = mgr.__dict__.setdefault("_binkp_sem", asyncio.Semaphore(3))     # gilt für beide Ports zusammen

    async def handle(r, w):
        peer = w.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        guard = mgr.server.guard
        s = Session(r, w, mgr, False)
        try:
            if guard.banned_now(ip) or sem.locked():
                s.send_cmd(M_BSY, "Try again later")
                await w.drain()
                return
            async with sem:
                await asyncio.wait_for(s.handshake_answerer(ip), 60.0)
                try:
                    await s.transfer(s.mgr.outbound_files(s.link, held=True))
                finally:
                    for p in s.result.sent:
                        p.unlink(missing_ok=True)
                if s.result.received:
                    log.info("BinkP: %d Datei(en) von %s empfangen", len(s.result.received), s.link.address)
                    await s.mgr.toss()
        except (BinkpError, asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError) as exc:
            log.info("BinkP-Sitzung mit %s beendet: %s", ip, exc or type(exc).__name__)
        except Exception:
            log.exception("BinkP-Sitzung mit %s", ip)
        finally:
            w.close()

    return handle


async def start_server(mgr):
    server = await asyncio.start_server(_handler(mgr), mgr.cfg.binkp_host, mgr.cfg.binkp_port)
    log.info("BinkP lauscht auf %s:%d", mgr.cfg.binkp_host, server.sockets[0].getsockname()[1])
    return server


async def start_tls_server(mgr):
    """BinkP über TLS auf eigenem Port, mit dem Zertifikat der BBS. None, wenn es fehlt."""
    cfg = mgr.server.config
    cert, key = mgr.server._path(cfg.tls_cert), mgr.server._path(cfg.tls_key)
    if not (cert.exists() and key.exists()):
        log.error("binkp_tls_port gesetzt, aber Zertifikat fehlt (%s). Erzeugen mit: python -m phosphor cert", cert)
        return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert), str(key))
    server = await asyncio.start_server(_handler(mgr), mgr.cfg.binkp_host, mgr.cfg.binkp_tls_port, ssl=ctx)
    pem = cert.read_text(encoding="ascii", errors="replace")
    first = pem[pem.index("-----BEGIN CERTIFICATE-----"):pem.index("-----END CERTIFICATE-----") + 25]
    log.info("BinkP über TLS auf %s:%d, Fingerabdruck %s", mgr.cfg.binkp_host,
             server.sockets[0].getsockname()[1], fingerprint(ssl.PEM_cert_to_DER_cert(first)))
    return server
