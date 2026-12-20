"""Verwaltung eines eigenen Netzes: Aufnahmeanträge, Adressvergabe, Infopaket und Nodelist.

Welches Netz Anträge annimmt, steht in ftn.json (`join_open`, `public_host` beim Netz). Ein angenommener Antrag wird als
Gegenstelle mit eigenen Passwörtern in ftn.json eingetragen; die BBS liest die Datei beim nächsten Start."""
from __future__ import annotations

import json
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ftn import Addr, FtnConfig
from .menus import action

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"          # ohne leicht Verwechselbares
HOST_RE = re.compile(r"^[A-Za-z0-9.\-]{1,100}(:\d{1,5})?$")


def raw_config(base: Path) -> Dict[str, Any]:
    path = Path(base) / "config" / "ftn.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def networks(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Die Netze der Datei mit Adresse; das Hauptnetz hat den Namen ""."""
    out = []
    for i, entry in enumerate([data] + list(data.get("networks", []))):
        if not entry.get("address"):
            continue
        out.append({"name": str(entry.get("name", "")).lower() if i else "",
                    "title": str(entry.get("title") or entry.get("name") or entry.get("domain") or "Hauptnetz"),
                    "entry": entry, "address": str(entry["address"]), "open": bool(entry.get("join_open"))})
    return out


def network(data: Dict[str, Any], name: str) -> Dict[str, Any]:
    for net in networks(data):
        if net["name"] == name:
            return net
    raise ValueError("Dieses Netz gibt es nicht.")


def next_address(entry: Dict[str, Any]) -> Addr:
    own = Addr.parse(entry["address"])
    used = {own.node}
    for link in entry.get("links", []):
        a = Addr.parse(link["address"])
        if (a.zone, a.net) == (own.zone, own.net):
            used.add(a.node)
    return Addr.parse("%d:%d/%d" % (own.zone, own.net, max(used) + 1))


def new_password() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(8))          # 8 Zeichen: mehr passt nicht in den Paketkopf


def add_member(data: Dict[str, Any], name: str, bbs_name: str, host: str = "") -> Dict[str, Any]:
    """Neue Gegenstelle in `data` eintragen und den Hub-Betrieb einschalten; liefert den Link."""
    entry = network(data, name)["entry"]
    address = next_address(entry)
    echoes = sorted(str(t).upper() for t in entry.get("areas", {}))
    link: Dict[str, Any] = {"name": bbs_name[:40], "address": str(address), "password": new_password(),
                            "areafix_password": new_password(), "areafix_allow": echoes, "areas": list(echoes),
                            "netmail": True}
    if host:
        link["host"], _, port = host.partition(":")
        if port:
            link["port"] = int(port)
    entry.setdefault("links", []).append(link)
    entry["hub"] = True
    return link


def infopack(data: Dict[str, Any], name: str, link: Dict[str, Any], sysop: str) -> str:
    net = network(data, name)
    entry = net["entry"]
    areas = entry.get("areas", {})
    echoes = "\n".join("  %-20s %s" % (t, areas[t].get("name", "")) for t in sorted(areas)) or "  (noch keine)"
    return "\n".join([
        "Willkommen im Netz %s! / Welcome to %s!" % (net["title"], net["title"]), "",
        "Deine Adresse / your address: %s" % link["address"],
        "Hub-Adresse / hub address:    %s%s" % (net["address"], "@" + entry["domain"] if entry.get("domain") else ""),
        "Rechner / host:               %s" % (entry.get("public_host") or "(beim Sysop erfragen / ask the sysop)"),
        "BinkP-Port:                   %d" % int(data.get("binkp_port", 0) or 24554),
        "BinkP-Passwort:               %s" % link["password"],
        "AreaFix-Passwort:             %s" % link["areafix_password"],
        "Sysop: %s" % sysop, "", "Echos:", echoes, "",
        "Echos bestellst du per Netmail an AreaFix (Betreff = AreaFix-Passwort, +ECHO oder -ECHO im Text).",
        "Order echoes by netmail to AreaFix (subject = AreaFix password, +ECHO or -ECHO in the text)."])


def nodelist(data: Dict[str, Any], name: str, sysop: str, details: Dict[str, Dict[str, str]],
             when: Optional[float] = None) -> str:
    """Nodelist des eigenen Netzes mit Zone, Host, eigenem Knoten und allen Gegenstellen (CRC im Kopf)."""
    net = network(data, name)
    entry = net["entry"]
    own = Addr.parse(entry["address"])
    stamp = time.localtime(when)

    def clean(text: str) -> str:
        return re.sub(r"\s+", "_", "".join(c for c in str(text) if c.isprintable() and c != ",").strip())[:40] or "-"

    def flags(host: str, port: int) -> str:
        return ",IBN:%d,INA:%s" % (port, host) if host else ""

    port = int(data.get("binkp_port", 0) or 24554)
    host = str(entry.get("public_host", ""))
    title = clean(net["title"])
    lines = ["Zone,%d,%s,-,%s,-Unpublished-,9600%s" % (own.zone, title, clean(sysop), flags(host, port)),
             "Host,%d,%s,-,%s,-Unpublished-,9600%s" % (own.net, title, clean(sysop), flags(host, port)),
             ",%d,%s,-,%s,-Unpublished-,9600%s" % (own.node, title + "_Hub", clean(sysop), flags(host, port))]
    for link in sorted(entry.get("links", []), key=lambda l: Addr.parse(l["address"]).node):
        a = Addr.parse(link["address"])
        if (a.zone, a.net) != (own.zone, own.net) or a.point or a.node == own.node or not link.get("active", True):
            continue
        info = details.get(str(a), {})
        lines.append(",%d,%s,%s,%s,-Unpublished-,9600%s" % (
            a.node, clean(info.get("bbs_name") or link.get("name")), clean(info.get("location", "")),
            clean(info.get("sysop", "")), flags(str(link.get("host", "")), int(link.get("port", 24554)))))
    body = ("".join(line + "\r\n" for line in lines) + "\x1a").encode("latin-1", "replace")
    from .nodelist import crc16
    head = ";A %s Nodelist for %s -- Day number %d : %05d\r\n" % (
        net["title"], time.strftime("%d.%m.%Y", stamp), stamp.tm_yday, crc16(body))
    return head + body.decode("latin-1")


@action("netjoin")
async def netjoin(s, arg: str) -> None:
    """Antrag auf eine Adresse in einem Netz dieser BBS stellen."""
    db = s.server.db
    open_nets = [n for n in networks(raw_config(s.server.base_dir)) if n["open"]]
    if arg:
        open_nets = [n for n in open_nets if n["name"] == arg.lower()]
    if not open_nets:
        await s.say("netjoin.none")
        return await s.pause()
    for i, net in enumerate(open_nets, 1):
        await s.term.send("  |15%d|07) %s |08(%s)\n" % (i, net["title"], net["address"]))
    pick = "1" if len(open_nets) == 1 else (await s.prompt("netjoin.which", 2)).strip()
    if not pick.isdigit() or not 1 <= int(pick) <= len(open_nets):
        return
    net = open_nets[int(pick) - 1]
    if db.application_of(s.user["id"], net["name"], "open"):
        await s.say("netjoin.pending")
        return await s.pause()
    await s.say("netjoin.intro", net=net["title"])
    bbs_name = (await s.prompt("netjoin.bbs", 40)).strip()
    if not bbs_name:
        return
    location = (await s.prompt("netjoin.location", 40)).strip()
    host = (await s.prompt("netjoin.host", 100)).strip()
    if host and not HOST_RE.match(host):
        await s.say("netjoin.badhost")
        return await s.pause()
    note = (await s.prompt("netjoin.note", 70)).strip()
    if not await s.confirm("netjoin.send"):
        return
    db.add_application(s.user["id"], net["name"], bbs_name, location, host, note)
    sysop = db.get_user_by_handle(s.server.config.sysop_name)
    if sysop:
        db.send_mail(s.user["id"], sysop["id"], "Netz-Antrag: %s" % bbs_name[:40],
                     "Netz: %s\nBBS: %s\nOrt: %s\nRechner: %s\nHinweis: %s\n\nAnnehmen oder ablehnen in der Oberfläche "
                     "unter Netzwerk → Eigenes Netz." % (net["title"], bbs_name, location, host, note))
    await s.say("netjoin.sent")
    await s.pause()
