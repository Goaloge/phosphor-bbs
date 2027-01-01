"""FidoNet-Nodelist: Parser, Index, Suche.

Format (FTS-5000): Textdatei, Kommentare beginnen mit `;`, Zeilen sind
`Schlüsselwort,Nummer,Name,Ort,Sysop,Telefon,Geschwindigkeit,Flags...`. Schlüsselwörter: Zone, Region, Host, Hub, Pvt,
Hold, Down oder leer (normaler Knoten). Die Datei darf als ZIP vorliegen. Alles wird defensiv gelesen: kaputte Zeilen
werden gezählt und übersprungen, Größe und Zeilenzahl sind begrenzt.
"""
from __future__ import annotations

import fnmatch
import io
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MAX_FILE = 30 * 1024 * 1024
MAX_LINES = 400000
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,252}$")
KINDS = {"zone": "Zone", "region": "Region", "host": "Host", "hub": "Hub", "pvt": "Pvt", "hold": "Hold", "down": "Down",
         "": ""}


@dataclass
class Node:
    zone: int
    net: int
    node: int
    kind: str = ""                    # Zone, Region, Host, Hub, Pvt, Hold, Down oder leer
    name: str = ""
    location: str = ""
    sysop: str = ""
    phone: str = ""
    speed: str = ""
    flags: List[str] = field(default_factory=list)
    hub: int = 0                      # Knotennummer des zuständigen Hubs (0 = direkt am Host)

    @property
    def address(self) -> str:
        return "%d:%d/%d" % (self.zone, self.net, self.node)

    @property
    def down(self) -> bool:
        return self.kind in ("Down", "Hold")

    def inet(self) -> Optional[Tuple[str, int]]:
        """(Host, Port) für BinkP, wenn der Knoten IBN anbietet und einen Hostnamen (INA oder IBN:host) nennt."""
        ibn, port, host, ina = False, 24554, "", ""
        for f in self.flags:
            parts = f.split(":")
            tag = parts[0].upper()
            if tag == "IBN":
                ibn = True
                for p in parts[1:]:
                    if p.isdigit() and 0 < int(p) < 65536:
                        port = int(p)
                    elif p:
                        host = p
            elif tag == "INA" and len(parts) > 1:
                ina = parts[1]
        name = host or ina
        if ibn and name and HOST_RE.match(name):
            return name, port
        return None


def crc16(data: bytes) -> int:
    """CRC-16/XMODEM (Polynom 0x1021, Start 0), wie für Nodelisten üblich."""
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


class NodelistError(Exception):
    pass


def read_raw(path: Path) -> bytes:
    """Dateiinhalt einer Nodelist/eines Nodediffs; ZIP-Archive werden entpackt (größtes passendes Mitglied)."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
        raise NodelistError("not a usable file")
    data = path.read_bytes()
    if data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                members = [i for i in z.infolist() if not i.is_dir() and i.file_size <= MAX_FILE]
                if not members:
                    raise NodelistError("empty archive")
                best = max(members, key=lambda i: (("nodelist" in i.filename.lower() or "nodediff" in i.filename.lower()),
                                                   i.file_size))
                data = z.read(best)
        except zipfile.BadZipFile as exc:
            raise NodelistError("damaged archive") from exc
    return data


class Nodelist:
    def __init__(self):
        self.nodes: Dict[Tuple[int, int, int], Node] = {}
        self.parts = 1                            # aus wie vielen Listen zusammengesetzt
        self.title = ""
        self.day = 0
        self.crc_ok: Optional[bool] = None       # None = Kopfzeile ohne CRC
        self.skipped = 0
        self.path = ""
        self.loaded = 0.0

    def __len__(self) -> int:
        return len(self.nodes)

    # --- Lesen ---
    @classmethod
    def parse(cls, data: bytes) -> "Nodelist":
        if len(data) > MAX_FILE:
            raise NodelistError("file too large")
        nl = cls()
        text = data.decode("latin-1")
        lines = text.split("\n")
        if len(lines) > MAX_LINES:
            raise NodelistError("too many lines")
        nl._header(data, lines[0].rstrip("\r") if lines else "")
        zone = net = hub = 0
        for raw in lines:
            line = raw.strip("\r\x1a ")
            if not line or line.startswith(";"):
                continue
            f = line.split(",")
            if len(f) < 7:
                nl.skipped += 1
                continue
            kw = f[0].strip().lower()
            if kw not in KINDS or not f[1].strip().isdigit() or int(f[1]) > 65535:
                nl.skipped += 1
                continue
            num = int(f[1])
            if kw == "zone":
                zone = net = num
                hub, number = 0, 0
            elif kw in ("region", "host"):
                if not zone:
                    nl.skipped += 1
                    continue
                net, hub, number = num, 0, 0
            else:
                if not zone or not net:
                    nl.skipped += 1
                    continue
                number = num
                if kw == "hub":
                    hub = num
            clean = lambda s: s.strip().replace("_", " ")[:60]
            node = Node(zone, net, number, KINDS[kw], clean(f[2]), clean(f[3]), clean(f[4]), f[5].strip()[:30],
                        f[6].strip()[:10], [x.strip()[:60] for x in f[7:] if x.strip()][:40],
                        hub=0 if kw in ("zone", "region", "host") else (0 if kw == "hub" else hub))
            nl.nodes[(zone, net, number)] = node
        if not nl.nodes:
            raise NodelistError("no nodes found")
        nl.loaded = time.time()
        return nl

    @classmethod
    def load(cls, path: Path) -> "Nodelist":
        path = Path(path)
        nl = cls.parse(read_raw(path))
        nl.path = path.name
        return nl

    def _header(self, data: bytes, first: str) -> None:
        self.title = first[:100].lstrip(";").strip() if first.startswith(";") else ""
        m = re.search(r"Day number\s+(\d{1,3})", first, re.I)
        self.day = int(m.group(1)) if m else 0
        c = re.search(r":\s*(\d{1,5})\s*$", first)
        if not c:
            return
        want = int(c.group(1))
        nl = data.find(b"\n")
        body = data[nl + 1:] if nl >= 0 else b""
        candidates = {body, body.rstrip(b"\x1a"), body.replace(b"\r\n", b"\n"), body.replace(b"\r\n", b"\n").rstrip(b"\x1a")}
        self.crc_ok = any(crc16(b) == want for b in candidates)

    # --- Abfragen ---
    def get(self, zone: int, net: int, node: int) -> Optional[Node]:
        return self.nodes.get((zone, net, node))

    def host_of(self, n: Node) -> Optional[Node]:
        return self.nodes.get((n.zone, n.net, 0))

    def hub_of(self, n: Node) -> Optional[Node]:
        return self.nodes.get((n.zone, n.net, n.hub)) if n.hub else None

    def search(self, text: str, limit: int = 30) -> List[Node]:
        """Adresse (auch Teile wie `240/10` oder `2:240/*`) oder Text in Name, Sysop, Ort."""
        q = text.strip().lower()
        if not q:
            return []
        out = []
        for key in sorted(self.nodes):
            n = self.nodes[key]
            if q in n.address.lower() or (("*" in q or "?" in q) and fnmatch.fnmatchcase(n.address, q)) \
                    or q in n.name.lower() or q in n.sysop.lower() or q in n.location.lower():
                out.append(n)
                if len(out) >= limit:
                    break
        return out


LIST_RE = re.compile(r"^(.+)\.(\d{3}|z\d\d|zip)(\.\d+)?$", re.I)
KEEP_PER_LIST = 4


def lists_in(directory: Path) -> Dict[str, List[Path]]:
    """Nodelisten eines Ordners, je Name (ohne die Tagesnummer) von alt nach neu."""
    out: Dict[str, List[Path]] = {}
    directory = Path(directory)
    if directory.is_dir():
        for p in directory.iterdir():
            m = LIST_RE.match(p.name)
            if m and p.is_file() and not p.is_symlink():
                out.setdefault(m.group(1).lower(), []).append(p)
    return {k: sorted(v, key=lambda p: (p.stat().st_mtime, p.name)) for k, v in out.items()}


def prune(directory: Path) -> None:
    """Von jeder Liste nur die letzten vier behalten; die Listen anderer Netze bleiben unberührt."""
    for files in lists_in(directory).values():
        for p in files[:-KEEP_PER_LIST]:
            p.unlink(missing_ok=True)


_cache: Dict[str, Tuple[Tuple[float, int], Optional["Nodelist"]]] = {}


def _cached(path: Path) -> Optional["Nodelist"]:
    st = path.stat()
    key = (st.st_mtime, st.st_size)
    hit = _cache.get(str(path))
    if not hit or hit[0] != key:
        try:
            hit = (key, Nodelist.load(path))
        except (NodelistError, OSError):
            hit = (key, None)
        _cache[str(path)] = hit
    return hit[1]


def merged(first: List["Nodelist"], directories: List[Path]) -> Optional["Nodelist"]:
    """Alle Listen aller Netze als eine. `first` sind die schon geladenen Hauptlisten, sie haben Vorrang."""
    parts = list(first)
    seen = {(n.path or "").lower() for n in parts}
    for directory in directories:
        for files in lists_in(directory).values():
            if files[-1].name.lower() in seen and any(n.path.lower() == files[-1].name.lower() for n in first):
                continue
            nl = _cached(files[-1])
            if nl is not None:
                parts.append(nl)
    if len(parts) < 2:
        return parts[0] if parts else None
    out = Nodelist()
    for nl in parts:
        for key, node in nl.nodes.items():
            out.nodes.setdefault(key, node)
    out.title = " + ".join(dict.fromkeys((n.path or "?").split(".")[0] for n in parts))
    out.loaded = time.time()
    out.parts = len(parts)
    return out


def find_latest(directory: Path, pattern: str) -> Optional[Path]:
    """Neueste passende Datei (ohne Rücksicht auf Groß-/Kleinschreibung; `.part` und Links werden ignoriert)."""
    best, best_key = None, None
    directory = Path(directory)
    if not directory.is_dir():
        return None
    for p in directory.iterdir():
        if p.is_symlink() or not p.is_file() or p.name.lower().endswith(".part"):
            continue
        if fnmatch.fnmatchcase(p.name.lower(), pattern.lower()):
            key = (p.stat().st_mtime, p.name)
            if best_key is None or key > best_key:
                best, best_key = p, key
    return best
