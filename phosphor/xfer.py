"""Dateiübertragung: Xmodem-CRC, Xmodem-1K, Ymodem-Batch (eingebaut) und Zmodem (extern, lrzsz).

Alle Protokolle laufen über einen `Channel` mit drei Methoden:
    read(n, timeout) -> bytes | None     genau n Bytes oder None bei Zeitüberschreitung
    write(data)                          Bytes senden
    purge()                              Eingangspuffer leeren
"""
from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from .telnet import Disconnected, TelnetStream

SOH, STX, EOT, ACK, NAK, CAN, CRC_REQ = 0x01, 0x02, 0x04, 0x06, 0x15, 0x18, 0x43
PAD = 0x1A


class TransferError(Exception):
    pass


# --- Kanäle -------------------------------------------------------------
class TelnetChannel:
    """Rohdaten über die Telnet-Verbindung (IAC-Maskierung, Binary-Option)."""

    def __init__(self, stream: TelnetStream):
        self.stream = stream

    async def read(self, n: int, timeout: float) -> Optional[bytes]:
        return await self.stream.read_raw(n, timeout)

    async def read_some(self, maxn: int, timeout: float) -> bytes:
        return await self.stream.read_raw_some(maxn, timeout)

    async def write(self, data: bytes) -> None:
        await self.stream.write_raw(data)

    async def purge(self) -> None:
        await self.stream.purge_raw()


class StreamChannel:
    """Kanal über einen gewöhnlichen asyncio-Stream (ohne Telnet, z. B. für Tests)."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.r, self.w, self._acc = reader, writer, bytearray()

    async def _fill(self, n: int) -> None:
        while len(self._acc) < n:
            chunk = await self.r.read(n - len(self._acc))
            if not chunk:
                raise Disconnected()
            self._acc += chunk

    async def read(self, n: int, timeout: float) -> Optional[bytes]:
        try:
            await asyncio.wait_for(self._fill(n), timeout)
        except asyncio.TimeoutError:
            return None
        out = bytes(self._acc[:n])
        del self._acc[:n]
        return out

    async def read_some(self, maxn: int, timeout: float) -> bytes:
        if not self._acc:
            try:
                chunk = await asyncio.wait_for(self.r.read(maxn), timeout)
            except asyncio.TimeoutError:
                return b""
            if not chunk:
                raise Disconnected()
            self._acc += chunk
        out = bytes(self._acc[:maxn])
        del self._acc[:maxn]
        return out

    async def write(self, data: bytes) -> None:
        self.w.write(data)
        await self.w.drain()

    async def purge(self) -> None:
        self._acc.clear()
        while True:
            try:
                if not await asyncio.wait_for(self.r.read(4096), 0.15):
                    return
            except asyncio.TimeoutError:
                return


# --- Hilfen ---------------------------------------------------------------
def _make_crc_table() -> List[int]:
    table = []
    for i in range(256):
        crc = i << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
        table.append(crc & 0xFFFF)
    return table


_CRC = _make_crc_table()


def crc16(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC[((crc >> 8) ^ b) & 0xFF]
    return crc


def _block(seq: int, payload: bytes, size: int, crc: bool = True) -> bytes:
    payload = payload.ljust(size, b"\0" if seq == 0 else bytes([PAD]))   # Ymodem-Header mit NUL auffüllen
    out = bytes([SOH if size == 128 else STX, seq & 0xFF, 255 - (seq & 0xFF)]) + payload
    if crc:
        return out + crc16(payload).to_bytes(2, "big")
    return out + bytes([sum(payload) & 0xFF])


async def _cancel(ch) -> None:
    try:
        await ch.write(bytes([CAN] * 5) + b"\x08" * 5)
    except Exception:
        pass


# --- Senden ---------------------------------------------------------------
STREAM_REQ = ord("G")        # Ymodem-G: ohne Bestätigung je Block (nur über fehlerfreie Leitungen wie TCP)


async def _wait_start(ch, timeout: float = 60.0, accept=(CRC_REQ, NAK)) -> int:
    """Wartet auf 'C' (CRC) oder NAK (Prüfsumme) des Empfängers."""
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        r = await ch.read(1, min(5.0, max(0.1, end - loop.time())))
        if r is None:
            continue
        if r[0] in accept:
            return r[0]
        if r[0] == CAN:
            raise TransferError("cancelled by receiver")
    raise TransferError("receiver did not start")


async def _send_block(ch, block: bytes, tries: int = 10) -> None:
    for _ in range(tries):
        await ch.write(block)
        r = await ch.read(1, 10.0)
        if r is None or r[0] == NAK:
            continue
        if r[0] == ACK:
            return
        if r[0] == CAN:
            raise TransferError("cancelled by receiver")
    raise TransferError("too many retries")


async def _send_eot(ch) -> None:
    for _ in range(10):
        await ch.write(bytes([EOT]))
        r = await ch.read(1, 10.0)
        if r and r[0] == ACK:
            return
    raise TransferError("no ACK for EOT")


async def _send_data(ch, path: Path, crc: bool, use_1k: bool,
                     progress: Optional[Callable[[int], None]] = None) -> None:
    seq, sent = 1, 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 if use_1k else 128)
            if not chunk:
                break
            size = 1024 if use_1k and len(chunk) > 128 else 128
            await _send_block(ch, _block(seq, chunk, size, crc))
            seq += 1
            sent += len(chunk)
            if progress:
                progress(sent)
    await _send_eot(ch)


async def send_xmodem(ch, path: Path, use_1k: bool = False) -> None:
    mode = await _wait_start(ch)
    crc = mode == CRC_REQ
    await _send_data(ch, Path(path), crc, use_1k and crc)


async def _stream_data(ch, path: Path) -> None:
    """Ymodem-G: alle Blöcke am Stück; nur ein Abbruch (CAN) des Empfängers hält an."""
    seq = 1
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024)
            if not chunk:
                break
            await ch.write(_block(seq, chunk, 1024 if len(chunk) > 128 else 128))
            seq += 1
            if seq % 16 == 0:
                r = await ch.read(1, 0.001)
                if r and r[0] == CAN:
                    raise TransferError("cancelled by receiver")
    await _send_eot(ch)


async def send_ymodem(ch, files: List[Tuple[str, Path]]) -> None:
    starts = (CRC_REQ, NAK, STREAM_REQ)
    for name, path in files:
        path = Path(path)
        mode = await _wait_start(ch, accept=starts)
        header = name.encode("utf-8", "replace")[:100] + b"\0" + str(path.stat().st_size).encode()
        block = _block(0, header, 128 if len(header) < 128 else 1024)
        if mode == STREAM_REQ:
            await ch.write(block)
            await _wait_start(ch, 15.0, (STREAM_REQ,))
            await _stream_data(ch, path)
        else:
            await _send_block(ch, block)
            await _wait_start(ch, 15.0)                  # 'C' für die Daten
            await _send_data(ch, path, True, True)
    if await _wait_start(ch, accept=starts) == STREAM_REQ:
        await ch.write(_block(0, b"", 128))              # leerer Header = Ende des Stapels
    else:
        await _send_block(ch, _block(0, b"", 128))


# --- Empfangen ------------------------------------------------------------
async def _read_block(ch, timeout: float):
    """Liest einen Block. Rückgabe: ('block', seq, data) | ('eot',) | ('can',) | ('bad',) | ('timeout',)"""
    head = await ch.read(1, timeout)
    if head is None:
        return ("timeout",)
    h = head[0]
    if h == EOT:
        return ("eot",)
    if h == CAN:
        return ("can",)
    if h not in (SOH, STX):
        return ("bad",)
    size = 128 if h == SOH else 1024
    rest = await ch.read(2 + size + 2, 5.0)
    if rest is None:
        return ("bad",)
    seq, inv, data, crc = rest[0], rest[1], rest[2:2 + size], int.from_bytes(rest[-2:], "big")
    if seq != 255 - inv or crc != crc16(data):
        return ("bad",)
    return ("block", seq, data)


async def _recv_data(ch, first, max_size: int) -> bytes:
    """Empfängt Datenblöcke ab Nr. 1 bis EOT. `first` ist ein evtl. schon gelesener Block 1."""
    out, expected, errors, pending = bytearray(), 1, 0, first
    while True:
        blk = pending or await _read_block(ch, 10.0)
        pending = None
        kind = blk[0]
        if kind == "block":
            if blk[1] == expected & 0xFF:
                out += blk[2]
                expected += 1
                if len(out) > max_size:
                    await _cancel(ch)
                    raise TransferError("file too large")
                await ch.write(bytes([ACK]))
                errors = 0
            elif blk[1] == (expected - 1) & 0xFF:        # doppelter Block: nur bestätigen
                await ch.write(bytes([ACK]))
            else:
                await _cancel(ch)
                raise TransferError("block sequence error")
        elif kind == "eot":
            await ch.write(bytes([NAK]))                 # Ymodem-üblich: zweites EOT abwarten
            second = await ch.read(1, 10.0)
            if second is not None and second[0] not in (EOT,):
                await ch.purge()
            await ch.write(bytes([ACK]))
            return bytes(out)
        elif kind == "can":
            raise TransferError("cancelled by sender")
        else:
            errors += 1
            if errors > 10:
                await _cancel(ch)
                raise TransferError("too many errors")
            await ch.purge()
            await ch.write(bytes([NAK]))


async def receive(ch, dest: Path, max_size: int) -> List[Tuple[Optional[str], Path]]:
    """Empfängt per Ymodem-Batch oder Xmodem(-CRC/1K). Gibt [(Name oder None, Datei)] zurück.

    Bei Xmodem ist der Name unbekannt (None); Ymodem liefert den Namen des Absenders.
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    results: List[Tuple[Optional[str], Path]] = []
    blk = None
    for _ in range(12):                                   # 'C' senden, bis der Absender beginnt
        await ch.write(bytes([CRC_REQ]))
        blk = await _read_block(ch, 5.0)
        if blk[0] != "timeout":
            break
    else:
        raise TransferError("sender did not start")
    n = 0
    while True:
        if blk[0] == "can":
            raise TransferError("cancelled by sender")
        if blk[0] == "bad":
            await ch.purge()
            await ch.write(bytes([NAK]))
            blk = await _read_block(ch, 10.0)
            continue
        if blk[0] != "block":
            raise TransferError("unexpected data")
        if blk[1] == 1 and not results:                   # Xmodem: ein einzelner Datenstrom
            data = (await _recv_data(ch, blk, max_size)).rstrip(bytes([PAD]))
            path = dest / ("upload_%d" % n)
            path.write_bytes(data)
            return [(None, path)]
        if blk[1] != 0:
            raise TransferError("unexpected block %d" % blk[1])
        name_raw, _, rest = blk[2].partition(b"\0")
        if not name_raw:                                  # leerer Header: Stapel zu Ende
            await ch.write(bytes([ACK]))
            return results
        size_field = rest.split(b" ")[0].split(b"\0")[0]
        size = int(size_field) if size_field.isdigit() else None
        if size is not None and size > max_size:
            await _cancel(ch)
            raise TransferError("file too large")
        await ch.write(bytes([ACK]))
        await ch.write(bytes([CRC_REQ]))
        data = await _recv_data(ch, None, max_size)
        if size is not None:
            data = data[:size]
        path = dest / ("upload_%d" % n)
        path.write_bytes(data)
        results.append((name_raw.decode("utf-8", "replace"), path))
        n += 1
        await ch.write(bytes([CRC_REQ]))                  # Header der nächsten Datei anfordern
        blk = await _read_block(ch, 10.0)
        while blk[0] in ("bad", "timeout"):
            if blk[0] == "timeout":
                await ch.write(bytes([CRC_REQ]))
            else:
                await ch.purge()
                await ch.write(bytes([NAK]))
            blk = await _read_block(ch, 10.0)


# --- Zmodem über lrzsz -------------------------------------------------------
def find_zmodem() -> Tuple[Optional[str], Optional[str]]:
    """Sucht sz/rz (lrzsz) im PATH."""
    # Als App gestartet kennt der Suchpfad Homebrew oft nicht: seine Ordner zusätzlich durchsuchen.
    path = os.pathsep.join([os.environ.get("PATH", os.defpath)] + (["/opt/homebrew/bin", "/usr/local/bin"]
                                                                   if os.name == "posix" else []))

    def find(*names):
        return next((hit for hit in (shutil.which(n, path=path) for n in names) if hit), None)
    return find("sz", "lsz"), find("rz", "lrz")


async def run_external(ch, argv: List[str], cwd: Path, max_bytes: int = 0,
                       timeout: float = 3600.0) -> int:
    """Startet ein Übertragungsprogramm und reicht dessen stdin/stdout an den Kanal durch."""
    proc = await asyncio.create_subprocess_exec(
        *argv, cwd=str(cwd), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    received = 0

    async def pump_out() -> None:
        while True:
            data = await proc.stdout.read(4096)
            if not data:
                return
            await ch.write(data)

    async def pump_in() -> None:
        nonlocal received
        while True:
            data = await ch.read_some(4096, 1.0)
            if not data:
                continue
            received += len(data)
            if max_bytes and received > max_bytes:
                proc.kill()
                return
            try:
                proc.stdin.write(data)
                await proc.stdin.drain()
            except (BrokenPipeError, ConnectionError):
                return

    out_task = asyncio.ensure_future(pump_out())
    in_task = asyncio.ensure_future(pump_in())
    try:
        await asyncio.wait_for(proc.wait(), timeout)
        await asyncio.wait_for(out_task, 5.0)
    except asyncio.TimeoutError:
        raise TransferError("transfer timed out")
    finally:
        in_task.cancel()
        out_task.cancel()
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return proc.returncode if not (max_bytes and received > max_bytes) else -1


def link_for_send(files: List[Tuple[str, Path]], tmpdir: Path) -> List[str]:
    """Legt die Dateien unter ihrem Anzeigenamen in tmpdir ab (Link oder Kopie) und gibt die Namen zurück."""
    names = []
    for i, (name, path) in enumerate(files):
        target = tmpdir / name
        if target.exists():
            target = tmpdir / ("%d_%s" % (i, name))
        try:
            os.link(path, target)
        except OSError:
            try:
                os.symlink(path, target)
            except OSError:
                shutil.copy2(path, target)
        names.append(target.name)
    return names
