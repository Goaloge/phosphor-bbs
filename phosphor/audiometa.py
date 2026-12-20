"""Beschreibung aus den Metadaten von Audiodateien: MP3, WAV, FLAC, OGG/Opus, M4A und Tracker-Module (MOD, XM, S3M, IT).

Eine einzelne Datei ergibt bis zu drei Zeilen (Interpret - Titel, Album, Format · Länge · Bitrate), ein ZIP eine Titelliste.
Alles sind fremde Eingaben: gelesen werden begrenzte Mengen, entpackt wird nur in den Speicher, nichts wird ausgeführt.
"""
from __future__ import annotations

import io
import os
import struct
import zipfile
from pathlib import Path
from typing import BinaryIO, Dict

EXTENSIONS = (".mp3", ".wav", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".m4b", ".mod", ".xm", ".s3m", ".it")
MAX_TAG = 1_000_000                  # größter gelesener Tag-Block
ZIP_HEAD = 2_000_000                 # je Datei im ZIP gelesen ...
ZIP_WHOLE = 32_000_000               # ... M4A/OGG bis zu dieser Größe ganz (Angaben stehen auch am Ende)
ZIP_TOTAL = 96_000_000
MAX_TRACKS = 20


def _size(f: BinaryIO) -> int:
    pos = f.tell()
    end = f.seek(0, os.SEEK_END)
    f.seek(pos)
    return end


def _text(raw: bytes) -> str:
    raw = raw.split(b"\0", 1)[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode("latin-1").strip()


# --- MP3 -----------------------------------------------------------------
_ID3 = {b"TIT2": "title", b"TPE1": "artist", b"TALB": "album", b"TYER": "year", b"TDRC": "year", b"TCON": "genre",
        b"TT2": "title", b"TP1": "artist", b"TAL": "album", b"TYE": "year", b"TCO": "genre"}
_GENRES = ("Blues|Classic Rock|Country|Dance|Disco|Funk|Grunge|Hip-Hop|Jazz|Metal|New Age|Oldies|Other|Pop|R&B|Rap|Reggae|Rock|"
           "Techno|Industrial|Alternative|Ska|Death Metal|Pranks|Soundtrack|Euro-Techno|Ambient|Trip-Hop|Vocal|Jazz+Funk|Fusion|"
           "Trance|Classical|Instrumental|Acid|House|Game|Sound Clip|Gospel|Noise").split("|")
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
_BR1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
_BR2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)


def _syncsafe(b: bytes) -> int:
    return (b[0] & 127) << 21 | (b[1] & 127) << 14 | (b[2] & 127) << 7 | (b[3] & 127)


def _id3_text(raw: bytes) -> str:
    if not raw:
        return ""
    codec = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(raw[0], "latin-1")
    return raw[1:].decode(codec, "replace").split("\0")[0].strip()


def _genre(value: str) -> str:
    number = value.strip("()").split(")")[0]
    if number.isdigit():
        return _GENRES[int(number)] if int(number) < len(_GENRES) else ""
    return value


def _mp3(f: BinaryIO, size: int, out: Dict[str, str]) -> None:
    head, start = f.read(10), 0
    if head[:3] == b"ID3":
        version, start = head[3], 10 + _syncsafe(head[6:10])
        data = f.read(min(start - 10, MAX_TAG))
        pos, idlen = 0, 3 if version == 2 else 4
        for _ in range(200):
            fid = data[pos:pos + idlen]
            if len(fid) < idlen or fid[0] == 0:
                break
            if version == 2:
                length, body = int.from_bytes(data[pos + 3:pos + 6], "big"), pos + 6
            else:
                raw = data[pos + 4:pos + 8]
                length, body = (_syncsafe(raw) if version >= 4 else int.from_bytes(raw, "big")), pos + 10
            if fid in _ID3 and 0 < length <= 4000:
                out.setdefault(_ID3[fid], _id3_text(data[body:body + length]))
            pos = body + length
    if size >= 128:
        f.seek(size - 128)
        tail = f.read(128)
        if tail[:3] == b"TAG":
            for key, a, b in (("title", 3, 33), ("artist", 33, 63), ("album", 63, 93), ("year", 93, 97)):
                if not out.get(key):
                    out[key] = _text(tail[a:b])
            if not out.get("genre") and tail[127] < len(_GENRES):
                out["genre"] = _GENRES[tail[127]]
    if out.get("genre"):
        out["genre"] = _genre(out["genre"])
    f.seek(start)
    buf = f.read(8192)
    for i in range(len(buf) - 4):
        b1, b2, b3, b4 = buf[i:i + 4]
        if b1 != 0xFF or b2 & 0xE0 != 0xE0:
            continue
        version, layer, index, rate_index = (b2 >> 3) & 3, (b2 >> 1) & 3, b3 >> 4, (b3 >> 2) & 3
        if version == 1 or layer != 1 or index in (0, 15) or rate_index == 3:
            continue
        rate = _RATES[version][rate_index]
        bitrate = (_BR1 if version == 3 else _BR2)[index]
        side = (17 if b4 >> 6 == 3 else 32) if version == 3 else (9 if b4 >> 6 == 3 else 17)
        xing = buf[i + 4 + side:i + 4 + side + 12]
        if xing[:4] in (b"Xing", b"Info") and len(xing) == 12 and xing[7] & 1:       # variable Bitrate: Zahl der Rahmen
            seconds = int.from_bytes(xing[8:12], "big") * (1152 if version == 3 else 576) / rate
            if seconds:
                bitrate = int(round((size - start) * 8 / seconds / 1000))
        else:
            seconds = (size - start) * 8 / (bitrate * 1000)
        out["seconds"], out["bitrate"] = str(int(seconds)), str(bitrate)
        break


# --- WAV, FLAC, OGG, M4A -------------------------------------------------
_INFO = {b"INAM": "title", b"IART": "artist", b"IPRD": "album", b"ICRD": "year", b"IGNR": "genre"}


def _wav(f: BinaryIO, size: int, out: Dict[str, str]) -> None:
    if f.read(12)[8:12] != b"WAVE":
        return
    byterate = data = 0
    for _ in range(64):
        head = f.read(8)
        if len(head) < 8:
            break
        cid, length = head[:4], struct.unpack("<I", head[4:])[0]
        after = f.tell() + length + (length & 1)
        if cid == b"fmt ":
            fmt = f.read(min(length, 40))
            if len(fmt) >= 16:
                _, channels, rate, byterate = struct.unpack("<HHII", fmt[:12])
                out["detail"] = "%g kHz %s" % (rate / 1000, "mono" if channels == 1 else "stereo" if channels == 2 else "%d ch" % channels)
        elif cid == b"data":
            data = min(length, size)
        elif cid == b"LIST":
            body = f.read(min(length, MAX_TAG))
            if body[:4] == b"INFO":
                pos = 4
                while pos + 8 <= len(body):
                    n = struct.unpack("<I", body[pos + 4:pos + 8])[0]
                    key = _INFO.get(body[pos:pos + 4])
                    if key:
                        out[key] = _text(body[pos + 8:pos + 8 + n])
                    pos += 8 + n + (n & 1)
        f.seek(after)
    if byterate and data:
        out["seconds"] = str(data // byterate)


_VORBIS = {"title": "title", "artist": "artist", "album": "album", "date": "year", "genre": "genre"}


def _vorbis_comments(data: bytes, out: Dict[str, str]) -> None:
    pos = 4 + int.from_bytes(data[:4], "little")
    count = int.from_bytes(data[pos:pos + 4], "little")
    pos += 4
    for _ in range(min(count, 200)):
        n = int.from_bytes(data[pos:pos + 4], "little")
        if pos + 4 + n > len(data):
            break
        key, _, value = data[pos + 4:pos + 4 + n].decode("utf-8", "replace").partition("=")
        if key.lower() in _VORBIS:
            out.setdefault(_VORBIS[key.lower()], value.strip())
        pos += 4 + n


def _flac(f: BinaryIO, size: int, out: Dict[str, str]) -> None:
    if f.read(4) != b"fLaC":
        return
    for _ in range(32):
        head = f.read(4)
        if len(head) < 4:
            break
        kind, length = head[0] & 127, int.from_bytes(head[1:], "big")
        after = f.tell() + length
        if kind == 0:
            info = f.read(34)
            bits = int.from_bytes(info[10:18], "big")
            rate, total = bits >> 44, bits & ((1 << 36) - 1)
            if rate:
                out["seconds"] = str(total // rate)
                out["detail"] = "%g kHz" % (rate / 1000)
        elif kind == 4:
            _vorbis_comments(f.read(min(length, MAX_TAG)), out)
        if head[0] & 128:
            break
        f.seek(after)


def _ogg(f: BinaryIO, size: int, out: Dict[str, str]) -> None:
    head = f.read(65536)
    if head[:4] != b"OggS":
        return
    rate = 0
    i = head.find(b"\x01vorbis")
    if i >= 0:
        rate = int.from_bytes(head[i + 12:i + 16], "little")
        j = head.find(b"\x03vorbis")
        if j >= 0:
            _vorbis_comments(head[j + 7:], out)
    elif b"OpusHead" in head:
        rate = 48000
        j = head.find(b"OpusTags")
        if j >= 0:
            _vorbis_comments(head[j + 8:], out)
    f.seek(max(0, size - 65536))
    tail = f.read(65536)
    last = tail.rfind(b"OggS")
    if rate and last >= 0 and last + 14 <= len(tail):
        granule = int.from_bytes(tail[last + 6:last + 14], "little")
        if 0 < granule < 1 << 62:
            out["seconds"] = str(granule // rate)


_ATOMS = {b"\xa9nam": "title", b"\xa9ART": "artist", b"\xa9alb": "album", b"\xa9day": "year", b"\xa9gen": "genre"}


def _atoms(f: BinaryIO, end: int, out: Dict[str, str], depth: int = 0) -> None:
    for _ in range(200):
        pos = f.tell()
        head = f.read(8)
        if pos + 8 > end or len(head) < 8:
            return
        length, kind = int.from_bytes(head[:4], "big"), head[4:]
        if length == 1:
            length = int.from_bytes(f.read(8), "big")
        elif length == 0:
            length = end - pos
        if length < 8:
            return
        stop = min(pos + length, end)
        if kind in (b"moov", b"udta", b"ilst") and depth < 6:
            _atoms(f, stop, out, depth + 1)
        elif kind == b"meta" and depth < 6:
            f.read(4)
            _atoms(f, stop, out, depth + 1)
        elif kind == b"mvhd":
            body = f.read(32)
            if body[:1] == b"\x01":
                scale, duration = int.from_bytes(body[20:24], "big"), int.from_bytes(body[24:32], "big")
            else:
                scale, duration = int.from_bytes(body[12:16], "big"), int.from_bytes(body[16:20], "big")
            if scale:
                out["seconds"] = str(duration // scale)
        elif kind in _ATOMS:
            body = f.read(min(length - 8, 2000))
            if body[4:8] == b"data":
                out[_ATOMS[kind]] = body[16:int.from_bytes(body[:4], "big")].decode("utf-8", "replace").strip()
        f.seek(pos + length)


def _m4a(f: BinaryIO, size: int, out: Dict[str, str]) -> None:
    _atoms(f, size, out)


# --- Tracker-Module ------------------------------------------------------
def _module(ext: str, f: BinaryIO, out: Dict[str, str]) -> None:
    head = f.read(1084)
    if ext == ".xm" and head.startswith(b"Extended Module: "):
        raw = head[17:37]
    elif ext == ".s3m" and head[44:48] == b"SCRM":
        raw = head[:28]
    elif ext == ".it" and head[:4] == b"IMPM":
        raw = head[4:30]
    elif ext == ".mod" and len(head) >= 1084 and (head[1080:1084] in (b"M.K.", b"M!K!", b"FLT4", b"FLT8", b"OCTA")
                                                 or head[1082:1084] in (b"CH", b"CN")):
        raw = head[:20]
    else:
        return
    out["title"] = raw.split(b"\0", 1)[0].decode("cp437", "replace").strip()
    out["module"] = "1"


_READERS = {".mp3": _mp3, ".wav": _wav, ".flac": _flac, ".ogg": _ogg, ".oga": _ogg, ".opus": _ogg, ".m4a": _m4a, ".m4b": _m4a}


def read_tags(f: BinaryIO, name: str) -> Dict[str, str]:
    """Angaben einer Audiodatei; leer, wenn der Inhalt nicht zum Namen passt oder kaputt ist."""
    ext = os.path.splitext(name)[1].lower()
    out: Dict[str, str] = {}
    try:
        size = _size(f)
        f.seek(0)
        if ext in _READERS:
            _READERS[ext](f, size, out)
        elif ext in EXTENSIONS:
            _module(ext, f, out)
    except (OSError, ValueError, struct.error, IndexError, KeyError, OverflowError, zipfile.BadZipFile):
        pass
    out = {k: " ".join(v.split()) for k, v in out.items() if v and v.strip()}
    if out:
        out["format"] = ext[1:].upper()
    return out


def _length(tags: Dict[str, str]) -> str:
    s = int(tags.get("seconds", "0"))
    if not s:
        return ""
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def _name_line(tags: Dict[str, str]) -> str:
    return " - ".join(x for x in (tags.get("artist"), tags.get("title")) if x)


def _single(tags: Dict[str, str]) -> str:
    album = tags.get("album", "")
    if album and tags.get("year"):
        album = "%s (%s)" % (album, tags["year"][:4])
    second = " · ".join(x for x in (album or tags.get("year", "")[:4], tags.get("genre")) if x)
    kind = tags["format"] + (" module" if tags.get("module") else "")
    third = " · ".join(x for x in (kind, _length(tags), tags.get("bitrate", "") and tags["bitrate"] + " kbit/s", tags.get("detail")) if x)
    return "\n".join(x for x in (_name_line(tags), second, third) if x)


def _from_zip(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        found = sorted((i for i in zf.infolist() if i.filename.lower().endswith(EXTENSIONS) and not i.filename.startswith("__MACOSX/")),
                       key=lambda i: i.filename.lower())
        rows, budget = [], ZIP_TOTAL
        for info in found[:MAX_TRACKS]:
            base = os.path.basename(info.filename)
            whole = base.lower().endswith((".m4a", ".m4b", ".ogg", ".oga", ".opus")) and info.file_size <= ZIP_WHOLE
            want = info.file_size if whole else min(info.file_size, ZIP_HEAD)
            tags: Dict[str, str] = {}
            if want <= budget and not info.flag_bits & 1:                       # verschlüsselte Einträge überspringen
                with zf.open(info) as f:
                    data = f.read(want)
                budget -= len(data)
                tags = read_tags(io.BytesIO(data), base)
                if len(data) < info.file_size and base.lower().endswith((".mp3", ".wav")) and tags.get("seconds"):
                    # nur der Anfang gelesen: Länge auf die ganze Datei hochrechnen
                    tags["seconds"] = str(int(int(tags["seconds"]) * info.file_size / max(1, len(data))))
            rows.append((tags, base))
    if not rows:
        return ""
    lines = []
    for field in ("artist", "album"):
        values = {t.get(field) for t, _ in rows}
        if len(values) == 1 and None not in values:
            lines.append(values.pop())
    head = " - ".join(lines)
    shared_artist = bool(rows[0][0].get("artist")) and len({t.get("artist") for t, _ in rows}) == 1
    out = [head] if head else []
    for number, (tags, base) in enumerate(rows, 1):
        label = (tags.get("title") if shared_artist else _name_line(tags)) or os.path.splitext(base)[0]
        length = " (%s)" % _length(tags) if tags.get("seconds") else ""
        out.append("%02d. %s%s" % (number, label[:64], length))
    if len(found) > MAX_TRACKS:
        out.append("+ %d more" % (len(found) - MAX_TRACKS))
    return "\n".join(out)


def describe(path: Path, name: str) -> str:
    """Beschreibung für eine Audiodatei oder ein ZIP mit Audiodateien, sonst ''. `name` ist der Dateiname (beim Upload
    heißt die Datei auf der Platte anders)."""
    lower = name.lower()
    try:
        if lower.endswith(".zip"):
            return _from_zip(path) if zipfile.is_zipfile(path) else ""
        if not lower.endswith(EXTENSIONS):
            return ""
        with open(path, "rb") as f:
            tags = read_tags(f, name)
        return _single(tags) if tags else ""
    except (OSError, ValueError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
        return ""
