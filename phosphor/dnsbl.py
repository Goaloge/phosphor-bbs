"""DNS-Sperrlisten (DNSBL): neue Verbindungen gegen die in `dnsbl` genannten Zonen prüfen."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from typing import Dict, List, Tuple

TIMEOUT = 3.0
CACHE_SECONDS = 3600
_cache: Dict[Tuple[str, str], Tuple[float, bool]] = {}


def zones(text: str) -> List[str]:
    return [z.strip().strip(".") for z in text.split(",") if z.strip().strip(".")]


def query_name(ip: str, zone: str) -> str:
    """Abfragename für eine öffentliche IPv4-Adresse, sonst ""."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ""
    addr = getattr(addr, "ipv4_mapped", None) or addr
    if addr.version != 4 or not addr.is_global:
        return ""
    return ".".join(reversed(str(addr).split("."))) + "." + zone


async def _lookup(name: str) -> List[str]:
    rows = await asyncio.get_running_loop().getaddrinfo(name, None, family=socket.AF_INET)
    return [r[4][0] for r in rows]


async def listed(ip: str, text: str) -> str:
    """Name der ersten Liste, die die Adresse führt, sonst "". Fehler und Zeitüberschreitung lassen durch."""
    for zone in zones(text):
        name = query_name(ip, zone)
        if not name:
            continue
        cached = _cache.get((ip, zone))
        if cached and cached[0] > time.time():
            hit = cached[1]
        else:
            try:
                answers = await asyncio.wait_for(_lookup(name), TIMEOUT)
            except (OSError, asyncio.TimeoutError, UnicodeError):
                answers = []
            # 127.255.255.x ist eine Fehlermeldung der Liste (etwa „Anfrage gesperrt“), kein Treffer
            hit = any(a.startswith("127.") and not a.startswith("127.255.255.") for a in answers)
            if len(_cache) > 5000:
                _cache.clear()
            _cache[(ip, zone)] = (time.time() + CACHE_SECONDS, hit)
        if hit:
            return zone
    return ""
