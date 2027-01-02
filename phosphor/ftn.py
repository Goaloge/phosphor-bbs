"""FidoNet-Technologie (FTN): Pakete (Typ 2+), Echomail und Netmail empfangen (Tosser) und senden (Scanner).

Standardmäßig ist das BBS ein Endknoten ("Leaf"). Mit `"hub": true` arbeitet es als Hub: Es leitet Echomail
an alle anderen abonnierten Links weiter (SEEN-BY/PATH), routet Netmail zwischen Links und nimmt AreaFix-
Anfragen entgegen (Abos per Netmail). Konfiguration in `config/ftn.json`, siehe README. Übertragen wird per BinkP
(phosphor/binkp.py); Pakete lassen sich aber auch von einem externen Mailer in `data/ftn/inbound` ablegen.
"""
from __future__ import annotations

from . import choice, msgansi

import asyncio
import fnmatch
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import struct
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import control, nodediff
from .nodelist import Nodelist, NodelistError, find_latest, merged, prune

log = logging.getLogger("phosphor.ftn")
MAX_PACKET = 8 * 1024 * 1024
MAX_MESSAGES_PER_PACKET = 50000
BUNDLE_MAX_BYTES = 8 * 1024 ** 3                   # entpackte Gesamtgröße eines ZIP-Bündels (Schutz vor Zip-Bomben)
BUNDLE_MAX_RATIO = 400                             # stärker gepackte Einträge gelten als Zip-Bombe
# Echo-Namen dürfen auch `&`, `+`, `!`, `$` und `'` enthalten (etwa ESP.S&F), diese Zeichen aber nicht am Anfang (`+` ist ein AreaFix-Befehl).
AUTO_TAG_RE = re.compile(r"^[A-Za-z0-9_.\-][A-Za-z0-9_.&+!$'\-]{0,59}$")
WHOLE_FILE_ERRORS = ("packet from unknown node", "wrong packet password", "packet addressed to")
NAME_SAFE = re.compile(r"[^A-Za-z0-9._\-]")
BIG_BUNDLE = 32 * 1024 * 1024                      # ab dieser Größe gilt eine Datei als Rückstau (Einstellung „auto“)
UNKNOWN_MODES = ("auto", "hold", "drop")
MAX_TEXT = 64 * 1024
MAX_NODES = 4000
ADDR_RE = re.compile(r"^(\d{1,5}):(\d{1,5})/(\d{1,5})(?:\.(\d{1,5}))?(?:@[\w.\-]+)?$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass(frozen=True)
class Addr:
    zone: int
    net: int
    node: int
    point: int = 0

    @classmethod
    def parse(cls, text: str) -> "Addr":
        m = ADDR_RE.match(text.strip())
        if not m:
            raise ValueError("invalid FTN address: %r" % text)
        z, n, f, p = (int(x) if x else 0 for x in m.groups())
        if max(z, n, f, p) > 65535:
            raise ValueError("address part too large: %r" % text)
        return cls(z, n, f, p)

    def __str__(self) -> str:
        return "%d:%d/%d%s" % (self.zone, self.net, self.node, ".%d" % self.point if self.point else "")

    def short(self) -> str:
        return "%d/%d" % (self.net, self.node)


@dataclass
class Msg:
    orig: Addr
    dest: Addr
    attr: int = 0
    date: str = ""
    to: str = ""
    frm: str = ""
    subject: str = ""
    area: str = ""                                 # leer = Netmail
    msgid: str = ""
    reply: str = ""
    chrs: str = ""
    body: List[str] = field(default_factory=list)  # ohne Kludge-Zeilen
    seenby: List[str] = field(default_factory=list)
    path: List[str] = field(default_factory=list)
    origin_addr: str = ""
    vias: List[str] = field(default_factory=list)  # Via-Kludges (Netmail-Weg)


# --- Paketformat ----------------------------------------------------------------
def tzutc() -> str:
    """Zeitzonen-Kludge (FRL-1004): Abstand der Ortszeit zu UTC, z. B. "TZUTC: 0100" oder "TZUTC: -0500"."""
    return "TZUTC: " + time.strftime("%z").lstrip("+")


def _ftn_date(ts: float) -> str:
    t = time.localtime(ts)
    return "%02d %s %02d  %02d:%02d:%02d" % (t.tm_mday, MONTHS[t.tm_mon - 1], t.tm_year % 100,
                                              t.tm_hour, t.tm_min, t.tm_sec)


def parse_ftn_date(text: str) -> int:
    for fmt in ("%d %b %y  %H:%M:%S", "%d %b %y %H:%M:%S", "%a %d %b %y %H:%M"):
        try:
            return int(time.mktime(time.strptime(text.strip("\0 "), fmt)))
        except (ValueError, OverflowError):
            continue
    return int(time.time())


def write_packet(orig: Addr, dest: Addr, password: str, msgs: List[Tuple[Addr, Addr, int, str, str, str, str]],
                 encoding: str = "cp437") -> bytes:
    """Paket Typ 2+ (FSC-0039/0048). msgs: (von, an, Attribut, an-Name, von-Name, Betreff, Text mit \\r-Zeilen)."""
    now = time.localtime()
    pw = password.encode("ascii", "replace")[:8].ljust(8, b"\0")
    onet = 0xFFFF if orig.point else orig.net                       # Points: echte Net steht in auxNet
    head = struct.pack("<HHHHHHHHHHHH", orig.node, dest.node, now.tm_year, now.tm_mon - 1, now.tm_mday,
                       now.tm_hour, now.tm_min, now.tm_sec, 0, 2, onet, dest.net)
    head += struct.pack("<BB", 0xFE, 1) + pw
    head += struct.pack("<HHHHBBHHHHHI", orig.zone, dest.zone, orig.net, 0x0100, 0xFE, 0, 0x0001,
                        orig.zone, dest.zone, orig.point, dest.point, 0)
    assert len(head) == 58, len(head)
    out = bytearray(head)
    for o, d, attr, to, frm, subj, text in msgs:
        out += struct.pack("<HHHHHH", 2, o.node, d.node, o.net, d.net, attr) + struct.pack("<H", 0)
        out += _ftn_date(time.time()).encode("ascii") + b"\0"
        for s, limit in ((to, 35), (frm, 35), (subj, 71)):
            out += s.encode(encoding, "replace").replace(b"\0", b"")[:limit] + b"\0"
        out += text.encode(encoding, "replace").replace(b"\0", b"")[:MAX_TEXT] + b"\0"
    out += b"\0\0"
    return bytes(out)


ATTR_CRASH, ATTR_HOLD = 0x0002, 0x0200          # Attributbits im Paketkopf einer Nachricht


class PacketError(Exception):
    pass


def _cstr(data: bytes, pos: int, limit: int) -> Tuple[bytes, int]:
    """Nullterminierte Zeichenkette lesen. Ist sie länger als erlaubt (halten sich nicht alle Programme an die Grenzen),
    wird sie gekürzt, solange das Ende noch in erreichbarer Nähe liegt; fehlt es ganz, ist das Paket kaputt."""
    end = data.find(b"\0", pos, pos + limit + 1)
    if end >= 0:
        return data[pos:end], end + 1
    end = data.find(b"\0", pos, pos + max(limit * 8, 4096) + 1)
    if end < 0:
        raise PacketError("unterminated string")
    return data[pos:pos + limit], end + 1


def read_packet(data: bytes) -> Tuple[Addr, Addr, str, List[Msg]]:
    """Liest ein Paket (Typ 2 und 2+). Gibt (von, an, Paketpasswort, Nachrichten) zurück."""
    if len(data) > MAX_PACKET:
        raise PacketError("packet too large")
    if len(data) < 60:
        raise PacketError("packet too short")
    (onode, dnode, _y, _mo, _d, _h, _mi, _s, _baud, ptype, onet, dnet) = struct.unpack_from("<HHHHHHHHHHHH", data, 0)
    if ptype != 2:
        raise PacketError("unsupported packet type %d" % ptype)
    password = data[26:34].split(b"\0", 1)[0].decode("ascii", "replace")
    ozone, dzone = struct.unpack_from("<HH", data, 34)
    cap_valid, = struct.unpack_from("<H", data, 40)
    cap, = struct.unpack_from("<H", data, 44)
    opoint = dpoint = 0
    if cap_valid == ((cap >> 8) | ((cap & 0xFF) << 8)) and cap & 1:       # Typ 2+
        z2o, z2d, opoint, dpoint = struct.unpack_from("<HHHH", data, 46)
        ozone, dzone = z2o or ozone, z2d or dzone
        if opoint and onet == 0xFFFF:
            onet, = struct.unpack_from("<H", data, 38)
    orig, dest = Addr(ozone, onet, onode, opoint), Addr(dzone, dnet, dnode, dpoint)
    msgs: List[Msg] = []
    pos = 58
    while pos + 2 <= len(data):
        mtype, = struct.unpack_from("<H", data, pos)
        pos += 2
        if mtype == 0:
            break
        if mtype != 2 or pos + 14 > len(data):
            raise PacketError("bad message header")
        mo, md, mon, mdn, attr, _cost = struct.unpack_from("<HHHHHH", data, pos)
        pos += 12
        date, pos = _cstr(data, pos, 20)
        to, pos = _cstr(data, pos, 36)
        frm, pos = _cstr(data, pos, 36)
        subj, pos = _cstr(data, pos, 72)
        text, pos = _cstr(data, pos, MAX_TEXT)
        m = Msg(Addr(ozone, mon, mo), Addr(dzone, mdn, md), attr, date.decode("ascii", "replace"),
                to.decode("cp437", "replace"), frm.decode("cp437", "replace"), subj.decode("cp437", "replace"))
        _parse_text(m, text)
        msgs.append(m)
        if len(msgs) > MAX_MESSAGES_PER_PACKET:
            raise PacketError("too many messages")
    return orig, dest, password, msgs


def _decode(raw: bytes, chrs: str) -> str:
    name = chrs.split(" ", 1)[0].upper() if chrs else ""
    codec = {"UTF-8": "utf-8", "LATIN-1": "latin-1", "CP437": "cp437", "CP850": "cp850", "CP866": "cp866",
             "CP1252": "cp1252", "IBMPC": "cp437", "+7_FIDO": "cp866"}.get(name, "cp437")
    return raw.decode(codec, "replace")


def _parse_text(m: Msg, raw: bytes) -> None:
    chrs = ""
    for line in raw.split(b"\r"):
        if line.startswith(b"\x01CHRS:") or line.startswith(b"\x01CHARSET:"):
            chrs = line.split(b":", 1)[1].decode("ascii", "replace").strip()
    m.chrs = chrs
    body: List[str] = []
    for rawline in raw.replace(b"\n", b"").split(b"\r"):
        line = _decode(rawline, chrs)
        if rawline.startswith(b"\x01"):
            km = re.match(r"^([A-Za-z0-9_]+)(?::\s*|\s+)(.*)$", line[1:])
            if not km:
                continue
            key, val = km.group(1).upper(), km.group(2).strip()
            if key == "MSGID":
                m.msgid = val
            elif key == "REPLY":
                m.reply = val
            elif key == "PATH":
                m.path += val.split()
            elif key == "VIA" and len(m.vias) < 60:
                m.vias.append(val[:80])
            elif key == "INTL":
                parts = val.split()
                if len(parts) == 2:
                    try:
                        d, o = Addr.parse(parts[0]), Addr.parse(parts[1])
                        m.dest = Addr(d.zone, d.net, d.node, m.dest.point)
                        m.orig = Addr(o.zone, o.net, o.node, m.orig.point)
                    except ValueError:
                        pass
            elif key == "FMPT" and val.isdigit():
                m.orig = Addr(m.orig.zone, m.orig.net, m.orig.node, int(val))
            elif key == "TOPT" and val.isdigit():
                m.dest = Addr(m.dest.zone, m.dest.net, m.dest.node, int(val))
            continue
        if line.startswith("AREA:") and not body and not m.area:
            m.area = line[5:].strip().upper()
            continue
        if line.startswith("SEEN-BY:"):
            m.seenby += line[8:].split()
            continue
        if line.startswith(" * Origin:"):
            mo = re.search(r"\((\d+:\d+/\d+(?:\.\d+)?)(?:@[\w.\-]+)?\)\s*$", line)
            if mo:
                m.origin_addr = mo.group(1)
        body.append(msgansi.keep(line))
    while body and not body[-1].strip():
        body.pop()
    m.body = body
    m.seenby, m.path = m.seenby[:MAX_NODES], m.path[:MAX_NODES]


def format_message(text: str, kludges: List[str], seenby: List[str], path: List[str], area: str = "",
                   tear: str = "", origin: str = "") -> str:
    lines = []
    if area:
        lines.append("AREA:" + area)
    lines += ["\x01" + k for k in kludges]
    lines += text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if tear:
        lines.append("--- " + tear)
    if origin:
        lines.append(" * Origin: " + origin)
    if seenby:
        lines.append("SEEN-BY: " + " ".join(seenby))
    if path:
        lines.append("\x01PATH: " + " ".join(path))
    return "\r".join(lines) + "\r"


# --- Konfiguration --------------------------------------------------------------
@dataclass
class Link:
    name: str
    address: Addr
    host: str = ""
    port: int = 24554
    tls: bool = False                               # beim Anruf TLS sprechen (Port der Gegenstelle für TLS eintragen)
    tls_fingerprint: str = ""                       # SHA-256 ihres Zertifikats; leer = gegen die Zertifizierungsstellen prüfen
    password: str = ""
    packet_password: str = ""
    areas: List[str] = field(default_factory=list)
    poll_minutes: int = 0
    netmail: bool = False
    bundle: bool = False
    # Hub-Betrieb
    areafix_password: str = ""                      # leer = AreaFix für diesen Link aus
    areafix_allow: List[str] = field(default_factory=list)   # Echo-Muster, die er abonnieren darf, z. B. ["FSX_*"]
    route: List[str] = field(default_factory=list)  # Netmail an diese Adressmuster (z. B. "2:240/*") über diesen Link
    default_route: bool = False                     # Netmail ohne bessere Route geht hierher
    use_nodelist: bool = False                      # ohne `host`: Adresse und Port aus der Nodelist (IBN/INA)
    tic_password: str = ""                          # leer = von diesem Link keine TIC-Dateien annehmen/an ihn senden
    tic_areas: List[str] = field(default_factory=list)   # TIC-Bereiche, die er senden/abonnieren darf ("*" = alle)
    freq: bool = False                              # darf Dateien per FREQ anfordern
    freq_password: str = ""                         # leer = ohne Passwort
    filefix_password: str = ""                      # leer = FileFix für diesen Link aus
    filefix_allow: List[str] = field(default_factory=list)   # TIC-Muster, die er sich selbst bestellen darf
    uplink_password: str = ""                       # AreaFix-Passwort, das WIR bei dieser Gegenstelle angeben
    base_areas: List[str] = field(default_factory=list, repr=False)   # Echos laut Konfigurationsdatei
    tic_add: List[str] = field(default_factory=list, repr=False)      # per FileFix bestellt (nur Empfang)
    tic_remove: List[str] = field(default_factory=list, repr=False)   # per FileFix abbestellt

    def receives(self, tag: str) -> bool:
        """Bekommt dieser Link Dateien aus dem TIC-Bereich? Bestellen erlaubt nicht, selbst welche zu schicken."""
        tag = tag.upper()
        if tag in self.tic_add:
            return True
        return tag not in self.tic_remove and ("*" in self.tic_areas or tag in self.tic_areas)

    @property
    def key(self) -> str:
        return re.sub(r"[^0-9a-z]", "_", str(self.address).lower())


@dataclass
class FtnConfig:
    enabled: bool = False
    address: Optional[Addr] = None
    origin: str = ""
    charset: str = "cp437"
    binkp_port: int = 0
    binkp_host: str = "0.0.0.0"
    binkp_tls_port: int = 0                         # zusätzlicher Port für BinkP über TLS (0 = aus)
    links: List[Link] = field(default_factory=list)
    areas: Dict[str, Dict[str, str]] = field(default_factory=dict)      # Echotag -> {"area": tag, "name": Name}
    hub: bool = False
    max_hops: int = 20
    nodelist: str = "nodelist.*"                    # Dateimuster in data/ftn/nodelist (die neueste Datei gilt)
    real_names: bool = False                        # in diesem Netz nur unter dem echten Namen schreiben
    nodelist_strict: bool = False                   # Netmail an Knoten, die nicht in der Nodelist stehen, verbieten
    nodelist_accept_inbound: bool = False           # NODELIST.nnn aus dem Eingang übernehmen (nur mit gültiger CRC)
    tic_enabled: bool = False
    tic_areas: Dict[str, Dict[str, str]] = field(default_factory=dict)   # TIC-Bereich -> {"area": Dateibereich, "name": Name}
    freq_enabled: bool = False
    freq_areas: List[str] = field(default_factory=list)                  # Dateibereiche, deren Dateien angefordert werden dürfen
    freq_max_files: int = 10
    freq_max_mb: int = 32
    freq_daily: int = 50
    freq_import_area: str = ""                      # Antworten auf eigene Anforderungen in diesen Dateibereich legen
    name: str = ""                                  # Name eines weiteren Netzes ("" = Hauptnetz)
    domain: str = ""                                # Domain des Netzes (z. B. "fsxnet"); leer = Adresse ohne Domain melden
    title: str = ""                                 # Anzeigename des Netzes (Ordner im Nachrichtenbaum), z. B. "RetroNet"; leer = der Kurzname
    unknown_echoes: str = "auto"                    # Post für Echos ohne Brett: hold = aufheben, drop = verwerfen, auto = aufheben, aus großen Bündeln verwerfen
    auto_boards: bool = False                       # Bretter für neue Echos von meinen Uplinks selbst anlegen
    auto_patterns: List[str] = field(default_factory=lambda: ["*"])   # nur Echos, die zu einem dieser Muster passen
    auto_daily: int = 500                           # höchstens so viele neue Bretter und Dateibereiche je Tag
    auto_files: bool = False                        # Dateibereiche für neue TIC-Bereiche von meinen Uplinks selbst anlegen
    auto_folder: bool = True                        # neu angelegte Bretter und Dateibereiche in einen Ordner mit dem Netznamen legen
    paused: set = field(default_factory=set)        # Echos abgeschalteter Links: Beiträge bleiben liegen
    networks: List["FtnConfig"] = field(default_factory=list)            # weitere Netze mit eigener Adresse

    def adr(self) -> str:
        """Eigene Adresse, wie sie der BinkP-Gegenstelle gemeldet wird: mit `@domain`, wenn eine eingetragen ist."""
        return "%s@%s" % (self.address, self.domain) if self.domain else str(self.address)

    @classmethod
    def load(cls, path: Path) -> "FtnConfig":
        path = Path(path)
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        main = cls._from_data(data)
        for entry in data.get("networks", []):
            name = str(entry.get("name", "")).lower()
            if not re.match(r"^[a-z0-9_\-]{1,16}$", name) or name in [n.name for n in main.networks]:
                raise ValueError("networks: jedes Netz braucht einen eigenen Namen (a-z, 0-9, _ -): %r" % name)
            # Zeichensatz, Origin und Grenzen gelten wie im Hauptnetz, wenn das Netz nichts Eigenes sagt
            base = {k: data[k] for k in ("origin", "charset", "max_hops", "hub") if k in data}
            # jedes Netz hat seinen eigenen Schalter; fehlt er (ältere Datei), gilt der des ersten Netzes
            net = cls._from_data(dict(base, **dict(entry, enabled=entry.get("enabled", data.get("enabled", False)))))
            net.name = name
            main.networks.append(net)
        cls._check_networks(main)
        for cfg in [main] + main.networks:
            if not cfg.enabled:                              # aus: niemanden anrufen, niemanden annehmen
                for l in cfg.links:
                    cfg.paused.update(l.areas)
                cfg.links = []
        return main

    def any_enabled(self) -> bool:
        return any(c.enabled for c in [self] + self.networks)

    @staticmethod
    def _check_networks(main: "FtnConfig") -> None:
        """Netmail wird nach Zone, Echomail nach Echotag zugeordnet: beides darf nur einem Netz gehören."""
        zones, tags, tic = {}, {}, {}
        for cfg in [main] + main.networks:
            label = cfg.name or "Hauptnetz"
            if cfg.address is None:
                continue
            if main.networks and cfg.address.zone in zones:
                raise ValueError("Zone %d kommt in „%s“ und „%s“ vor" % (cfg.address.zone, zones[cfg.address.zone], label))
            zones[cfg.address.zone] = label
            for found, seen, what in ((cfg.areas, tags, "Echo"), (cfg.tic_areas, tic, "TIC-Bereich")):
                for tag in found:
                    if tag in seen:
                        raise ValueError("%s %s steht in „%s“ und „%s“" % (what, tag, seen[tag], label))
                    seen[tag] = label

    @classmethod
    def _from_data(cls, data: Dict) -> "FtnConfig":
        links = []
        paused = set()
        for l in data.get("links", []):
            if not l.get("active", True):
                Addr.parse(l["address"])                             # auch abgeschaltete müssen lesbar sein
                paused.update(str(a).upper() for a in l.get("areas", []))
                continue
            links.append(Link(name=str(l.get("name", l["address"])), address=Addr.parse(l["address"]),
                              host=str(l.get("host", "")), port=int(l.get("port", 24554)),
                              tls=bool(l.get("tls", False)), tls_fingerprint=str(l.get("tls_fingerprint", "")),
                              password=str(l.get("password", "")), packet_password=str(l.get("packet_password", "")),
                              areas=[str(a).upper() for a in l.get("areas", [])],
                              poll_minutes=int(l.get("poll_minutes", 0)), netmail=bool(l.get("netmail", False)),
                              bundle=bool(l.get("bundle", False)),
                              areafix_password=str(l.get("areafix_password", "")),
                              areafix_allow=[str(a).upper() for a in l.get("areafix_allow", [])],
                              route=[str(a) for a in l.get("route", [])],
                              default_route=bool(l.get("default_route", False)),
                              use_nodelist=bool(l.get("use_nodelist", False)),
                              tic_password=str(l.get("tic_password", "")),
                              tic_areas=[str(a).upper() for a in l.get("tic_areas", [])],
                              filefix_password=str(l.get("filefix_password", "")),
                              filefix_allow=[str(a).upper() for a in l.get("filefix_allow", [])],
                              freq=bool(l.get("freq", False)), freq_password=str(l.get("freq_password", "")),
                              uplink_password=str(l.get("uplink_password", ""))))
        areas = {str(k).upper(): v for k, v in data.get("areas", {}).items()}
        tic, freq = data.get("tic") or {}, data.get("freq") or {}
        return cls(paused=paused, tic_enabled=bool(tic.get("enabled", False)),
                   tic_areas={str(k).upper(): v for k, v in (tic.get("areas") or {}).items() if isinstance(v, dict)},
                   freq_enabled=bool(freq.get("enabled", False)),
                   freq_areas=[str(a) for a in freq.get("areas", [])],
                   freq_max_files=max(1, min(100, int(freq.get("max_files", 10)))),
                   freq_max_mb=max(1, min(512, int(freq.get("max_mb", 32)))),
                   freq_daily=max(1, min(1000, int(freq.get("daily", 50)))),
                   freq_import_area=str(freq.get("import_area", "")),
                   enabled=bool(data.get("enabled", False)), address=Addr.parse(data["address"]),
                   origin=str(data.get("origin", "")), charset=str(data.get("charset", "cp437")).lower(),
                   binkp_port=int(data.get("binkp_port", 0)), binkp_host=str(data.get("binkp_host", "0.0.0.0")),
                   binkp_tls_port=int(data.get("binkp_tls_port", 0)),
                   domain=_clean_domain(data.get("domain", "")),
                   title="".join(c for c in str(data.get("title", "")) if c.isprintable()).strip()[:40],
                   unknown_echoes=_clean_unknown(data.get("unknown_echoes", "auto")),
                   auto_boards=bool(data.get("auto_boards", False)),
                   auto_patterns=[str(p).strip().upper()[:60] for p in (data.get("auto_patterns") or ["*"]) if str(p).strip()][:50] or ["*"],
                   auto_daily=max(1, min(5000, int(data.get("auto_daily", 500)))),
                   auto_files=bool(data.get("auto_files", False)), auto_folder=bool(data.get("auto_folder", True)),
                   links=links, areas=areas, hub=bool(data.get("hub", False)),
                   max_hops=max(1, min(60, int(data.get("max_hops", 20)))),
                   nodelist=str(data.get("nodelist", "nodelist.*")),
                   nodelist_strict=bool(data.get("nodelist_strict", False)),
                   real_names=bool(data.get("real_names", False)),
                   nodelist_accept_inbound=bool(data.get("nodelist_accept_inbound", False)))


DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,31}$")


def _clean_unknown(value) -> str:
    text = str(value or "auto").strip().lower()
    if text not in UNKNOWN_MODES:
        raise ValueError("unknown_echoes: erlaubt sind auto, hold, drop: %r" % str(value)[:20])
    return text


def _clean_domain(value) -> str:
    """Domain eines Netzes: kleingeschrieben, höchstens 32 Zeichen aus a-z, 0-9, `_`, `.` und `-`; leer ist erlaubt."""
    text = str(value or "").strip().lstrip("@").lower()
    if text and not DOMAIN_RE.match(text):
        raise ValueError("domain: nur a-z, 0-9, _ . - erlaubt (höchstens 32 Zeichen): %r" % str(value)[:40])
    return text


def origin_text(cfg: "FtnConfig", bbs_name: str, tag: str = "") -> str:
    """Text der Origin-Zeile: der des Echos (`areas[TAG]["origin"]`), sonst der des Netzes, sonst der BBS-Name."""
    own = str((cfg.areas.get(tag.upper()) or {}).get("origin") or "").strip() if tag else ""
    return own[:56] or cfg.origin or bbs_name


def seen_by(addrs: List[Addr]) -> List[str]:
    """SEEN-BY-Einträge: Net wird weggelassen, wenn sie dem vorigen Eintrag gleicht."""
    return nodes_to_seenby({(x.net, x.node) for x in addrs})


def nodes_to_seenby(nodes) -> List[str]:
    out, last_net = [], None
    for a in sorted(nodes):
        out.append(str(a[1]) if a[0] == last_net else "%d/%d" % a)
        last_net = a[0]
    return out


def parse_nodes(entries: List[str]) -> set:
    """SEEN-BY/PATH-Einträge ("240/1 9999 250/3") -> {(net, node)}; ein Eintrag ohne Net erbt das vorige."""
    out, net = set(), None
    for e in entries[:MAX_NODES]:
        try:
            if "/" in e:
                n, _, f = e.partition("/")
                net = int(n)
                node = int(f.split(".")[0])
            elif net is not None:
                node = int(e.split(".")[0])
            else:
                continue
            out.add((net, node))
        except ValueError:
            continue
    return out


def toss_result() -> Dict[str, int]:
    return {"packets": 0, "echo": 0, "netmail": 0, "dupes": 0, "bad": 0, "forwarded": 0, "routed": 0, "areafix": 0,
            "nodelist": 0, "tic": 0, "freq": 0, "held": 0, "other": 0, "dropped": 0}


# --- Manager --------------------------------------------------------------------
class FtnManager:
    """Ein Netz. Der Manager des Hauptnetzes hält die weiteren in `nets`; jedes hat eigene Adresse und eigene Ordner."""

    def __init__(self, server, cfg: Optional[FtnConfig] = None):
        self.server = server
        main = cfg is None
        self.cfg = FtnConfig.load(server.base_dir / "config" / "ftn.json") if main else cfg
        self.name = self.cfg.name
        root = server.base_dir / "data" / "ftn"
        if not main:
            root = root / "nets" / self.name
        self.nets: List["FtnManager"] = []
        self.root: "FtnManager" = self                 # bei weiteren Netzen: der Verwalter über alle
        self.foreign_tags: set = set()                 # Hauptnetz: Echos, die einem weiteren Netz gehören
        self.foreign_zones: set = set()
        self.inbound, self.outbound, self.bad = root / "inbound", root / "outbound", root / "bad"
        self.held, self.other = root / "held", root / "other"      # Post für noch unbekannte Echos; Dateien, die keine Post sind
        for d in (self.inbound, self.outbound, self.bad, self.held, self.other):
            d.mkdir(parents=True, exist_ok=True)
        self._held_hit = False                         # hat das gerade bearbeitete Paket Nachrichten für unbekannte Echos?
        self._unrouted = 0                             # wie viele davon im gerade bearbeiteten Paket
        self._pending_tags: Dict[str, int] = {}
        self._retrying = False                         # gerade zurückgehaltene Post neu geprüft (dann nie verwerfen)
        self._drop_mode = False                        # unbekannte Echos der gerade bearbeiteten Datei verwerfen?
        self._dropped_tags: Dict[str, int] = {}
        self._warned_full = False
        self._area_cache: Dict[str, bool] = {}
        self.auto_file = root / "auto_areas.json"
        self._auto: Dict[str, Any] = {"areas": {}, "files": {}, "day": "", "count": 0}
        self._auto_dirty = False
        self._auto_desc: Dict[str, Dict[str, str]] = {"m": {}, "f": {}}      # Beschreibungen aus Listen des Hubs und aus TIC-Dateien
        self._auto_warned = False
        self._subs_dirty: set = set()
        self._load_auto()
        try:
            self._held_tags: Dict[str, int] = {str(k): int(v) for k, v in json.loads((self.held / "index.json").read_text()).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            self._held_tags = {}
        self._pruned = 0.0
        self.last: Dict[str, str] = {}                 # Link-Schlüssel -> letztes Ergebnis
        self._due: Dict[str, float] = {}
        self._lock = asyncio.Lock()
        self._task: Optional[asyncio.Future] = None
        self._binkp = None
        self._binkp_tls = None
        self._crash_tasks: set = set()
        self._fwd: Dict[str, List[Tuple]] = {}         # Link-Schlüssel -> weitergeleitete Nachrichten
        self.nodelist_dir = root / "nodelist"
        self.nodelist_dir.mkdir(parents=True, exist_ok=True)
        if not main and self.cfg.links:
            try:
                (root / ".links").write_text(" ".join(sorted(l.key for l in self.cfg.links)), encoding="utf-8")   # damit eine Umbenennung das Netz wiederfindet
            except OSError:
                pass
        self.nodelist: Optional[Nodelist] = None
        self._nl_key: Optional[Tuple] = None
        self._fresh_lists: set = set()
        self.subs_file = root / "subscriptions.json"
        from .tic import FreqHandler, TicHandler
        self.tic = TicHandler(self)
        self.freq = FreqHandler(self)
        for l in self.cfg.links:
            l.base_areas = list(l.areas)
        self._load_subs()

    # --- Bretter automatisch anlegen ---
    def _load_auto(self) -> None:
        """Von der BBS selbst angelegte Bretter (stehen nicht in ftn.json) wieder bekannt machen."""
        try:
            data = json.loads(self.auto_file.read_text(encoding="utf-8")) if self.auto_file.exists() else {}
            descs = data.get("desc") or {}
            self._auto_desc = {k: {str(t).upper(): str(d)[:80] for t, d in (descs.get(k) or {}).items()} for k in ("m", "f")}
            self._auto = {"areas": {str(k).upper(): str(v) for k, v in (data.get("areas") or {}).items()},
                          "files": {str(k).upper(): str(v) for k, v in (data.get("files") or {}).items()},
                          "day": str(data.get("day", "")), "count": int(data.get("count", 0)),
                          "asked": {str(k): int(v) for k, v in (data.get("asked") or {}).items()},
                          "linked": {k: [str(t).upper() for t in v] for k, v in (data.get("linked") or {}).items()}}
        except (OSError, ValueError, AttributeError, TypeError):
            log.error("FTN: %s ist unlesbar, automatisch angelegte Bretter werden ignoriert", self.auto_file)
        for tag, local in self._auto["areas"].items():
            self.cfg.areas.setdefault(tag, {"area": local, "name": tag})
        for tag, local in self._auto["files"].items():
            self.cfg.tic_areas.setdefault(tag, {"area": local, "name": tag})

    def _save_auto(self) -> None:
        tmp = self.auto_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(self._auto, desc=self._auto_desc), indent=1), encoding="utf-8")
        os.replace(tmp, self.auto_file)
        self._auto_dirty = False

    # --- Beschreibungen der Bretter und Dateibereiche ---
    _DESC_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9_.&+!$'\-]{2,39})\s*[-:=]*\s+(\S.{2,}?)\s*$")
    _LIST_ROW = re.compile(r"^\s{2,}[^\s:]{3,40}\s{2,}\S")             # eingerückte Tabellenzeile, auch mit gemischter Schreibung

    def _default_desc(self, kind: str, tag: str) -> str:
        """Standardzeile mit dem Namen des Netzes (Anzeigename, Kurzname oder Domain; sonst FidoNet)."""
        domain = self.cfg.domain if (self.cfg.domain or "").lower() != "fidonet" else ""
        net = (self.cfg.title or self.name or domain or "FidoNet")[:40]
        return ("%s echo %s" if kind == "m" else "%s file area %s") % (net, tag)

    # Statuszeile einer AreaFix-Antwort auf +TAG („TAG ....... already linked“): keine Beschreibung
    _STATUS_TEXT = re.compile(r"^(already (un)?linked|(un)?linked|added|removed|not (found|linked|available)|rescanned\b.*)[ .!]*$", re.I)

    def _is_default_desc(self, kind: str, tag: str, text: str) -> bool:
        # auch frühere Zeilen (mit „FidoNet“ oder dem Kurznamen) zählen noch als Standard
        form = "%s echo %s" if kind == "m" else "%s file area %s"
        if self._STATUS_TEXT.match(text.lstrip(". ")):       # früher fälschlich übernommene Statuszeile
            return True
        return text in ("", form % ("FidoNet", tag), form % (self.name, tag), self._default_desc(kind, tag))

    def _wanted_desc(self, kind: str, tag: str) -> str:
        return self._auto_desc[kind].get(tag.upper(), "") or self._default_desc(kind, tag.upper())

    def _area_row(self, kind: str, tag: str):
        db = self.server.db
        if kind == "m":
            return db.area_by_echotag(tag)
        spec = self.cfg.tic_areas.get(tag.upper())
        return db.file_area_by_tag(str(spec.get("area") or tag.lower())) if spec else None

    def _set_desc(self, kind: str, tag: str, text: str) -> bool:
        """Beschreibung eines vorhandenen Bereichs eintragen, aber nur, wenn dort noch die Standardzeile oder nichts steht."""
        row = self._area_row(kind, tag)
        if row is None or not text:
            return False
        if not self._is_default_desc(kind, tag.upper(), row["description"]):
            return False                                      # vom Sysop geschrieben: nicht überschreiben
        self.server.db.update_area(kind, row["id"], description=text[:80])
        return True

    def learn_descriptions(self, kind: str, tag: str, text: str) -> None:
        """Beschreibung von einem Bereich merken (TIC-Feld Areadesc, Liste des Hubs) und, falls es den Bereich gibt, eintragen."""
        text = "".join(c for c in str(text) if c >= " ").strip()[:80]
        tag = tag.upper()
        text = re.sub(r"^\.{3,}\s*", "", text)                  # Führungspunkte
        if self._STATUS_TEXT.match(text):
            return
        if not text:
            return
        if self._auto_desc[kind].get(tag) == text:
            self._set_desc(kind, tag, text)                   # bekannt, aber im Bereich steht evtl. noch die alte Zeile
            return
        self._auto_desc[kind][tag] = text
        self._auto_dirty = True
        self._set_desc(kind, tag, text)

    # BBBS (Robot „BRoboCop“): `+TAG   (618:500/1) "Beschreibung`, die bis zum schließenden Anführungszeichen umbrechen kann
    _BBBS_ROW = re.compile(r"""^[ +]?([A-Za-z0-9][A-Za-z0-9_.&!$'\-]{2,39})\s+\(\d+:\d+/\d+(?:\.\d+)?(?:,[^)]*)?\)\s+"(.*)$""")

    # hpt/htick: `*SR  TAG ........ "Beschreibung"`, der Stern heißt „bei dir bestellt“
    _HPT_ROW = re.compile(r"""^([* ])[SRWM ]{0,5}\s+([A-Za-z0-9][A-Za-z0-9_.&!$'\-]{1,39})\s+\.+\s*"(.*?)"?\s*$""")

    # MBSE (Areamgr/Filemgr): `SR   TAG   Beschreibung` unter der Kopfzeile „Con  …  Description“; vorn stehen die Rechte
    _MBSE_HEAD = re.compile(r"^Con\s+(Message area|File tic)\s+Description\s*$", re.I)
    _MBSE_ROW = re.compile(r"^[ SRPC]{5}([A-Za-z0-9][A-Za-z0-9_.&!$'\-]{1,39})\s+(\S.*?)\s*$")

    _FULL_LIST = re.compile(r"\blist of (all|available) (file |echo )*(echo ?)?areas\b", re.I)

    def _learn_list(self, m: "Msg") -> None:
        """Antwort des AreaFix/FileFix des Hubs auf %LIST: Zeilen „TAG   Beschreibung“ merken."""
        head = " ".join(m.body[:4]).lower()                    # BRoboCop antwortet für beides: die Überschrift entscheidet
        kind = "f" if "file" in m.frm.lower() or re.search(r"\bfile ?(echo )?areas?\b", head) else "m"
        rows: List[Tuple[str, str, str]] = []
        lines = iter(m.body)
        groups = False                                         # MBSE: Übersicht der Gruppen („Group  Description“ … „Total: 1 group“)
        mbse = False
        for line in lines:
            if re.match(r"^\s*Group\s+Description\s*$", line):
                groups = True
            if groups:
                groups = not re.match(r"^\s*Total:\s*\d+\s+groups?\b", line, re.I)
                continue
            head_row = self._MBSE_HEAD.match(line)
            if head_row:
                mbse, kind = True, "f" if head_row.group(1).lower() == "file tic" else "m"
                continue
            if mbse:
                row = self._MBSE_ROW.match(line)
                if row:
                    rows.append((kind, row.group(1), row.group(2)))
                mbse = "available areas" not in line.lower()
                continue
            title = self._FULL_LIST.search(line)                # BBBS schickt Bretter- und Dateiliste in einer Antwort
            if title:
                what = title.group(0).lower()
                kind = "f" if "file" in what else "m" if "echo" in what else kind
            hpt = self._HPT_ROW.match(line)
            if hpt:
                star, tag, text = hpt.groups()
                linked = self._auto.setdefault("linked", {}).setdefault(kind, [])
                if (tag.upper() in linked) != (star == "*"):
                    linked.append(tag.upper()) if star == "*" else linked.remove(tag.upper())
                    self._auto_dirty = True
                rows.append((kind, tag, text))
                continue
            row = self._BBBS_ROW.match(line)
            if row:
                text = row.group(2).rstrip()
                while not text.endswith('"'):
                    more = next(lines, "")
                    if not more.startswith("    ") or self._BBBS_ROW.match(more):
                        break
                    text = (text + " " + more.strip()).strip()
                rows.append((kind, row.group(1), text[:-1] if text.endswith('"') else text))
                continue
            hit = self._DESC_LINE.match(line)
            if hit and any(c.isalpha() for c in hit.group(1)) and (
                    hit.group(1) == hit.group(1).upper() or self._LIST_ROW.match(line)):
                rows.append((kind, hit.group(1), hit.group(2)))
        # Eine vollständige Liste ersetzt die gemerkte, damit Weggefallenes verschwindet (mehrere Teile eines Durchlaufs addieren sich)
        if rows and len(self.cfg.links) == 1 and self._FULL_LIST.search(" ".join(m.body[:12])):
            for k in {r[0] for r in rows} - self._fresh_lists:
                self._auto_desc[k].clear()
                self._auto_dirty = True
                self._fresh_lists.add(k)
        for k, tag, text in rows:
            self.learn_descriptions(k, tag, text)
        n = len(rows)
        if n:
            log.info("FTN: %d Beschreibungen aus der Liste von %s gemerkt", n, m.frm)

    LIST_PAUSE = 7 * 86400                                   # höchstens einmal pro Woche und Gegenstelle nachfragen

    def _ask_list(self, link: Link, robot: str = "AreaFix") -> bool:
        """Die Bretterliste (%LIST) beim Hub bestellen: nur sie liefert die Beschreibungen. Geht beim nächsten Abruf raus."""
        if not (link.netmail and link.uplink_password):
            return False
        asked = self._auto.setdefault("asked", {})
        key = "%s %s" % (robot, link.address)
        if time.time() - asked.get(key, 0) < self.LIST_PAUSE:
            return False
        user = self.server.db.get_user_by_handle(self.server.config.sysop_name)
        if user is None:
            return False
        self.server.db.add_netmail_out(user["id"], robot, str(link.address), link.uplink_password[:71], "%LIST")
        asked[key] = int(time.time())
        self._save_auto()
        log.info("FTN: Bretterliste bei %s (%s) bestellt, wegen der Beschreibungen", link.address, robot)
        return True

    def _auto_local(self, tag: str, files: bool = False) -> str:
        """Ein freies Kürzel für das neue Brett (oder den Dateibereich): höchstens 20 Zeichen aus a-z, 0-9, _ und -."""
        db = self.server.db
        taken = db.file_area_tag_exists if files else db.area_tag_exists
        base = re.sub(r"[^a-z0-9_\-]", "_", tag.lower())[:20] or "echo"
        if not taken(base):
            return base
        for i in range(2, 100000):
            suffix = str(i)
            cand = base[:20 - len(suffix)] + suffix
            if not taken(cand):
                return cand
        raise ValueError("kein freies Kürzel für %s" % tag)

    def folder_name(self) -> str:
        """Name des Ordners im Nachrichten- und Dateibaum: der Anzeigename, sonst der Kurzname, beim Hauptnetz die Domain."""
        return (self.cfg.title or self.cfg.name or self.cfg.domain or "FidoNet")[:40]

    def _sync_folder(self) -> None:
        """Der Ordner des Netzes im Nachrichten- und Dateibaum heißt wie der Anzeigename (sonst der Kurzname). Ändert sich der Name,
        wird der Ordner mit seinen Brettern umbenannt; wie er bisher hieß, steht in `.folder` im Datenordner des Netzes."""
        mark = self.nodelist_dir.parent / ".folder"
        want = self.folder_name()
        try:
            prev = mark.read_text(encoding="utf-8").strip() or self.name or self.cfg.domain or "FidoNet"
        except OSError:
            prev = self.name or self.cfg.domain or "FidoNet"      # ältere Datenordner: der Ordner hieß wie das Netz
        if prev != want:
            self._rename_folder(prev, want)
        try:
            mark.write_text(want, encoding="utf-8")
        except OSError:
            pass

    def _folder_desc(self) -> str:
        """Beschreibung des Netz-Ordners: nennt das Netz selbst (früher stand bei jedem Netz „FidoNet“)."""
        return "%s network" % self.folder_name()

    def _describe_folders(self) -> None:
        """Die alte Zeile „FidoNet“ am Ordner des Netzes ersetzen; eine eigene Beschreibung bleibt."""
        db, name = self.server.db, self.folder_name()
        for r in db.conn.execute("SELECT id FROM folders WHERE parent_id IS NULL AND name=? AND description='FidoNet'", (name,)).fetchall():
            db.update_folder(r[0], description=self._folder_desc())

    def _sort_once(self) -> None:
        """Einmal je Netz: die schon angelegten Bretter und Dateibereiche des Netz-Ordners alphabetisch ordnen (sie standen in der
        Reihenfolge des Eintreffens). Danach hält `_auto_folder` die Ordnung, solange niemand sie von Hand ändert."""
        mark = self.nodelist_dir.parent / ".sorted"
        if mark.exists() or not self.cfg.auto_folder:
            return
        db, name = self.server.db, self.folder_name()
        for kind in ("m", "f"):
            row = db.conn.execute("SELECT id FROM folders WHERE kind=? AND parent_id IS NULL AND name=?", (kind, name)).fetchone()
            if row:
                db.sort_folder_by_name(kind, row[0])
        try:
            mark.write_text("1", encoding="utf-8")
        except OSError:
            pass

    def _auto_folder(self, kind: str, area_id: int) -> None:
        """Den neuen Bereich in den Ordner „<Netzname>“ legen (wird bei Bedarf angelegt)."""
        if not self.cfg.auto_folder:
            return
        db = self.server.db
        name = self.folder_name()
        row = db.conn.execute("SELECT id FROM folders WHERE kind=? AND parent_id IS NULL AND name=?", (kind, name)).fetchone()
        folder = row[0] if row else db.create_folder(kind, None, name, self._folder_desc())
        tidy = db.folder_is_alphabetical(kind, folder)          # nur wenn die Reihenfolge nicht von Hand geändert wurde
        db.move_area(kind, area_id, folder)
        if tidy:
            db.sort_folder_by_name(kind, folder)

    def _auto_budget(self) -> bool:
        """Darf heute noch ein Bereich automatisch angelegt werden? Zählt Bretter und Dateibereiche zusammen."""
        today = time.strftime("%Y-%m-%d")
        if self._auto["day"] != today:
            self._auto["day"], self._auto["count"] = today, 0
        if self._auto["count"] >= self.cfg.auto_daily:
            if not self._auto_warned:
                log.warning("FTN: Tageslimit von %d neuen Bereichen erreicht, weitere werden heute nicht angelegt", self.cfg.auto_daily)
                self._auto_warned = True
            return False
        return True

    def _auto_allowed(self, link: Link, tag: str) -> bool:
        return bool(link.host or link.use_nodelist) and bool(AUTO_TAG_RE.match(tag)) and any(
            fnmatch.fnmatchcase(tag, p) for p in self.cfg.auto_patterns)

    def auto_file_area(self, link: Link, tag: str, desc: str = "") -> Optional[str]:
        """Für einen neuen TIC-Bereich von einem eigenen Uplink einen Dateibereich anlegen. Gibt das lokale Kürzel zurück."""
        cfg, db = self.cfg, self.server.db
        tag = tag.upper()
        if not cfg.auto_files or self._retrying or not self._auto_allowed(link, tag):
            return None
        spec = cfg.tic_areas.get(tag)
        if spec is None:
            if not self._auto_budget():
                return None
            local = self._auto_local(tag, files=True)
            db.create_file_area(local, tag, desc or self._wanted_desc("f", tag), read_level=0, download_level=10, upload_level=255)
            self._auto_folder("f", db.file_area_by_tag(local)["id"])
            spec = cfg.tic_areas[tag] = {"area": local, "name": tag}
            self._auto["files"][tag] = local
            self._auto["count"] += 1
            self._auto_dirty = True
            log.info("FTN: neuer Dateibereich %s (%s) von %s angelegt", local, tag, link.address)
            if not desc and not self._auto_desc["f"].get(tag):
                self._ask_list(link, "FileFix")
        if not link.receives(tag):
            link.tic_add.append(tag)
            self._subs_dirty.add(link.key)
        return str(spec.get("area") or tag.lower())

    def _auto_board(self, link: Link, tag: str) -> bool:
        """Für ein neues Echo von einem eigenen Uplink ein Brett anlegen und beim Uplink eintragen. True, wenn danach alles da ist."""
        cfg, db = self.cfg, self.server.db
        if not cfg.auto_boards or not self._auto_allowed(link, tag):
            return False                                    # nur Gegenstellen, die wir selbst anrufen, nie Downlinks
        # Auch beim erneuten Prüfen zurückgehaltener Post: Wer das automatische Anlegen einschaltet, will, dass Wartendes ein Brett bekommt.
        if tag not in cfg.areas:
            existing = db.area_by_echotag(tag)
            if existing is not None:                         # Brett gibt es schon (von Hand), nur bekannt machen
                cfg.areas[tag] = {"area": existing["tag"], "name": existing["name"]}
            else:
                if not self._auto_budget():
                    return False
                local = self._auto_local(tag)
                db.create_area(local, tag, self._wanted_desc("m", tag))
                area = db.area_by_tag(local)
                db.set_echotag(area["id"], tag)
                self._auto_folder("m", area["id"])
                cfg.areas[tag] = {"area": local, "name": tag}
                self._auto["areas"][tag] = local
                self._auto["count"] += 1
                self._auto_dirty = True
                log.info("FTN: neues Brett %s (%s) von %s angelegt", local, tag, link.address)
                if not self._auto_desc["m"].get(tag):
                    self._ask_list(link)                     # Beschreibungen beim Hub holen
            if self.name and getattr(self.server, "ftn", None) is not None:
                self.server.ftn.foreign_tags.add(tag)        # gehört diesem Netz, nicht dem Hauptnetz
        if tag not in link.areas:
            link.areas.append(tag)
            self._subs_dirty.add(link.key)
        self._area_cache.pop(tag, None)
        return True

    def _flush_auto(self) -> None:
        if self._auto_dirty:
            self._save_auto()
        if self._subs_dirty:
            try:
                subs = json.loads(self.subs_file.read_text(encoding="utf-8")) if self.subs_file.exists() else {}
            except (OSError, ValueError):
                subs = {}
            for l in self.cfg.links:
                if l.key in self._subs_dirty:
                    self._write_subs(subs, l)
            self._subs_dirty = set()

    # --- Abonnements (AreaFix) ---
    def _load_subs(self) -> None:
        try:
            subs = json.loads(self.subs_file.read_text(encoding="utf-8")) if self.subs_file.exists() else {}
        except (OSError, ValueError):
            log.error("FTN: %s ist unlesbar, Abos werden ignoriert", self.subs_file)
            subs = {}
        for l in self.cfg.links:
            s = subs.get(l.key) or {}
            drop = {str(x).upper() for x in s.get("remove", [])}
            l.areas = [a for a in l.base_areas if a not in drop] + [
                str(a).upper() for a in s.get("add", []) if str(a).upper() not in l.base_areas]
            l.tic_add = [str(x).upper() for x in s.get("tic_add", [])]
            l.tic_remove = [str(x).upper() for x in s.get("tic_remove", [])]

    def set_subscriptions(self, link: Link, areas: List[str]) -> None:
        link.areas = list(dict.fromkeys(areas))
        try:
            subs = json.loads(self.subs_file.read_text(encoding="utf-8")) if self.subs_file.exists() else {}
        except (OSError, ValueError):
            subs = {}
        self._write_subs(subs, link)

    def _write_subs(self, subs: Dict, link: Link) -> None:
        subs[link.key] = {"add": [a for a in link.areas if a not in link.base_areas],
                          "remove": [a for a in link.base_areas if a not in link.areas]}
        for key, value in (("tic_add", link.tic_add), ("tic_remove", link.tic_remove)):
            if value:
                subs[link.key][key] = value
        tmp = self.subs_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(subs, indent=2), encoding="utf-8")
        os.replace(tmp, self.subs_file)

    # --- Netze ---
    def all(self) -> List["FtnManager"]:
        return [self] + self.nets

    def all_links(self) -> List[Link]:
        return [l for m in self.all() for l in m.cfg.links]

    def owner(self, link: Link) -> "FtnManager":
        return next((m for m in self.all() if any(x is link for x in m.cfg.links)), self)

    def manager_for(self, addr: Addr) -> Tuple["FtnManager", Optional[Link]]:
        for m in self.all():
            link = m.link_for(addr)
            if link is not None:
                return m, link
        return self, None

    def for_zone(self, zone: int) -> "FtnManager":
        return next((m for m in self.nets if m.cfg.address.zone == zone), self)

    def _owns_tag(self, tag: str) -> bool:
        return tag in self.cfg.areas if self.name else tag not in self.foreign_tags

    def needs_real_name(self, tag: str) -> bool:
        """Verlangt das Netz dieses Echos den echten Namen?"""
        tag = tag.upper()
        return any(m.cfg.enabled and m.cfg.real_names and m._owns_tag(tag) for m in [self] + self.nets)

    def _owns_zone(self, zone: int) -> bool:
        return zone == self.cfg.address.zone if self.name else zone not in self.foreign_zones

    # --- Hilfen ---
    def link_for(self, addr: Addr) -> Optional[Link]:
        for l in self.cfg.links:
            if (l.address.zone, l.address.net, l.address.node) == (addr.zone, addr.net, addr.node):
                return l
        return None

    def out_dir(self, link: Link) -> Path:
        d = self.outbound / link.key
        d.mkdir(parents=True, exist_ok=True)
        return d

    def outbound_files(self, link: Link, held: bool = False) -> List[Path]:
        """Was an diesen Link geht. `held`: auch was „Hold“ ist, also nur abgeholt wird, wenn er uns anruft."""
        dirs = [self.out_dir(link)] + ([self.out_dir(link) / "hold"] if held else [])
        return sorted(p for d in dirs if d.is_dir() for p in d.iterdir() if p.is_file() and not p.is_symlink())

    def direct_link(self, dest: Addr) -> Optional[Link]:
        """Der Link, der selbst diese Adresse ist (und Netmail führt), sonst None."""
        return next((l for l in self.cfg.links if l.netmail and
                     (l.address.zone, l.address.net, l.address.node) == (dest.zone, dest.net, dest.node)), None)

    def ensure_areas(self) -> None:
        db = self.server.db
        for tag, spec in self.cfg.areas.items():
            local = str(spec.get("area") or tag.lower())
            if not re.match(r"^[A-Za-z0-9_\-]{1,20}$", local):
                log.error("FTN: ungültiger Bereichsname %r", local)
                continue
            area = db.area_by_tag(local)
            if area is None:
                db.create_area(local, str(spec.get("name") or tag), self._default_desc("m", tag))
                area = db.area_by_tag(local)
                self._auto_folder("m", area["id"])              # wie automatisch angelegte: in den Ordner des Netzes
            if area["echotag"].upper() != tag:
                db.set_echotag(area["id"], tag)
            wanted = self._wanted_desc("m", tag)
            if area["description"] != wanted and self._is_default_desc("m", tag, area["description"]):
                db.update_area("m", area["id"], description=wanted[:80])
        self._ask_for_missing()

    def _ask_for_missing(self) -> None:
        if not self.cfg.auto_boards:
            return
        db = self.server.db
        for link in self.cfg.links:
            for tag in link.areas:
                row = db.area_by_echotag(tag)
                if row and not self._auto_desc["m"].get(tag) and self._is_default_desc("m", tag, row["description"]):
                    self._ask_list(link)
                    break

    def _rename_folder(self, old: str, new: str) -> None:
        db = self.server.db
        for kind in ("m", "f"):
            row = db.conn.execute("SELECT id FROM folders WHERE kind=? AND parent_id IS NULL AND name=?", (kind, old)).fetchone()
            clash = db.conn.execute("SELECT 1 FROM folders WHERE kind=? AND parent_id IS NULL AND name=?", (kind, new)).fetchone()
            if row and not clash:
                db.update_folder(row[0], name=new)

    def _follow_renamed_nets(self) -> None:
        """Wurde ein weiteres Netz umbenannt, ziehen Daten (Abos, automatische Bretter, Nodelist) und der Ordner im Nachrichtenbaum mit.
        Erkannt wird das Netz an seinen Uplinks: Dieselbe Adresse im alten Datenordner (Abos oder Merkdatei `.links`) gehört demselben Netz."""
        base = self.server.base_dir / "data" / "ftn" / "nets"
        if not base.is_dir():
            return
        active = {n.name for n in self.cfg.networks}
        db = self.server.db
        for net in self.cfg.networks:
            new = base / net.name
            if new.is_dir() and any(f.is_file() for f in new.rglob("*")):
                continue                                         # das Netz hat schon Daten unter seinem Namen
            mine = {l.key for l in net.links}
            for old in sorted(p for p in base.iterdir() if p.is_dir() and p.name not in active):
                keys = set()
                for fname in ("subscriptions.json", ".links"):
                    try:
                        raw = (old / fname).read_text(encoding="utf-8")
                        keys |= set(json.loads(raw)) if fname.endswith(".json") else set(raw.split())
                    except (OSError, ValueError, TypeError):
                        pass
                if not (mine & keys):
                    continue
                try:
                    if new.is_dir():
                        shutil.rmtree(new)                       # nur leere Ordner, ohne Dateien
                    old.rename(new)
                except OSError:
                    log.exception("FTN: Datenordner %s konnte nicht nach %s verschoben werden", old.name, new.name)
                    break
                log.info("FTN: Netz umbenannt, Daten von %s nach %s verschoben", old.name, net.name)
                if not (new / ".folder").exists():
                    try:
                        (new / ".folder").write_text(old.name, encoding="utf-8")      # so hieß der Ordner im Nachrichtenbaum bisher
                    except OSError:
                        pass
                break

    async def start(self) -> None:
        if self.cfg.address is None or not (self.cfg.enabled if self.name else self.cfg.any_enabled()):
            return
        if self.cfg.enabled:
            self.ensure_areas()
            if self.cfg.tic_enabled:
                self.tic.ensure_areas()
        self.reload_nodelist()
        if not self.name:
            self._follow_renamed_nets()
            self._sync_folder()
            self._describe_folders()
            self._sort_once()
        for net in self.cfg.networks:
            sub = FtnManager(self.server, net)
            sub._sync_folder()
            sub._describe_folders()
            sub._sort_once()
            sub.root = self
            self.nets.append(sub)
            self.foreign_tags.update(net.areas)
            self.foreign_zones.add(net.address.zone)
        for sub in self.nets:
            await sub.start()
        if self.cfg.binkp_port and not self.name:
            from . import binkp
            self._binkp = await binkp.start_server(self)
        if self.cfg.binkp_tls_port and not self.name:
            from . import binkp
            self._binkp_tls = await binkp.start_tls_server(self)
        self._task = asyncio.ensure_future(self._loop())
        log.info("FTN aktiv: %s, %d Link(s)", self.cfg.address, len(self.cfg.links))

    async def stop(self) -> None:
        for sub in self.nets:
            await sub.stop()
        if self._task:
            self._task.cancel()
        for task in list(self._crash_tasks):
            task.cancel()
        for srv in (self._binkp, self._binkp_tls):
            if srv:
                srv.close()
                await srv.wait_closed()

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(30)
            try:
                now = time.time()
                self.reload_nodelist()
                if self.cfg.enabled:
                    self.tic.hatch()
                for link in self.cfg.links:
                    if self.endpoint(link) and link.poll_minutes and now >= self._due.get(link.key, 0):
                        self._due[link.key] = now + link.poll_minutes * 60
                        control.remember_next(self.server.base_dir, link.address, self._due[link.key])
                        await self.poll(link)
                if any(self.inbound.iterdir()):
                    await self.toss()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("FTN-Schleife")

    # --- Nodelist ---
    def reload_nodelist(self, force: bool = False) -> str:
        """Lädt die neueste Datei aus data/ftn/nodelist, wenn sie neu oder geändert ist. Gibt eine Statuszeile zurück."""
        path = find_latest(self.nodelist_dir, self.cfg.nodelist)
        if path is None:
            return "no nodelist file"
        st = path.stat()
        key = (path.name, st.st_mtime, st.st_size)
        if key == self._nl_key and not force:
            return "unchanged"
        self._nl_key = key
        try:
            nl = Nodelist.load(path)
        except (NodelistError, OSError) as exc:
            log.error("Nodelist %s unbrauchbar: %s", path.name, exc)
            return "error: %s" % exc
        if nl.crc_ok is False:
            log.warning("Nodelist %s: CRC stimmt nicht mit der Kopfzeile überein", path.name)
        self.nodelist = nl
        log.info("Nodelist geladen: %s, %d Knoten", path.name, len(nl))
        return "loaded %s (%d nodes)" % (path.name, len(nl))

    def all_nodes(self) -> Optional[Nodelist]:
        """Die Nodelisten aller Netze zusammen (für den Browser)."""
        managers = self.all()
        return merged([m.nodelist for m in managers if m.nodelist is not None], [m.nodelist_dir for m in managers])

    def endpoint(self, link: Link) -> Optional[Tuple[str, int]]:
        """Wohin verbinden? Eingetragener Host, sonst (bei use_nodelist) Adresse und Port aus der Nodelist."""
        if link.host:
            return link.host, link.port
        if link.use_nodelist and self.nodelist is not None:
            node = self.nodelist.get(link.address.zone, link.address.net, link.address.node)
            if node is not None and not node.down:
                return node.inet()
        return None

    def _accept_nodelist(self, path: Path, res: Dict[str, int]) -> None:
        """Eine per BinkP gelieferte NODELIST.nnn übernehmen - nur, wenn sie sich lesen lässt und die CRC stimmt."""
        try:
            nl = Nodelist.load(path)
            if nl.crc_ok is not True:
                raise NodelistError("CRC missing or wrong")
        except (NodelistError, OSError) as exc:
            log.warning("FTN: eingegangene Nodelist %s abgelehnt: %s", path.name, exc)
            res["bad"] += 1
            shutil.move(str(path), str(self.bad / ("%d_%s" % (time.time(), path.name))))
            return
        os.replace(path, self.nodelist_dir / path.name)
        prune(self.nodelist_dir)                            # je Liste nur die letzten vier behalten
        res["nodelist"] += 1
        self.server.audit("ftn: new nodelist %s (%d nodes)" % (path.name, len(nl)))
        self.reload_nodelist(force=True)

    def _accept_nodediff(self, path: Path, res: Dict[str, int]) -> None:
        """Eine per BinkP gelieferte NODEDIFF.nnn auf die aktuelle Nodelist anwenden (nur mit stimmender CRC der neuen Liste)."""
        try:
            target, nl, again = nodediff.apply_file(self.nodelist_dir, self.cfg.nodelist, path)
        except (NodelistError, OSError) as exc:
            log.warning("FTN: eingegangene Nodediff %s abgelehnt: %s", path.name, exc)
            res["bad"] += 1
            shutil.move(str(path), str(self.bad / ("%d_%s" % (time.time(), path.name))))
            return
        path.unlink(missing_ok=True)
        if not again:
            res["nodelist"] += 1
            self.server.audit("ftn: nodediff %s applied -> %s (%d nodes)" % (path.name, target.name, len(nl)))
            self.reload_nodelist(force=True)

    # --- Tosser ---
    def _sort_tics(self) -> None:
        """Ein Hub mit mehreren Netzen schickt in einer Sitzung auch TIC-Dateien der anderen Netze mit:
        sie samt Datei in den Eingang des Netzes legen, zu dem der Absender gehört."""
        nets = [m for m in self.all() if m.cfg.enabled and m.cfg.tic_enabled]
        for m in nets:
            for p in sorted(m.inbound.glob("*")):
                if p.suffix.lower() == ".tic" and p.is_file() and not p.is_symlink():
                    try:
                        m.tic.hand_over(p, nets)
                    except (OSError, ValueError):
                        log.exception("TIC %s", p.name)

    async def toss(self) -> Dict[str, int]:
        async with self._lock:
            self.root._sort_tics()                           # auch wenn nur dieses Netz einsortiert (nach einem Anruf)
            res = await self._toss()
        for sub in self.nets:
            for key, value in (await sub.toss()).items():
                res[key] += value
        return res

    async def _toss(self) -> Dict[str, int]:
        res = toss_result()
        if not self.cfg.enabled:
            return res                                       # Eingang bleibt liegen, bis das Netz wieder an ist
        self._dropped_tags = {}
        self._warned_full = False
        self._fresh_lists = set()
        self._auto_warned = False
        self._area_cache = {}
        try:
            await self._toss_files(res)
        finally:
            self._flush_forwarded()
            self._flush_auto()
        if res["dropped"]:
            top = ", ".join("%s (%d)" % kv for kv in sorted(self._dropped_tags.items(), key=lambda kv: -kv[1])[:12])
            log.info("FTN: %d Nachricht(en) für Echos ohne Brett verworfen (große Bündel): %s", res["dropped"], top)
            self._write_dropped_index()
        if res["packets"] or res["bad"] or res["dropped"]:
            log.info("toss: %s", res)
            self.server.audit("ftn toss: %s" % res)
        if res["packets"]:
            from .events import signal_if_wanted
            signal_if_wanted(self.server.base_dir, "mail.in")
        return res

    def _flush_forwarded(self) -> None:
        pending, self._fwd = self._fwd, {}
        for link in self.cfg.links:
            items = pending.get(link.key) or []
            for i in range(0, len(items), 500):
                self._write_outbound(link, items[i:i + 500])

    async def _toss_files(self, res: Dict[str, int]) -> None:
        if self.cfg.tic_enabled:
            self.tic.process(res)
        self._prune_old()
        await self._retry_held(res)
        for path in sorted(self.inbound.iterdir()):
            if not path.is_file() or path.is_symlink() or path.name.endswith(".part"):
                continue
            if path.suffix.lower() == ".tic" and self.cfg.tic_enabled:
                continue                                              # wartet noch auf seine Datei
            if self.cfg.freq_enabled and self.freq.claim(path):
                res["freq"] += 1
                continue
            if self.cfg.nodelist_accept_inbound and re.match(r"^nodelist\.(z\d\d|\d{3}|zip)$", path.name, re.I):
                self._accept_nodelist(path, res)
                continue
            if self.cfg.nodelist_accept_inbound and re.match(r"^nodediff\.(z\d\d|\d{3}|zip)$", path.name, re.I):
                self._accept_nodediff(path, res)
                continue
            try:
                big = path.stat().st_size > BIG_BUNDLE
                mode = self.cfg.unknown_echoes
                self._drop_mode = mode == "drop" or (mode == "auto" and big)
                slice_start = time.monotonic()
                bundle = self._is_zip(path)
                skipped: List[str] = []
                for name, data, error in self._iter_packets(path):
                    if error:
                        self._skip_packet(path, name, error, None, res, skipped)
                        continue
                    try:
                        self._toss_packet(name, data, res)
                    except (PacketError, struct.error, ValueError, IndexError) as exc:
                        # In einem Bündel macht ein kaputtes Paket nicht alle anderen wertlos; Fehler, die für die ganze Datei
                        # gelten (unbekannter Absender, falsches Passwort), lassen sie dagegen als Ganzes scheitern.
                        if not bundle or str(exc).startswith(WHOLE_FILE_ERRORS):
                            raise
                        self._skip_packet(path, name, str(exc), data, res, skipped)
                    if time.monotonic() - slice_start > 0.05:          # BBS-Sitzungen nicht blockieren
                        await asyncio.sleep(0)
                        slice_start = time.monotonic()
                if skipped:
                    log.warning("FTN: %s: %d kaputte Pakete übersprungen, der Rest wurde verarbeitet", path.name, len(skipped))
                path.unlink()
            except (PacketError, zipfile.BadZipFile, ValueError) as exc:
                if self.cfg.tic_enabled and path.suffix.lower() != ".req" and time.time() - path.stat().st_mtime < 7200:
                    continue                                          # vielleicht gehört sie zu einer TIC, die noch kommt
                if self._not_mail(path, exc):
                    log.info("FTN: %s ist keine Post (%s), abgelegt unter %s", path.name,
                             "TIC-Datei, TIC ist ausgeschaltet" if path.suffix.lower() == ".tic" else exc, self.other)
                    res["other"] += 1
                    shutil.move(str(path), str(self.other / ("%d_%s" % (time.time(), path.name))))
                    continue
                log.warning("FTN: %s ist unbrauchbar: %s", path.name, exc)
                res["bad"] += 1
                shutil.move(str(path), str(self.bad / ("%d_%s" % (time.time(), path.name))))

    @staticmethod
    def _filed_at(path: Path) -> float:
        """Wann die Datei bei uns abgelegt wurde. Das steht als `<Sekunden>_` vor dem Namen; der Änderungszeitpunkt taugt nicht,
        weil BinkP ihn auf den Zeitpunkt des Absenders setzt (alte Dateien des Hubs wären sonst sofort wieder weg)."""
        m = re.match(r"^(\d{9,11})_", path.name)
        return float(m.group(1)) if m else path.stat().st_mtime

    @staticmethod
    def _is_zip(path: Path) -> bool:
        with open(path, "rb") as f:
            return f.read(2) == b"PK"

    SAMPLE_BAD_PACKETS = 3                              # so viele kaputte Pakete je Bündel zur Untersuchung aufheben

    def _skip_packet(self, path: Path, name: str, why: str, data, res: Dict[str, int], skipped: List[str]) -> None:
        res["bad"] += 1
        skipped.append(name)
        if len(skipped) <= 5:
            log.warning("FTN: %s: Paket %s übersprungen: %s", path.name, name, why)
        if data is not None and len(skipped) <= self.SAMPLE_BAD_PACKETS and len(data) <= 1024 * 1024:
            try:
                (self.bad / ("%s-%s" % (NAME_SAFE.sub("_", path.name), NAME_SAFE.sub("_", name)))).write_bytes(data)
            except OSError:
                pass

    @staticmethod
    def _not_mail(path: Path, exc: Exception) -> bool:
        """Eine Datei, die gar kein Nachrichtenpaket ist (TIC-Steuerdatei, Knotenliste, sonstige Datei), kein echter Fehler."""
        if path.suffix.lower() == ".req":
            return False                                              # eine abgelehnte Dateianforderung bleibt ein Fall für „bad“
        if path.suffix.lower() == ".tic":
            return True
        return isinstance(exc, PacketError) and str(exc).startswith(("unsupported packet type", "packet too short"))

    # --- Post für Echos, die es bei uns noch nicht gibt -------------------------------------------
    HELD_MAX_FILES = 5000
    HELD_MAX_BYTES = 256 * 1024 * 1024
    KEEP_DAYS = 30

    def _hold(self, name: str, data: bytes) -> bool:
        """Ein Paket mit Nachrichten für unbekannte Echos aufheben, bis ein Brett dafür eingerichtet ist."""
        files = [p for p in self.held.glob("*.pkt")]
        total = sum(p.stat().st_size for p in files if p.exists())
        if len(files) >= self.HELD_MAX_FILES or total + len(data) > self.HELD_MAX_BYTES:
            return False
        target = self.held / ("%s.pkt" % hashlib.sha1(data).hexdigest()[:20])
        if not target.exists():
            tmp = target.with_suffix(".part")
            tmp.write_bytes(data)
            os.replace(str(tmp), str(target))
        return True

    def _held_signature(self) -> str:
        """Ändert sich, sobald sich Bretter oder abonnierte Echos ändern: dann lohnt ein neuer Versuch."""
        rows = self.server.db.conn.execute("SELECT echotag FROM msg_areas WHERE echotag!='' ORDER BY echotag").fetchall()
        parts = [",".join(r[0].upper() for r in rows),
                 "auto=%d|%s" % (bool(self.cfg.auto_boards), ",".join(self.cfg.auto_patterns))]    # Einschalten oder Muster ändern: neuer Versuch
        parts += ["%s=%s" % (l.address, ",".join(sorted(l.areas))) for l in sorted(self.cfg.links, key=lambda l: str(l.address))]
        return hashlib.sha1("|".join(parts).encode()).hexdigest()

    async def _retry_held(self, res: Dict[str, int]) -> None:
        files = sorted(self.held.glob("*.pkt"))
        index = self.held / "index.json"
        if not files:
            if index.exists():
                index.unlink()
            return
        sig_file = self.held / ".sig"
        sig = self._held_signature()
        if sig_file.exists() and sig_file.read_text() == sig:
            return
        self._held_tags = {}
        self._area_cache = {}
        before, packets, dupes, held_n, bad_n = res["echo"], res["packets"], res["dupes"], res["held"], res["bad"]
        self._retrying = True
        slice_start = time.monotonic()
        try:
            for p in files:
                try:
                    data = p.read_bytes()
                    self._held_hit = False
                    self._toss_packet(p.name, data, res, keep=False)
                except (PacketError, ValueError, OSError) as exc:
                    log.warning("FTN: zurückgehaltenes Paket %s ist unbrauchbar: %s", p.name, exc)
                    shutil.move(str(p), str(self.bad / ("%d_%s" % (time.time(), p.name))))
                    continue
                if not self._held_hit:
                    p.unlink()
                if time.monotonic() - slice_start > 0.05:
                    await asyncio.sleep(0)
                    slice_start = time.monotonic()
        finally:
            self._retrying = False
        self._area_cache = {}
        res["packets"], res["dupes"], res["held"], res["bad"] = packets, dupes, held_n, bad_n    # nur neu einsortierte Echos zählen
        sig_file.write_text(sig)
        self._write_held_index()
        left = len(list(self.held.glob("*.pkt")))
        log.info("FTN: zurückgehaltene Post neu geprüft: %d Nachrichten einsortiert, %d Pakete warten weiter", res["echo"] - before, left)

    def _write_dropped_index(self) -> None:
        """Wie viele Nachrichten je Echo ohne Brett verworfen wurden (summiert über alle Durchgänge), für die Oberfläche."""
        p = self.held / "dropped.json"
        try:
            total = {}
            try:
                total = {str(k): int(v) for k, v in json.loads(p.read_text()).items()}
            except (OSError, ValueError, AttributeError, TypeError):
                pass
            for k, v in self._dropped_tags.items():
                total[k] = total.get(k, 0) + v
            if len(total) > 500:                                    # nur die häufigsten behalten
                total = dict(sorted(total.items(), key=lambda kv: -kv[1])[:500])
            p.write_text(json.dumps(total, sort_keys=True))
        except OSError:
            pass

    def _write_held_index(self) -> None:
        try:
            (self.held / "index.json").write_text(json.dumps(self._held_tags, sort_keys=True))
        except OSError:
            pass

    def _prune_old(self) -> None:
        """Zurückgehaltene Post und abgelegte Dateien nach KEEP_DAYS Tagen löschen (höchstens einmal pro Stunde)."""
        now = time.time()
        if now - self._pruned < 3600:
            return
        self._pruned = now
        limit = now - self.KEEP_DAYS * 86400
        for d in (self.held, self.other):
            for p in d.iterdir():
                try:
                    if p.is_file() and not p.name.startswith(".") and p.name not in ("index.json", "dropped.json") and self._filed_at(p) < limit:
                        p.unlink()
                except OSError:
                    pass

    @staticmethod
    def _iter_packets(path: Path):
        """Die Pakete einer Datei, eines nach dem anderen: ein ZIP-Bündel wird nie ganz in den Speicher geladen, damit auch
        Bündel von mehreren hundert MB (Rückstau bei einem Hub) gehen. Größen und Packverhältnis werden vorab geprüft."""
        if FtnManager._is_zip(path):                                # ZIP-Bündel (ArcMail)
            with zipfile.ZipFile(path) as z:
                entries = [i for i in z.infolist() if i.filename.lower().endswith(".pkt") and not i.is_dir()]
                if sum(i.file_size for i in entries) > BUNDLE_MAX_BYTES:
                    raise PacketError("bundle too large")
                for info in entries:
                    short = os.path.basename(info.filename)
                    if info.file_size > MAX_PACKET:
                        yield short, None, "packet too large (%d bytes)" % info.file_size
                        continue
                    if info.file_size > 1024 * 1024 and info.file_size > max(1, info.compress_size) * BUNDLE_MAX_RATIO:
                        yield short, None, "suspiciously packed (ratio over %d:1)" % BUNDLE_MAX_RATIO
                        continue
                    try:
                        data = z.read(info)
                    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, OSError) as exc:
                        yield short, None, "unreadable entry: %s" % str(exc)[:60]
                        continue
                    yield short, data, ""
            return
        if path.stat().st_size > MAX_PACKET:
            raise PacketError("file too large")
        yield path.name, path.read_bytes(), ""

    def _toss_packet(self, name: str, data: bytes, res: Dict[str, int], keep: bool = True) -> None:
        db, cfg = self.server.db, self.cfg
        self._held_hit = False
        self._unrouted = 0
        self._pending_tags = {}
        orig, dest, pw, msgs = read_packet(data)
        link = self.link_for(orig)
        if link is None:
            raise PacketError("packet from unknown node %s" % orig)
        if link.packet_password and pw != link.packet_password:
            raise PacketError("wrong packet password from %s" % orig)
        if (dest.zone, dest.net, dest.node) != (cfg.address.zone, cfg.address.net, cfg.address.node):
            raise PacketError("packet addressed to %s, not to us" % dest)
        res["packets"] += 1
        for m in msgs:
            ident = m.msgid or "h:" + hashlib.sha1(("%s|%s|%s|%s" % (m.orig, m.frm, m.subject, "\n".join(m.body))).encode(
                "utf-8", "replace")).hexdigest()
            if m.area:
                self._toss_echo(link, m, ident, res)
            else:
                self._toss_netmail(link, m, ident, res)
        if self._held_hit and keep and not self._hold(name, data):
            res["dropped"] += self._unrouted                                      # Ablage voll
            for tag, n in self._pending_tags.items():
                self._dropped_tags[tag] = self._dropped_tags.get(tag, 0) + n
            if not self._warned_full:
                self._warned_full = True
                log.warning("FTN: Zurückgehaltene Post ist voll, weitere Post für unbekannte Echos wird verworfen")
        if self._held_hit and keep:
            self._write_held_index()
        self._pending_tags = {}

    def _created(self, m: Msg) -> int:
        return min(parse_ftn_date(m.date), int(time.time()))

    def _toss_echo(self, link: Link, m: Msg, ident: str, res: Dict[str, int]) -> None:
        db = self.server.db
        key = m.area.upper()
        if key not in self._area_cache:
            self._area_cache[key] = db.area_by_echotag(m.area)
        area = self._area_cache[key]
        if (area is None or m.area not in link.areas) and self._auto_board(link, key):
            area = self._area_cache[key] = db.area_by_echotag(m.area)
        if area is None or m.area not in link.areas:
            tag = key
            if self._drop_mode and not self._retrying:
                res["dropped"] += 1
                self._dropped_tags[tag] = self._dropped_tags.get(tag, 0) + 1
                return
            if tag not in self._held_tags:
                log.warning("FTN: Echo %s von %s hat bei uns kein Brett oder ist nicht eingetragen, die Post wird zurückgehalten", tag, link.address)
            self._held_tags[tag] = self._held_tags.get(tag, 0) + 1
            self._pending_tags[tag] = self._pending_tags.get(tag, 0) + 1
            self._unrouted += 1
            res["held"] += 1
            self._held_hit = True
            return
        if "%d/%d" % (self.cfg.address.net, self.cfg.address.node) in m.path or db.msgid_seen(ident):
            res["dupes"] += 1
            return
        db.remember_msgid(ident)
        to = m.to if m.to.upper() != "ALL" else None
        reply = None
        if m.reply:
            row = db.conn.execute("SELECT id FROM messages WHERE msgid=? AND area_id=?", (m.reply, area["id"])).fetchone()
            reply = row[0] if row else None
        mid = db.post_message(area["id"], db.network_user_id(), m.subject[:72] or "(no subject)", "\n".join(m.body),
                              reply_to=reply, from_name=(m.frm or "?")[:36], to_name=to, msgid=m.msgid or None,
                              origin=m.origin_addr or str(m.orig), net_status="in", created=self._created(m))
        res["echo"] += 1
        self.server.plugins.post("message_received", area=dict(area), message_id=mid, subject=m.subject[:72])
        if self.cfg.hub:
            res["forwarded"] += self._forward_echo(link, m)

    def _forward_echo(self, source: Link, m: Msg) -> int:
        """Hub: Echomail an alle anderen Abonnenten weitergeben und SEEN-BY/PATH ergänzen."""
        me = self.cfg.address
        subscribers = [l for l in self.cfg.links if m.area in l.areas]
        seen = parse_nodes(m.seenby) | parse_nodes(m.path) | {(me.net, me.node)}
        seen |= {(l.address.net, l.address.node) for l in subscribers}
        already = parse_nodes(m.seenby) | parse_nodes(m.path) | {(m.orig.net, m.orig.node)}
        targets = [l for l in subscribers if l is not source and (l.address.net, l.address.node) not in already]
        if not targets:
            return 0
        path = list(m.path)
        if not path or path[-1] != "%d/%d" % (me.net, me.node):
            path.append("%d/%d" % (me.net, me.node))
        kl = []
        if m.msgid:
            kl.append("MSGID: " + m.msgid)
        if m.reply:
            kl.append("REPLY: " + m.reply)
        kl += ["CHRS: %s" % ("UTF-8 4" if self.cfg.charset == "utf-8" else "CP437 2"), tzutc()]
        text = format_message("\n".join(m.body), kl, nodes_to_seenby(seen), path, area=m.area)
        for l in targets:
            self._fwd.setdefault(l.key, []).append((m.orig, l.address, 0, m.to or "All", m.frm, m.subject, text))
        return len(targets)

    def _toss_netmail(self, link: Link, m: Msg, ident: str, res: Dict[str, int]) -> None:
        db, cfg = self.server.db, self.cfg
        local = (m.dest.zone, m.dest.net, m.dest.node) == (cfg.address.zone, cfg.address.net, cfg.address.node)
        if not local and not (cfg.hub and link.netmail):
            log.warning("FTN: Netmail für %s wird nicht weitergeleitet (kein Hub oder Link ohne netmail)", m.dest)
            res["bad"] += 1
            return
        # Antwort des Hubs: Beschreibungen mitnehmen. Vor der Dubletten-Prüfung, denn eine neu angeforderte
        # Liste ist oft wortgleich mit der vorigen und soll trotzdem ausgewertet werden.
        robot = (local and (m.orig.zone, m.orig.net, m.orig.node) == (link.address.zone, link.address.net, link.address.node)
                 and (m.frm.lower().split() or [""])[0] in (            # BBBS schreibt „BRoboCop 618:500/1“ als Absender
                     "areafix", "areamgr", "areamanager", "filefix", "allfix", "filemgr", "brobocop")
                 and m.to.strip().lower() not in self.ROBOTS)
        if robot:
            self._learn_list(m)
        if db.msgid_seen(ident):
            # Eine neu angeforderte Liste ist oft wortgleich mit der vorigen: der Sysop soll die Antwort trotzdem sehen.
            res["dupes"] += 1
            if not robot:
                return
        db.remember_msgid(ident)
        if not local:
            return self._route_netmail(link, m, res)
        if m.to.strip().lower() == "ping":
            return self._ping(link, m, res)
        if cfg.hub and m.to.strip().lower() in ("areafix", "areamgr", "areamanager"):
            return self._areafix(link, m, res)
        if cfg.hub and cfg.tic_enabled and m.to.strip().lower() in ("filefix", "allfix", "filemgr"):
            return self._filefix(link, m, res)
        target = db.get_user_by_handle(m.to.strip()) or db.get_user_by_real_name(m.to.strip())
        subject, body = m.subject[:60] or "(no subject)", "\n".join(m.body)
        if target is None or target.get("system") or target["locked"]:
            target = db.get_user_by_handle(self.server.config.sysop_name)
            if target is None:
                res["bad"] += 1
                return
            subject = ("[for %s] %s" % (m.to.strip()[:20], subject))[:60]
        db.send_mail(db.network_user_id(), target["id"], subject, body,
                     from_name="%s (%s)" % (m.frm[:30], m.orig), origin=str(m.orig), created=self._created(m))
        res["netmail"] += 1
        self.server.plugins.post("netmail_received", to_user=target["handle"], subject=subject)

    # --- Automatische Antworten ---
    ROBOTS = ("ping", "areafix", "areamgr", "areamanager", "filefix", "allfix", "filemgr")

    def _robot_reply(self, link: Link, dest: Addr, to_name: str, robot: str, subject: str, lines: List[str],
                     reply: str = "") -> None:
        me = self.cfg.address
        kl = ["INTL %d:%d/%d %d:%d/%d" % (dest.zone, dest.net, dest.node, me.zone, me.net, me.node)]
        if me.point:
            kl.append("FMPT %d" % me.point)
        if dest.point:
            kl.append("TOPT %d" % dest.point)
        kl += ["MSGID: %s %s" % (me, os.urandom(4).hex()),
               "CHRS: %s" % ("UTF-8 4" if self.cfg.charset == "utf-8" else "CP437 2"), tzutc()]
        if reply:
            kl.append("REPLY: " + reply)
        text = format_message("\n".join(lines), kl, [], [], tear=self._tear(),
                              origin="%s (%s)" % (self.cfg.origin or self.server.config.bbs_name, me))
        self._fwd.setdefault(link.key, []).append((me, dest, 1, (to_name or "Sysop")[:35], robot, subject[:71], text))

    def _ping(self, link: Link, m: Msg, res: Dict[str, int]) -> None:
        """Netmail an „PING“: Antwort mit dem Weg, den die Anfrage genommen hat."""
        if m.frm.strip().lower() in self.ROBOTS:                 # sonst antworten sich zwei Automaten endlos
            return
        lines = ["Pong! Your ping arrived at %s (%s)." % (self.server.config.bbs_name, self.cfg.address),
                 "", "Subject: %s" % m.subject, "Received: %s UTC" % time.strftime("%Y-%m-%d %H:%M", time.gmtime()), ""]
        lines += ["Path taken:"] + ["  Via " + v for v in m.vias]
        self._robot_reply(link, m.orig, m.frm, "Ping", "Pong: " + m.subject, lines, m.msgid)
        res["netmail"] += 1

    def _bounce(self, source: Link, m: Msg, reason: str) -> None:
        """Netmail, die wir als Hub nicht weiterleiten können, mit Begründung zurückschicken (FidoNet-Policy 2.1.7)."""
        me = self.cfg.address
        if (m.frm.strip().lower() in self.ROBOTS or m.subject.startswith("Undeliverable:")
                or (m.orig.zone, m.orig.net, m.orig.node) == (me.zone, me.net, me.node)):
            return
        lines = ["Your netmail to %s at %s could not be forwarded by %s:" % (m.to, m.dest, me), "  " + reason, "",
                 "Subject: %s" % m.subject, ""] + ["> " + line for line in m.body[:40]]
        self._robot_reply(source, m.orig, m.frm, "Router", "Undeliverable: " + m.subject, lines, m.msgid)

    # --- Hub: Netmail-Routing ---
    def route_link(self, dest: Addr, exclude: Optional[Link] = None) -> Optional[Link]:
        """Welcher Link bekommt Netmail an `dest`? Direkt, dann längstes Muster, dann Standardroute."""
        usable = [l for l in self.cfg.links if l.netmail]
        for l in usable:
            if (l.address.zone, l.address.net, l.address.node) == (dest.zone, dest.net, dest.node):
                return None if l is exclude else l
        text = "%d:%d/%d" % (dest.zone, dest.net, dest.node)
        best, best_len = None, -1
        for l in usable:
            for pat in l.route:
                if fnmatch.fnmatchcase(text, pat) and len(pat) > best_len:
                    best, best_len = l, len(pat)
        if best is None and self.nodelist is not None:
            n = self.nodelist.get(dest.zone, dest.net, dest.node)
            host = self.nodelist.get(dest.zone, dest.net, 0)
            for cand in ([self.nodelist.hub_of(n)] if n else []) + [host]:
                if cand is not None:
                    hit = next((l for l in usable if (l.address.zone, l.address.net, l.address.node) ==
                                (cand.zone, cand.net, cand.node)), None)
                    if hit is not None:
                        best = hit
                        break
        if best is None:
            best = next((l for l in usable if l.default_route), None)
        return None if best is exclude else best

    def _route_netmail(self, source: Link, m: Msg, res: Dict[str, int]) -> None:
        me = self.cfg.address
        if len(m.vias) >= self.cfg.max_hops:
            log.warning("FTN: Netmail von %s an %s hat zu viele Stationen (%d), verworfen", m.orig, m.dest, len(m.vias))
            self._bounce(source, m, "too many hops (routing loop)")
            res["bad"] += 1
            return
        target = self.route_link(m.dest, exclude=source)
        if target is None:
            log.warning("FTN: keine Route für Netmail an %s (von %s)", m.dest, source.name)
            self._bounce(source, m, "no route to this address")
            res["bad"] += 1
            return
        kl = ["INTL %d:%d/%d %d:%d/%d" % (m.dest.zone, m.dest.net, m.dest.node, m.orig.zone, m.orig.net, m.orig.node)]
        if m.orig.point:
            kl.append("FMPT %d" % m.orig.point)
        if m.dest.point:
            kl.append("TOPT %d" % m.dest.point)
        if m.msgid:
            kl.append("MSGID: " + m.msgid)
        if m.reply:
            kl.append("REPLY: " + m.reply)
        kl += ["CHRS: %s" % ("UTF-8 4" if self.cfg.charset == "utf-8" else "CP437 2"), tzutc()]
        kl += ["Via " + v for v in m.vias]
        kl.append("Via %s @%s Phosphor BBS" % (me, time.strftime("%Y%m%d.%H%M%S", time.gmtime())))
        text = format_message("\n".join(m.body), kl, [], [])
        self._fwd.setdefault(target.key, []).append((m.orig, m.dest, m.attr & 1, m.to, m.frm, m.subject, text))
        res["routed"] += 1
        self.server.audit("ftn route: netmail %s -> %s via %s" % (m.orig, m.dest, target.name))

    # --- Hub: AreaFix ---
    def _filefix(self, link: Link, m: Msg, res: Dict[str, int]) -> None:
        """Wie AreaFix, für Dateibereiche (TIC): Passwort im Betreff, +BEREICH, -BEREICH, %LIST, %QUERY, %HELP."""
        def reply(lines: List[str]) -> None:
            self._areafix_reply(link, m.frm, lines, "FileFix")

        if (m.orig.zone, m.orig.net, m.orig.node) != (link.address.zone, link.address.net, link.address.node):
            log.warning("FTN: FileFix-Anfrage von %s über Link %s (falscher Absender)", m.orig, link.name)
            res["bad"] += 1
            return
        pw = link.filefix_password
        if not pw or not hmac.compare_digest(m.subject.strip().encode("utf-8", "replace"), pw.encode("utf-8")):
            log.warning("FTN: FileFix von %s abgelehnt (Passwort falsch oder FileFix aus)", link.name)
            res["bad"] += 1
            if pw:
                reply(["Request denied: wrong password."])
            return

        def allowed(tag: str) -> bool:
            return tag in self.cfg.tic_areas and any(fnmatch.fnmatchcase(tag, p) for p in link.filefix_allow)

        out = ["FileFix report for %s" % link.address, ""]
        changed = False
        for raw in m.body[:200]:
            line = raw.strip()
            if line.startswith("---") or line.startswith("* Origin"):
                break
            if not line:
                continue
            cmd = line.split()[0].upper()
            if cmd == "%HELP":
                out += ["Commands: %LIST  %QUERY  %HELP", "  %ALL  %-ALL    subscribe / unsubscribe all",
                        "  %RESCAN ECHO [n]  resend the last n messages (default 50)","  +AREA or AREA  subscribe", "  -AREA          unsubscribe"]
            elif cmd == "%LIST":
                avail = sorted(t for t in self.cfg.tic_areas if allowed(t) or link.receives(t))
                out += ["Available file areas (* = subscribed):"] + ["%s %s" % ("*" if link.receives(t) else " ", t) for t in avail]
            elif cmd == "%QUERY":
                out += ["Subscribed file areas:"] + ["  " + t for t in sorted(self.cfg.tic_areas) if link.receives(t)]
            elif cmd.startswith("%"):
                out.append("%s: unknown command" % cmd[:20])
            else:
                drop = cmd.startswith("-")
                tag = cmd.lstrip("+-")[:40]
                if drop:
                    if tag in self.cfg.tic_areas and link.receives(tag):
                        link.tic_add = [t for t in link.tic_add if t != tag]
                        link.tic_remove = link.tic_remove + [tag] if tag not in link.tic_remove else link.tic_remove
                        changed = True
                        out.append("-%s: removed" % tag)
                    else:
                        out.append("-%s: not subscribed" % tag)
                elif allowed(tag):
                    link.tic_remove = [t for t in link.tic_remove if t != tag]
                    if not link.receives(tag):
                        link.tic_add = link.tic_add + [tag]
                    changed = True
                    out.append("+%s: subscribed" % tag)
                else:
                    out.append("+%s: not available" % tag)
        if changed:
            self.set_subscriptions(link, link.areas)
            self.server.audit("ftn filefix: %s now receives %s" % (
                link.name, ",".join(t for t in sorted(self.cfg.tic_areas) if link.receives(t)) or "(nothing)"))
        reply(out)
        res["areafix"] += 1

    def _areafix_reply(self, link: Link, to_name: str, lines: List[str], robot: str = "AreaFix") -> None:
        me = self.cfg.address
        kl = ["INTL %d:%d/%d %d:%d/%d" % (link.address.zone, link.address.net, link.address.node, me.zone, me.net, me.node),
              "MSGID: %s %s" % (me, os.urandom(4).hex()),
              "CHRS: %s" % ("UTF-8 4" if self.cfg.charset == "utf-8" else "CP437 2"), tzutc()]
        text = format_message("\n".join(lines), kl, [], [], tear=self._tear(),
                              origin="%s (%s)" % (self.cfg.origin or self.server.config.bbs_name, me))
        self._fwd.setdefault(link.key, []).append((me, link.address, 1, to_name[:35] or "Sysop", robot,
                                                   robot + " reply", text))

    def _echo_group(self, tag: str) -> str:
        return str((self.cfg.areas.get(tag) or {}).get("group") or "").strip().upper()

    def _areafix_allowed(self, link: Link, tag: str) -> bool:
        """Muster gelten für den Echonamen; "@NAME" gilt für alle Echos der Gruppe NAME."""
        if tag not in self.cfg.areas:
            return False
        group = self._echo_group(tag)
        return any(bool(group) and group == p[1:] if p.startswith("@") else fnmatch.fnmatchcase(tag, p)
                   for p in link.areafix_allow)

    def _rescan(self, link: Link, tag: str, count: int) -> int:
        """Die letzten `count` Nachrichten eines Echos noch einmal an genau diesen Link schicken."""
        db, me = self.server.db, self.cfg.address
        area = db.area_by_echotag(tag)
        if area is None or count <= 0:
            return 0
        rows = db.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS author FROM messages m JOIN users u ON u.id=m.from_id "
            "WHERE m.area_id=? AND m.deleted=0 AND m.net_status!='pending' ORDER BY m.id DESC LIMIT ?",
            (area["id"], count)).fetchall()                  # noch nicht Exportiertes holt der normale Lauf
        nodes = [me, link.address]
        for row in reversed(rows):
            msgid = row["msgid"] or self._msgid(row["id"], row["created"])
            kl = ["MSGID: " + msgid, "CHRS: %s" % ("UTF-8 4" if self.cfg.charset == "utf-8" else "CP437 2"), tzutc(),
                  "RESCANNED %s" % me]
            text = format_message(row["body"], kl, seen_by(nodes), ["%d/%d" % (me.net, me.node)], area=tag,
                                  tear=self._tear(), origin="%s (%s)" % (
                                      origin_text(self.cfg, self.server.config.bbs_name, tag), row["origin"] or me))
            self._fwd.setdefault(link.key, []).append((me, link.address, 0, row["to_name"] or "All", row["author"],
                                                       row["subject"], text))
        return len(rows)

    def _areafix(self, link: Link, m: Msg, res: Dict[str, int]) -> None:
        if (m.orig.zone, m.orig.net, m.orig.node) != (link.address.zone, link.address.net, link.address.node):
            log.warning("FTN: AreaFix-Anfrage von %s über Link %s (falscher Absender)", m.orig, link.name)
            res["bad"] += 1
            return
        pw = link.areafix_password
        if not pw or not hmac.compare_digest(m.subject.strip().encode("utf-8", "replace"), pw.encode("utf-8")):
            log.warning("FTN: AreaFix von %s abgelehnt (Passwort falsch oder AreaFix aus)", link.name)
            res["bad"] += 1
            if pw:
                self._areafix_reply(link, m.frm, ["Request denied: wrong password."])
            return
        areas = list(link.areas)
        out = ["AreaFix report for %s" % link.address, ""]
        budget = 500                                        # Nachrichten je Anfrage für %RESCAN
        for raw in m.body[:200]:
            line = raw.strip()
            if line.startswith("---") or line.startswith("* Origin"):
                break
            if not line:
                continue
            cmd = line.split()[0].upper()
            if cmd == "%HELP":
                out += ["Commands: %LIST  %QUERY (%LINKED)  %UNLINKED  %RESCAN  %HELP", "  +ECHO or ECHO  subscribe", "  -ECHO          unsubscribe",
                        "  +@GROUP        subscribe a group", "  -@GROUP        unsubscribe a group"]
            elif cmd == "%LIST":
                avail = sorted(t for t in self.cfg.areas if self._areafix_allowed(link, t) or t in areas)
                out += ["Available echoes (* = subscribed):"] + [
                    ("%s %-24s %s" % ("*" if t in areas else " ", t,
                                      "@" + self._echo_group(t) if self._echo_group(t) else "")).rstrip() for t in avail]
            elif cmd in ("%QUERY", "%LINKED"):                 # %LINKED heißt bei Mystic und Co. dasselbe
                out += ["Subscribed echoes:"] + ["  " + t for t in sorted(areas)]
            elif cmd == "%UNLINKED":
                out += ["Echoes you can still subscribe:"] + [
                    "  " + t for t in sorted(t for t in self.cfg.areas if t not in areas and self._areafix_allowed(link, t))]
            elif cmd in ("%ALL", "%+ALL"):
                hit = sorted(t for t in self.cfg.areas if t not in areas and self._areafix_allowed(link, t))
                areas += hit
                out += ["%d subscribed" % len(hit)] + ["  +" + t for t in hit]
            elif cmd == "%-ALL":
                out.append("%d unsubscribed" % len(areas))
                areas = []
            elif cmd == "%RESCAN":
                words = line.upper().split()[1:]
                tag = words[0] if words else ""
                if tag not in areas:
                    out.append("%-24s not subscribed, no rescan" % tag[:24])
                    continue
                wanted = int(words[1]) if len(words) > 1 and words[1].isdigit() and len(words[1]) < 7 else 50
                done = self._rescan(link, tag, min(wanted, budget))
                budget -= done
                out.append("%-24s %d messages rescanned" % (tag[:24], done))
            elif cmd.startswith("%"):
                out.append("%-24s unknown command" % cmd[:24])
            elif cmd.lstrip("+-").startswith("@"):
                group = cmd.lstrip("+-")[1:]
                members = sorted(t for t in self.cfg.areas if group and self._echo_group(t) == group)
                if cmd.startswith("-"):
                    hit = [t for t in members if t in areas]
                    areas = [t for t in areas if t not in hit]
                    out.append("%-24s %d unsubscribed" % (("@" + group)[:24], len(hit)))
                else:
                    hit = [t for t in members if t not in areas and self._areafix_allowed(link, t)]
                    areas += hit
                    out.append("%-24s %d subscribed" % (("@" + group)[:24], len(hit)))
                out += ["  %s%s" % ("-" if cmd.startswith("-") else "+", t) for t in hit]
            elif cmd.startswith("-"):
                tag = cmd[1:]
                if tag in areas:
                    areas.remove(tag)
                    out.append("%-24s unsubscribed" % tag[:24])
                else:
                    out.append("%-24s was not subscribed" % tag[:24])
            else:
                tag = cmd.lstrip("+")
                if tag in areas:
                    out.append("%-24s already subscribed" % tag[:24])
                elif self._areafix_allowed(link, tag):
                    areas.append(tag)
                    out.append("%-24s subscribed" % tag[:24])
                else:
                    out.append("%-24s not available" % tag[:24])
        if areas != link.areas:
            self.set_subscriptions(link, areas)
            self.server.audit("ftn areafix: %s now subscribes to %s" % (link.name, ",".join(areas) or "(nothing)"))
        self._areafix_reply(link, m.frm, out)
        res["areafix"] += 1

    # --- Scanner ---
    def _msgid(self, row_id: int, created: int) -> str:
        return "%s %08x" % (self.cfg.address, (int(created) * 4099 + row_id * 65537) & 0xFFFFFFFF)

    def _tear(self) -> str:
        return "Phosphor BBS"

    def scan(self) -> int:
        """Lokale Beiträge in Pakete für die Uplinks packen (alle Netze). Gibt die Zahl der Nachrichten zurück."""
        return self._scan_own() + sum(sub.scan() for sub in self.nets)

    def _netmail_from(self, net) -> str:
        if self.cfg.real_names:
            user = self.server.db.get_user(net["from_id"])
            if user and user["real_name"].strip():
                return user["real_name"].strip()[:35]
        return net["from_handle"]

    def _scan_own(self) -> int:
        db, cfg = self.server.db, self.cfg
        if not cfg.enabled:
            return 0                                         # Beiträge und Netmail warten
        me = cfg.address
        count = 0
        per_link: Dict[str, List[Tuple]] = {}
        held: Dict[str, List[Tuple]] = {}
        sent_ids: List[int] = []
        orphan_ids: List[int] = []
        for row in db.pending_export(5000):
            if not self._owns_tag(row["echotag"].upper()):
                continue
            links = [l for l in cfg.links if row["echotag"].upper() in l.areas]
            msgid = row["msgid"] or self._msgid(row["id"], row["created"])
            if not links:
                if row["echotag"].upper() in cfg.paused:
                    continue
                orphan_ids.append(row["id"])
                continue
            if not row["msgid"]:
                db.conn.execute("UPDATE messages SET msgid=? WHERE id=?", (msgid, row["id"]))
            for l in links:
                kl = ["MSGID: " + msgid, "CHRS: %s" % ("UTF-8 4" if cfg.charset == "utf-8" else "CP437 2"), tzutc(),
                      "PID: Phosphor BBS"]
                if row["reply_to"]:
                    parent = db.conn.execute("SELECT msgid FROM messages WHERE id=?", (row["reply_to"],)).fetchone()
                    if parent and parent[0]:
                        kl.append("REPLY: " + parent[0])
                text = format_message(row["body"], kl, seen_by([me] + [x.address for x in links]),
                                      ["%d/%d" % (me.net, me.node)],
                                      area=row["echotag"].upper(), tear=self._tear(),
                                      origin="%s (%s)" % (origin_text(cfg, self.server.config.bbs_name, row["echotag"]), me))
                per_link.setdefault(l.key, []).append((me, l.address, 0, row["to_name"] or "All", row["author"],
                                                       row["subject"], text))
            sent_ids.append(row["id"])
            count += 1
        for net in db.pending_netmail():
            try:
                dest = Addr.parse(net["to_addr"])
            except ValueError:
                db.set_netmail_status(net["id"], "failed")
                continue
            if not self._owns_zone(dest.zone):
                continue
            flag = net.get("flag") or ""
            link = (self.direct_link(dest) if flag == "direct"
                    else self.route_link(dest) or next((l for l in cfg.links if l.netmail), None))
            if link is None:
                continue
            msgid = self._msgid(net["id"] + 500000, net["created"])
            kl = ["INTL %s %s" % (str(dest).split(".")[0], str(me).split(".")[0])]
            if me.point:
                kl.append("FMPT %d" % me.point)
            if dest.point:
                kl.append("TOPT %d" % dest.point)
            kl += ["MSGID: " + msgid, "CHRS: CP437 2", tzutc(), "PID: Phosphor BBS"]
            text = format_message(net["body"], kl, [], [], tear=self._tear(),
                                  origin="%s (%s)" % (cfg.origin or self.server.config.bbs_name, me))
            attr = 1 | {"crash": ATTR_CRASH, "hold": ATTR_HOLD}.get(flag, 0)
            (held if flag == "hold" else per_link).setdefault(link.key, []).append(
                (me, dest, attr, net["to_name"], self._netmail_from(net), net["subject"], text))
            db.set_netmail_status(net["id"], "sent")
            count += 1
        for link in cfg.links:
            items = per_link.get(link.key)
            if not items:
                continue
            for i in range(0, len(items), 500):
                self._write_outbound(link, items[i:i + 500])
        for link in cfg.links:
            items = held.get(link.key) or []
            for i in range(0, len(items), 500):
                self._write_outbound(link, items[i:i + 500], hold=True)
        db.set_net_status(sent_ids, "sent")
        db.set_net_status(orphan_ids, "local")                  # kein Link abonniert diesen Echo
        if count:
            self.server.audit("ftn scan: %d message(s) queued" % count)
        return count

    def _write_outbound(self, link: Link, items: List[Tuple], hold: bool = False) -> None:
        pkt = write_packet(self.cfg.address, link.address, link.packet_password, items,
                           "utf-8" if self.cfg.charset == "utf-8" else "cp437")
        stem = "%08x" % (int(time.time() * 100) & 0xFFFFFFFF)
        d = self.out_dir(link)
        if hold:
            d = d / "hold"
            d.mkdir(exist_ok=True)
        if link.bundle:
            ext = ["mo", "tu", "we", "th", "fr", "sa", "su"][time.localtime().tm_wday]
            name = "%04x%04x.%s0" % ((self.cfg.address.net - link.address.net) & 0xFFFF,
                                     (self.cfg.address.node - link.address.node) & 0xFFFF, ext)
            n = 0
            while (d / name).exists():
                n += 1
                name = name[:-1] + str(n % 10)
            with zipfile.ZipFile(d / name, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(stem + ".pkt", pkt)
        else:
            (d / (stem + ".pkt")).write_bytes(pkt)

    def send_now(self, dest: Addr, flag: str) -> None:
        """Gleich packen; bei „crash“ den zuständigen Link sofort anrufen."""
        self._scan_own()
        if flag != "crash":
            return
        link = self.route_link(dest) or next((l for l in self.cfg.links if l.netmail), None)
        if link is not None and self.endpoint(link) is not None:
            task = asyncio.ensure_future(self.poll(link))
            self._crash_tasks.add(task)
            task.add_done_callback(self._crash_tasks.discard)

    # --- Verbindung ---
    async def poll(self, link: Link) -> str:
        from . import binkp
        owner = self.owner(link)
        if owner is not self:
            return await owner.poll(link)
        if self.endpoint(link) is None:
            control.remember_poll(self.server.base_dir, link.address, "failed: no host configured")
            binkp.say(self, "---")
            binkp.say(self, "Scanning %s" % link.address)
            binkp.say(self, "No host configured for %s: enter a host or enable the nodelist" % link.address)
            return "no host configured"
        async with self._lock:
            control.remember_poll(self.server.base_dir, link.address, "läuft …", running=True)
            self._scan_own()
            queued = self.outbound_files(link)
            binkp.say(self, "---")
            binkp.say(self, "Scanning %s" % link.address)
            binkp.say(self, "Queued %d files (%s bytes) to %s" % (
                len(queued), format(sum(p.stat().st_size for p in queued if p.exists()), ","), link.address))
            binkp.say(self, "Polling BINKP node %s (%s)" % (link.address, link.name))
            try:
                self.tic.hatch()
                result = await binkp.call(self, link)
                binkp.note_received(self, link, result)
                text = "ok: sent %d, received %d" % (len(result.sent), len(result.received))
            except Exception as exc:
                log.warning("FTN: Anruf bei %s fehlgeschlagen: %s", link.name, exc)
                text = "failed: %s" % exc
            self.last[link.key] = "%s %s" % (time.strftime("%Y-%m-%d %H:%M"), text)
            control.remember_poll(self.server.base_dir, link.address, text)
        res = await self.toss()
        if res.get("packets"):
            binkp.say(self, "Tossed %d packet(s): %d echo, %d netmail, %d dupes, %d bad" % (
                res["packets"], res.get("echo", 0), res.get("netmail", 0), res.get("dupes", 0), res.get("bad", 0)))
        if res.get("dropped"):
            top = ", ".join("%s (%d)" % kv for kv in sorted(self._dropped_tags.items(), key=lambda kv: -kv[1])[:8])
            binkp.say(self, "Dropped %d message(s) for echoes without a local board (large bundles): %s" % (res["dropped"], top or "?"))
        if res.get("held"):
            top = ", ".join("%s (%d)" % kv for kv in sorted(self._held_tags.items(), key=lambda kv: -kv[1])[:8])
            binkp.say(self, "Held %d message(s) for echoes without a local board: %s" % (res["held"], top or "?"))
        if res.get("other"):
            binkp.say(self, "Filed %d file(s) that are not mail (TIC, nodelist, other) under %s" % (res["other"], self.other.name))
        return text

    def status(self) -> List[Dict[str, Any]]:
        rows = [{"name": (self.name + ": " if self.name else "") + l.name, "address": str(l.address),
                 "host": l.host or ("(nodelist)" if l.use_nodelist else ""), "areas": l.areas,
                 "queued": len(self.outbound_files(l)), "last": self.last.get(l.key, "-")} for l in self.cfg.links]
        return rows + [row for sub in self.nets for row in sub.status()]


# --- Menüaktionen ---------------------------------------------------------------
from .menus import action                                       # noqa: E402
from .terminal import esc                                       # noqa: E402


_NETMAIL_FROM = re.compile(r"^(.*?)\s*\((\d+:\d+/\d+(?:\.\d+)?)\)$")


def netmail_sender(mail: Dict[str, Any]) -> Optional[Tuple[str, "Addr"]]:
    """(Name, Adresse), wenn die Post im Postfach aus dem FidoNet (Netmail) kam, sonst None.
    Netmail steht mit dem Absender „Name (2:240/8001)“ und der Adresse als Herkunft im Postfach."""
    origin = str(mail.get("origin") or "")
    if not origin or origin.startswith("smtp:"):
        return None
    try:
        addr = Addr.parse(origin)
    except ValueError:
        return None
    m = _NETMAIL_FROM.match(str(mail.get("from_handle") or mail.get("from_name") or ""))
    return ((m.group(1).strip() if m else "") or "Sysop")[:35], addr


async def reply_netmail(s, mail: Dict[str, Any], name: str, dest: "Addr") -> None:
    """Antwort auf Netmail aus dem Postfach: geht als Netmail an Absender und Adresse zurück."""
    from . import messages
    mgr = getattr(s.server, "ftn", None)
    if mgr is None or not mgr.cfg.enabled or not any(l.netmail for l in mgr.all_links()):
        return await s.say("ftn.netmail.off")
    if await messages._msg_limit_hit(s):
        return
    await s.say("ftn.netmail.private")
    subject = messages.reply_subject(mail["subject"])
    await s.say("msg.subject.auto", subj=esc(subject))
    if mgr.for_zone(dest.zone).cfg.real_names and not await messages.ensure_real_name(s):
        return
    body = await messages.edit_text(s, subject, mail, private=True, where="%s (%s)" % (name, dest))
    if not body:
        return await s.say("msg.cancelled")
    s.server.db.add_netmail_out(s.user["id"], name, str(dest), subject[:71], body, "")
    s.server.db.add_usage(s.user["id"], s.day, msgs=1)
    s.server.audit("%s queued netmail reply to %s @ %s" % (s.user["handle"], name, dest))
    await s.say("ftn.netmail.queued")


@action("netmail")
async def netmail(s, arg: str) -> None:
    from . import messages
    mgr = getattr(s.server, "ftn", None)
    if mgr is None or not mgr.cfg.enabled or not any(l.netmail for l in mgr.all_links()):
        return await s.say("ftn.netmail.off")
    if await messages._msg_limit_hit(s):
        return
    await s.say("ftn.netmail.private")
    to_name = (await s.prompt("ftn.netmail.to", 35)).strip()
    if not to_name:
        return
    try:
        dest = Addr.parse((await s.prompt("ftn.netmail.addr", 30)).strip())
    except ValueError:
        return await s.say("ftn.netmail.badaddr")
    mgr = mgr.for_zone(dest.zone)
    if mgr.cfg.real_names and not await messages.ensure_real_name(s):
        return
    nl = mgr.nodelist
    if nl is not None:
        node = nl.get(dest.zone, dest.net, dest.node)
        if node is None:
            if mgr.cfg.nodelist_strict:
                return await s.say("nodelist.unknown")
            if not await s.confirm("nodelist.unknown.ask", default=False):
                return await s.say("msg.cancelled")
        else:
            await s.say("nodelist.dest", name=esc(node.name), sysop=esc(node.sysop), loc=esc(node.location))
            if node.down and not await s.confirm("nodelist.down.ask", default=False):
                return await s.say("msg.cancelled")
    subject = (await s.prompt("msg.subject", 60)).strip()
    if not subject:
        return await s.say("msg.cancelled")
    body = await messages.edit_text(s, subject[:71], private=True, where="%s (%s)" % (to_name, dest))
    if not body:
        return await s.say("msg.cancelled")
    flag = ""
    if s.user["level"] >= 200:                                  # Sofortanruf und Zurückhalten sind Sache des Sysops
        choice = (await s.prompt("ftn.netmail.flag", 1)).strip().upper()
        flag = {"C": "crash", "H": "hold", "D": "direct"}.get(choice, "")
        if flag == "direct" and mgr.direct_link(dest) is None:
            await s.say("ftn.netmail.nodirect")
            flag = ""
    s.server.db.add_netmail_out(s.user["id"], to_name, str(dest), subject[:71], body, flag)
    s.server.db.add_usage(s.user["id"], s.day, msgs=1)
    s.server.audit("%s queued netmail to %s @ %s" % (s.user["handle"], to_name, dest))
    if flag:
        mgr.send_now(dest, flag)
    await s.say("ftn.netmail.queued")
    await s.pause()


def _net_names(mgr) -> Dict[int, str]:
    """Zone -> Netzname, für die Anzeige in der Nodelist. Die Zonen 1 bis 6 gehören zum FidoNet."""
    names = {zone: "FidoNet" for zone in range(1, 7)}
    for m in mgr.all():
        if m.cfg.address is not None:
            names[m.cfg.address.zone] = (m.cfg.title or m.cfg.name or m.cfg.domain or "FidoNet")[:40]
    return names


def _node_lines(n, net: str = "") -> str:
    return ("|14%s|07  %s%s\n    |11%s|07, %s\n    |08%s %s%s|07\n" % (
        n.address, esc(n.name), "  |10(%s)|07" % esc(net) if net else "", esc(n.sysop), esc(n.location), esc(n.phone), esc(",".join(n.flags)[:50]),
        "  [%s]" % n.kind if n.kind else ""))


@action("nodelist")
async def nodelist_search(s, arg: str) -> None:
    mgr = getattr(s.server, "ftn", None)
    nl = mgr.all_nodes() if mgr is not None else None
    if nl is None:
        await s.say("nodelist.off")
        return await s.pause()
    if nl.parts > 1:                                           # Dateinamen sagen nichts: die Zahl der Listen nennen
        await s.head("head_nodelist", "nodelist.title.all", keep=True, parts=nl.parts, n=len(nl))
    else:
        await s.head("head_nodelist", "nodelist.title", keep=True, title=esc(nl.title or nl.path), n=len(nl))
    await s.say("nodelist.help")
    text = (await s.prompt("nodelist.search", 40)).strip()
    if not text:
        return
    found = nl.search(text, len(nl))
    if not found:
        await s.say("nodelist.none")
        return await s.pause()
    await _show_nodes(s, found, _net_names(mgr))


async def _show_nodes(s, found, names: Optional[Dict[int, str]] = None) -> None:
    """Alle Treffer seitenweise: Enter oder Leertaste blättert weiter, Q oder Esc bricht ab."""
    size = max(3, (getattr(s.term, "height", 24) - 4) // 3)        # drei Zeilen je Knoten
    if not isinstance(size, int):
        size = 6
    for start in range(0, len(found), size):
        page = found[start:start + size]
        for n in page:
            await s.term.send(_node_lines(n, (names or {}).get(getattr(n, "zone", 0), "")))
        if start + size >= len(found):
            break
        await s.say("nodelist.page", nl=False, first=start + 1, last=start + len(page), n=len(found))
        key = await s.term.read_key()
        await s.term.send("|07\n")
        if str(key).upper() in ("Q", "ESC"):
            return
    await s.pause()


def _install_admin() -> None:
    from .admin import admin

    @admin("adm_ftn")
    async def adm_ftn(s, arg: str) -> None:
        mgr = getattr(s.server, "ftn", None)
        while True:
            await s.head("head_sysop", "adm.ftn.title", keep=True, clear=True)
            if mgr is None or not mgr.cfg.any_enabled():
                await s.say("adm.ftn.off")
                return await s.pause()
            await s.term.send("|07%s  AKA |15%s|07\n\n" % (esc(s.t("adm.ftn.address")), ", ".join(str(m.cfg.address) for m in mgr.all())))
            nl = mgr.nodelist
            await s.term.send("|11%s |15%s|07\n\n" % (esc(s.t("adm.ftn.nodelist")), esc(
                "%s, %d nodes%s" % (nl.path or "?", len(nl), "" if nl.crc_ok is not False else ", CRC mismatch")
                if nl else "-")))
            for st in mgr.status():
                await s.term.send("|14%s|07 %s  %s\n    |08%s  queued: %d  last: %s|07\n" % (
                    esc(st["name"][:20]), st["address"], esc(st["host"] or "(inbound only)"),
                    esc(",".join(st["areas"])[:40]), st["queued"], esc(st["last"][:40])))
            key = await choice.prompt(s, "adm.ftn.cmds")
            await s.term.send("|07\n")
            k = key.upper() if len(key) == 1 else key
            if k in ("Q", "ESC", "ENTER"):
                return
            if k == "S":
                await s.say("adm.ftn.scanned", n=mgr.scan())
            elif k == "T":
                await s.say("adm.ftn.tossed", r=esc(str(await mgr.toss())))
            elif k == "N":
                await s.say("adm.ftn.result", r=esc(mgr.reload_nodelist(force=True)))
            elif k == "R":
                links = [l for m in mgr.all() if m.cfg.freq_enabled for l in m.cfg.links]
                if not links:
                    await s.say("adm.freq.off")
                    continue
                for n, l in enumerate(links, 1):
                    await s.term.send("|14%2d |15%s|07 %s\n" % (n, esc(l.name[:24]), l.address))
                pick = (await s.prompt("adm.freq.link", 3)).strip()
                if not pick.isdigit() or not 1 <= int(pick) <= len(links):
                    continue
                raw = (await s.prompt("adm.freq.names", 200)).strip()
                names = [x for x in re.split(r"[,\s]+", raw) if x]
                pw = (await s.prompt("adm.freq.pw", 40)).strip()
                try:
                    mgr.owner(links[int(pick) - 1]).freq.request(links[int(pick) - 1], names, pw)
                except ValueError as exc:
                    await s.say("adm.freq.bad", why=esc(str(exc)))
                    continue
                await s.say("adm.freq.queued")
            elif k == "P":
                for link in mgr.all_links():
                    if mgr.owner(link).endpoint(link):
                        await s.say("adm.ftn.polling", name=esc(link.name))
                        await s.say("adm.ftn.result", r=esc(await mgr.poll(link)))
                s.server.audit("%s polled FTN links" % s.user["handle"])


_install_admin()
