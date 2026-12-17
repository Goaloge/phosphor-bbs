"""IP-Blacklist und -Whitelist.

Zwei Textdateien in `config/`: `ip_blacklist.txt` und `ip_whitelist.txt`. Pro Zeile eine Adresse (`203.0.113.7`),
ein Netz (`198.51.100.0/24`, `2001:db8::/32`) oder beides mit Kommentar (`# ...`). Leere Zeilen und Kommentarzeilen sind erlaubt.

- **Blacklist:** Verbindungen von diesen Adressen werden bei allen Zugängen (Telnet, TLS, SSH, Web, NNTP, SMTP, BinkP) sofort abgewiesen.
- **Whitelist:** Diese Adressen werden nie gesperrt (weder Blacklist noch Sperre nach Fehlversuchen) und unterliegen nicht der Grenze
  pro IP. Die Whitelist gewinnt gegen die Blacklist.

Die Dateien werden bei Änderung selbst neu gelesen. Große Listen (zum Beispiel ganze Länder-Netzlisten, die man selbst aus einer
Quelle seiner Wahl zusammenstellt) sind kein Problem: IPv4-Netze werden zusammengefasst und per Bisektion durchsucht.
"""
from __future__ import annotations

import bisect
import ipaddress
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

log = logging.getLogger("phosphor.iplists")
MAX_ENTRIES = 200_000
MAX_FILE = 8 * 1024 * 1024
RECHECK_SECONDS = 5.0
NAMES = {"black": "ip_blacklist.txt", "white": "ip_whitelist.txt"}


def normalise(ip: str) -> Optional[ipaddress._BaseAddress]:
    """Adresse lesen; IPv4-in-IPv6 (::ffff:1.2.3.4) wird zu IPv4. Ungültiges liefert None."""
    try:
        addr = ipaddress.ip_address(ip.strip().split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def parse_entry(text: str) -> ipaddress._BaseNetwork:
    """Eine Zeile (ohne Kommentar) in ein Netz wandeln; ValueError bei ungültiger Eingabe. Host-Bits dürfen gesetzt sein."""
    text = text.strip()
    if not text or len(text) > 64:
        raise ValueError("leer oder zu lang")
    net = ipaddress.ip_network(text, strict=False)
    if isinstance(net, ipaddress.IPv6Network) and net.network_address.ipv4_mapped is not None:
        raise ValueError("IPv4-in-IPv6 bitte als IPv4 eintragen")
    return net


class _Set:
    def __init__(self) -> None:
        self.v4: List[Tuple[int, int]] = []          # zusammengefasste, sortierte (Start, Ende)
        self.starts: List[int] = []
        self.v6: List[ipaddress.IPv6Network] = []
        self.count = 0
        self.errors = 0

    def build(self, nets: List[ipaddress._BaseNetwork]) -> None:
        raw4 = sorted((int(n.network_address), int(n.broadcast_address)) for n in nets if n.version == 4)
        merged: List[Tuple[int, int]] = []
        for s, e in raw4:
            if merged and s <= merged[-1][1] + 1:
                if e > merged[-1][1]:
                    merged[-1] = (merged[-1][0], e)
            else:
                merged.append((s, e))
        self.v4, self.starts = merged, [s for s, _ in merged]
        self.v6 = [n for n in nets if n.version == 6]
        self.count = len(nets)

    def contains(self, addr: ipaddress._BaseAddress) -> bool:
        if addr.version == 4:
            i = bisect.bisect_right(self.starts, int(addr)) - 1
            return i >= 0 and self.v4[i][0] <= int(addr) <= self.v4[i][1]
        return any(addr in n for n in self.v6)


class IpLists:
    def __init__(self, config_dir: Path):
        self.dir = Path(config_dir)
        self._sets: Dict[str, _Set] = {"black": _Set(), "white": _Set()}
        self._stamp: Dict[str, Tuple[float, int]] = {}
        self._checked = float("-inf")             # monotonic() kann klein sein: nie darauf verlassen, dass 0 weit zurückliegt

    def path(self, which: str) -> Path:
        return self.dir / NAMES[which]

    def _refresh(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._checked < RECHECK_SECONDS:
            return
        self._checked = now
        for which in NAMES:
            p = self.path(which)
            try:
                st = p.stat()
                stamp = (st.st_mtime, st.st_size)
            except OSError:
                stamp = (0.0, -1)
            if self._stamp.get(which) == stamp:
                continue
            self._stamp[which] = stamp
            self._sets[which] = self._load(p, stamp[1])

    @staticmethod
    def _load(path: Path, size: int) -> _Set:
        s = _Set()
        if size < 0:
            return s
        if size > MAX_FILE:
            log.error("%s ist zu groß (%d Bytes), wird ignoriert", path.name, size)
            return s
        nets: List[ipaddress._BaseNetwork] = []
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            log.error("%s nicht lesbar: %s", path.name, exc)
            return s
        for line in lines:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            try:
                nets.append(parse_entry(line))
            except ValueError:
                s.errors += 1
                continue
            if len(nets) >= MAX_ENTRIES:
                log.error("%s: mehr als %d Einträge, der Rest wird ignoriert", path.name, MAX_ENTRIES)
                break
        s.build(nets)
        if s.errors:
            log.warning("%s: %d ungültige Zeile(n) übersprungen", path.name, s.errors)
        return s

    def whitelisted(self, ip: str) -> bool:
        addr = normalise(ip)
        if addr is None:
            return False
        self._refresh()
        return self._sets["white"].contains(addr)

    def blacklisted(self, ip: str) -> bool:
        """True, wenn die Adresse auf der Blacklist steht und nicht auf der Whitelist."""
        addr = normalise(ip)
        if addr is None:
            return False
        self._refresh()
        return self._sets["black"].contains(addr) and not self._sets["white"].contains(addr)

    # --- Pflege (Sysop-Menü, Oberfläche) -------------------------------------
    def entries(self, which: str) -> List[str]:
        """Die Zeilen mit Einträgen (ohne Kommentare) so, wie sie in der Datei stehen."""
        try:
            lines = self.path(which).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            body = line.split("#", 1)[0].strip()
            if body:
                out.append(body)
        return out

    def add(self, which: str, text: str, note: str = "") -> str:
        """Eintrag anfügen. Liefert den gespeicherten Eintrag (normalisiert); ValueError bei ungültiger Eingabe."""
        entry = str(parse_entry(text))
        if entry in self.entries(which):
            raise ValueError("Steht schon in der Liste.")
        note = "".join(ch for ch in note if ch.isprintable() and ch not in "#\r\n")[:60].strip()
        p = self.path(which)
        p.parent.mkdir(parents=True, exist_ok=True)
        existing = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        if existing and not existing.endswith("\n"):
            existing += "\n"
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(existing + entry + ("  # " + note if note else "") + "\n", encoding="utf-8")
        os.replace(str(tmp), str(p))
        self._refresh(force=True)
        return entry

    def remove(self, which: str, text: str) -> bool:
        """Eintrag entfernen (Kommentar der Zeile geht mit). True, wenn er vorhanden war."""
        entry = str(parse_entry(text))
        p = self.path(which)
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return False
        keep, found = [], False
        for line in lines:
            body = line.split("#", 1)[0].strip()
            if body:
                try:
                    if str(parse_entry(body)) == entry:
                        found = True
                        continue
                except ValueError:
                    pass
            keep.append(line)
        if found:
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
            os.replace(str(tmp), str(p))
            self._refresh(force=True)
        return found

    def summary(self) -> Dict[str, int]:
        self._refresh(force=True)
        return {"blacklist": self._sets["black"].count, "whitelist": self._sets["white"].count}
