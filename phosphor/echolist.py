"""Echolisten einlesen (`FIDONET.NA`, `FILEBONE.NA`) und als Bereiche in `config/ftn.json` eintragen."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import List, Tuple

from .ftn import FtnConfig
from .terminal import clean_text

MAX_SIZE = 2 * 1024 * 1024
TAG = re.compile(r"^[A-Z0-9_.\-&$!]{1,60}$")


def parse(text: str) -> List[Tuple[str, str]]:
    """(Echoname, Beschreibung) je Zeile. Versteht „TAG Beschreibung“ und „Area TAG Stufe Flags Beschreibung“."""
    out, seen = [], set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in ";#%\x1a":
            continue
        words = line.split(None, 1)
        if words[0].lower() == "area":
            words = line.split(None, 4)[1:]
            tag, name = words[0] if words else "", words[3] if len(words) > 3 else ""
        else:
            tag, name = words[0], words[1] if len(words) > 1 else ""
        tag = tag.upper()
        if TAG.match(tag) and tag not in seen:
            seen.add(tag)
            out.append((tag, clean_text(name).strip()[:60]))
    return out


def local_name(tag: str, used: set) -> str:
    """Kürzel für den Bereich: höchstens 20 erlaubte Zeichen, eindeutig."""
    base = re.sub(r"[^a-z0-9_\-]", "_", tag.lower())[:20]
    name, n = base, 1
    while name in used:
        n += 1
        name = "%s%d" % (base[:20 - len(str(n))], n)
    used.add(name)
    return name


def merge(config: Path, entries: List[Tuple[str, str]], files: bool = False, link: str = "", group: str = "",
          apply: bool = True) -> List[str]:
    """Neue Echos eintragen, vorhandene bleiben unverändert. Gibt die neuen Namen zurück."""
    if not config.is_file():
        raise ValueError("%s fehlt: richte zuerst FidoNet ein (Handbuch, FidoNet-Einstieg)." % config)
    data = json.loads(config.read_text(encoding="utf-8"))
    holder = data.setdefault("tic", {}) if files else data
    areas = holder.setdefault("areas", {})
    known = {str(k).upper() for k in areas}
    used = {str(v.get("area") or k).lower() for k, v in areas.items() if isinstance(v, dict)}
    target = None
    if link:
        target = next((l for l in data.get("links", []) if str(l.get("name", "")).lower() == link.lower()), None)
        if target is None:
            raise ValueError("Diesen Link gibt es nicht: %s" % link)
    added = []
    for tag, name in entries:
        if tag in known:
            continue
        spec = {"area": local_name(tag, used), "name": name or tag}
        if group and not files:
            spec["group"] = group.upper()
        areas[tag] = spec
        added.append(tag)
    if target is not None and added:
        key = "tic_areas" if files else "areas"
        target[key] = list(target.get(key, [])) + added
    FtnConfig._from_data(data)                     # lieber jetzt scheitern als beim nächsten Start
    if apply and added:
        backup = config.with_name(config.name + ".vor-import")
        backup.write_bytes(config.read_bytes())
        tmp = config.with_name(config.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.chmod(tmp, config.stat().st_mode & 0o777)
        os.replace(tmp, config)
    return added


def read(path: Path) -> List[Tuple[str, str]]:
    if path.stat().st_size > MAX_SIZE:
        raise ValueError("Die Liste ist zu groß.")
    return parse(path.read_bytes().decode("cp437"))
