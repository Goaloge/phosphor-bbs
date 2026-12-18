"""Länder sperren: Verbindungen aus bestimmten Ländern abweisen.

Die Einstellung `block_countries` nennt Länder als zweibuchstabige ISO-Kürzel („RU, CN“). Die Adressbereiche je Land
liegen als Textlisten in `config/countries/`: `ru.zone` (IPv4) und `ru.v6.zone` (IPv6), ein Bereich pro Zeile (CIDR,
`#` beginnt einen Kommentar). Solche Listen gibt es frei zum Herunterladen, zum Beispiel von ipdeny.com; der Befehl
`python3 -m phosphor countries ru cn` holt sie. Nichts wird mitgeliefert und nichts selbst geladen.

Die Zuordnung ist nur so gut wie die Listen: Wer über ein VPN oder einen Proxy kommt, erscheint aus einem anderen Land."""
from __future__ import annotations

import bisect
import ipaddress
import re
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CODE = re.compile(r"^[a-z]{2}$")
MAX_FILE = 8 << 20
CHECK_EVERY = 10.0
URL4 = "https://www.ipdeny.com/ipblocks/data/countries/%s.zone"
URL6 = "https://www.ipdeny.com/ipv6/ipaddresses/blocks/%s.zone"


def parse_codes(text: str) -> List[str]:
    """„RU, cn ru“ -> ['ru', 'cn']; ungültige Kürzel fallen weg."""
    out: List[str] = []
    for w in re.split(r"[\s,;]+", (text or "").strip().lower()):
        if CODE.match(w) and w not in out:
            out.append(w)
    return out


def parse_zone(text: str) -> List[Tuple[int, int, int]]:
    """Zeilen mit Adressbereichen -> sortierte, zusammengelegte (Version, Anfang, Ende)."""
    nets = []
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        try:
            nets.append(ipaddress.ip_network(body, strict=False))
        except ValueError:
            continue
    out: List[Tuple[int, int, int]] = []
    for v in (4, 6):
        for n in ipaddress.collapse_addresses([n for n in nets if n.version == v]):
            out.append((v, int(n.network_address), int(n.broadcast_address)))
    return out


class CountryBlock:
    def __init__(self, base: Path, codes_text: str = ""):
        self.dir = Path(base) / "config" / "countries"
        self.codes = parse_codes(codes_text)
        self._ranges: Dict[Tuple[int, str], Tuple[List[int], List[int]]] = {}
        self._stamp: Dict[str, Tuple[float, int]] = {}
        self._checked = float("-inf")

    def set_codes(self, codes_text: str) -> None:
        self.codes = parse_codes(codes_text)
        self._checked = float("-inf")

    def files(self, code: str) -> List[Path]:
        return [self.dir / (code + ".zone"), self.dir / (code + ".v6.zone")]

    def missing(self) -> List[str]:
        """Gesperrte Länder, für die keine Liste vorhanden ist (sie sperren dann nichts)."""
        return [c for c in self.codes if not any(f.is_file() for f in self.files(c))]

    def _refresh(self) -> None:
        now = time.monotonic()
        if now - self._checked < CHECK_EVERY:
            return
        self._checked = now
        stamps: Dict[str, Tuple[float, int]] = {}
        for c in self.codes:
            for f in self.files(c):
                try:
                    st = f.stat()
                except OSError:
                    continue
                stamps[str(f)] = (st.st_mtime, st.st_size)
        if stamps == self._stamp and self._ranges:
            return
        self._stamp = stamps
        self._ranges = {}
        for c in self.codes:
            per: Dict[int, List[Tuple[int, int]]] = {4: [], 6: []}
            for f in self.files(c):
                try:
                    if f.stat().st_size > MAX_FILE:
                        continue
                    text = f.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for v, a, b in parse_zone(text):
                    per[v].append((a, b))
            for v in (4, 6):
                rs = sorted(per[v])
                self._ranges[(v, c)] = ([a for a, _ in rs], [b for _, b in rs])

    def blocked(self, ip: str) -> Optional[str]:
        """Das gesperrte Land (Kürzel) dieser Adresse, sonst None."""
        if not self.codes:
            return None
        try:
            addr = ipaddress.ip_address(ip.split("%", 1)[0])
        except ValueError:
            return None
        if addr.version == 6 and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        self._refresh()
        n = int(addr)
        for c in self.codes:
            starts, ends = self._ranges.get((addr.version, c), ([], []))
            i = bisect.bisect_right(starts, n) - 1
            if i >= 0 and n <= ends[i]:
                return c
        return None


def fetch(base: Path, codes: List[str], opener=urllib.request.urlopen) -> Dict[str, str]:
    """Lädt die Listen der Länder nach config/countries/. Liefert {Kürzel: 'ok' oder Fehlertext}."""
    dest = Path(base) / "config" / "countries"
    dest.mkdir(parents=True, exist_ok=True)
    out: Dict[str, str] = {}
    for c in codes:
        if not CODE.match(c):
            out[c] = "kein Länderkürzel"
            continue
        try:
            for url, name in ((URL4 % c, c + ".zone"), (URL6 % c, c + ".v6.zone")):
                try:
                    with opener(url, timeout=30) as r:
                        data = r.read(MAX_FILE + 1)
                except Exception as exc:                          # IPv6-Liste kann fehlen: nicht schlimm
                    if name.endswith(".v6.zone"):
                        continue
                    raise exc
                if len(data) > MAX_FILE:
                    raise ValueError("Liste zu groß")
                text = data.decode("utf-8", errors="replace")
                if not parse_zone(text):
                    raise ValueError("keine Adressbereiche gefunden")
                (dest / name).write_text(text, encoding="utf-8")
            out[c] = "ok"
        except Exception as exc:
            out[c] = str(exc) or exc.__class__.__name__
    return out
