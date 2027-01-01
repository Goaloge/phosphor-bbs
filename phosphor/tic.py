"""TIC-Dateiverteilung (FTS-5006) und FREQ-Dateianforderung (FTS-0006) für FidoNet.

TIC: Zu jeder per BinkP gelieferten Datei gehört eine `.TIC`-Steuerdatei (Bereich, Dateiname, Größe, CRC32,
Beschreibung, Passwort, Path/Seenby). Das BBS prüft Absender, Passwort, Bereichsrecht, Größe und CRC32, legt die
Datei im zugeordneten Dateibereich ab und gibt sie im Hub-Betrieb an abonnierte Links weiter.

FREQ: Ein Link schickt eine `.REQ`-Datei mit Dateinamen (Platzhalter `*` und `?` erlaubt, Passwort als `!pw`);
wir antworten in derselben BinkP-Sitzung mit den freigegebenen Dateien. Umgekehrt kann der Sysop bei einem Link
Dateien anfordern; die Antworten landen in `data/ftn/freq_in` (oder im Dateibereich `import_area`).
"""
from __future__ import annotations

import fnmatch
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import tempfile
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import colordesc, descriptions
from .ftn import Addr
from .files import safe_name
from .nodelist import Nodelist, NodelistError, prune, read_raw

log = logging.getLogger("phosphor.tic")
TIC_MAX = 64 * 1024
MAX_LINES = 400
MAX_REPLACE = 20
PENDING_DAYS = 3                       # so lange wartet eine .TIC auf ihre Datei
FILE_RE = re.compile(r"^[A-Za-z0-9_.\-+()\[\]]{1,80}$")
AREA_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
PATTERN_RE = re.compile(r"^[A-Za-z0-9_.\-+*?]{1,80}$")
ADDR_RE = re.compile(r"\d{1,5}:\d{1,5}/\d{1,5}")


class TicError(Exception):
    pass


@dataclass
class Tic:
    area: str = ""
    file: str = ""
    size: Optional[int] = None
    crc: Optional[int] = None
    desc: str = ""
    ldesc: List[str] = field(default_factory=list)
    origin: str = ""
    from_: str = ""
    to: str = ""
    pw: str = ""
    replaces: str = ""
    magic: str = ""
    areadesc: str = ""
    seenby: List[str] = field(default_factory=list)
    path: List[str] = field(default_factory=list)


def _clean(text: str, limit: int = 300) -> str:
    return "".join(c for c in text if c >= " " and c != "\x7f")[:limit].strip()


def _addr_of(entry: str) -> str:
    m = ADDR_RE.search(entry)
    return m.group(0) if m else ""


def parse(data: bytes) -> Tic:
    if len(data) > TIC_MAX:
        raise TicError("TIC too large")
    lines = data.decode("latin-1").replace("\r", "\n").split("\n")
    if len(lines) > MAX_LINES * 2:
        raise TicError("TIC has too many lines")
    t = Tic()
    seen = set()
    for raw in lines[:MAX_LINES * 2]:
        whole = raw.rstrip(" \t")
        raw = raw.strip()
        if not raw or raw.startswith(";"):
            continue
        key, _, val = raw.partition(" ")
        key, val = key.lower(), _clean(val)
        if key in ("seenby", "path"):
            if len(getattr(t, key)) < 200:
                getattr(t, key).append(val)
        elif key == "ldesc":
            if len(t.ldesc) < 50:
                t.ldesc.append("".join(c for c in whole.lstrip()[6:] if c >= " " and c != "\x7f")[:300])            # Einrückungen gehören zur Textgrafik
        elif key in seen:
            continue
        else:
            seen.add(key)
            if key == "area":
                t.area = val.upper()
            elif key == "file":
                t.file = val
            elif key == "size":
                t.size = int(val) if val.isdigit() and len(val) < 12 else None
            elif key == "crc":
                t.crc = int(val, 16) if re.fullmatch(r"[0-9A-Fa-f]{1,8}", val) else None
            elif key == "desc":
                t.desc = val
            elif key == "origin":
                t.origin = val
            elif key == "from":
                t.from_ = val
            elif key == "to":
                t.to = val
            elif key == "pw":
                t.pw = val
            elif key == "replaces":
                t.replaces = val
            elif key == "magic":
                t.magic = val
            elif key == "areadesc":
                t.areadesc = val
    # Beschreibungen kommen oft im DOS-Zeichensatz (Textgrafik): nach Augenschein lesen wie eine FILE_ID.DIZ
    raw_desc = [t.desc] + t.ldesc
    t.desc, *t.ldesc = descriptions.decode("\n".join(raw_desc).encode("latin-1")).split("\n")
    if not AREA_RE.match(t.area):
        raise TicError("bad or missing Area")
    if not FILE_RE.match(t.file) or t.file in (".", ".."):
        raise TicError("bad or missing File name")
    if t.crc is None:
        raise TicError("Crc missing or invalid")
    if t.replaces and not PATTERN_RE.match(t.replaces):
        t.replaces = ""
    return t


def format_tic(t: Tic) -> bytes:
    lines = ["Area " + t.area]
    if t.areadesc:
        lines.append("Areadesc " + t.areadesc)
    if t.origin:
        lines.append("Origin " + t.origin)
    lines += ["From " + t.from_, "To " + t.to, "File " + t.file]
    if t.size is not None:
        lines.append("Size %d" % t.size)
    lines.append("Crc %08X" % (t.crc or 0))
    lines.append("Created by Phosphor BBS")
    if t.desc:
        lines.append("Desc " + t.desc)
    lines += ["LDesc " + x for x in t.ldesc]
    if t.replaces:
        lines.append("Replaces " + t.replaces)
    if t.magic:
        lines.append("Magic " + t.magic)
    lines += ["Seenby " + x for x in t.seenby]
    lines += ["Path " + x for x in t.path]
    lines.append("Pw " + t.pw)
    text = "\r\n".join(lines) + "\r\n"
    try:
        return text.encode("latin-1")
    except UnicodeEncodeError:                                          # Textgrafik in der Beschreibung
        return text.encode("cp437", "replace")


def crc32_file(path: Path) -> int:
    crc = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _short(a: Addr) -> str:
    return "%d:%d/%d" % (a.zone, a.net, a.node)


# --- Gemeinsames: Datei in einen Dateibereich legen ------------------------------------------------
def _sysop_id(mgr) -> int:
    db = mgr.server.db
    user = db.get_user_by_handle(mgr.server.config.sysop_name)
    if user is None:
        row = db.conn.execute("SELECT id FROM users WHERE level>=200 ORDER BY id LIMIT 1").fetchone()
        if row is None:
            raise TicError("no sysop account to own the file")
        return row[0]
    return user["id"]


def import_file(mgr, path: Path, local_area: str, name: str, description: str, sha: Optional[str] = None) -> Tuple[Optional[int], str]:
    """Datei (verschiebt `path`) in den Dateibereich legen. Gibt (Datei-Id, "") oder (None, Grund) zurück."""
    db = mgr.server.db
    area = db.file_area_by_tag(local_area)
    if area is None:
        return None, "file area %s missing" % local_area
    size = path.stat().st_size
    if size == 0:
        return None, "empty file"
    sha = sha or sha256_file(path)
    if db.find_file_by_hash(sha):
        return None, "duplicate"
    diz, source = descriptions.describe(path, ("file_id",), safe_name(name))       # FILE_ID.DIZ aus dem Archiv geht vor
    text = diz if source == "file_id" else descriptions.clean(description, True)
    fid = db.add_file(area["id"], safe_name(name), text, size, sha, _sysop_id(mgr), "ok")
    try:
        mgr.server.storage.place(fid, path, area["id"], safe_name(name))
    except (OSError, ValueError) as exc:
        db.delete_file(fid)
        return None, "cannot store: %s" % exc
    return fid, ""


class TicHandler:
    def __init__(self, mgr):
        self.mgr = mgr

    @property
    def cfg(self):
        return self.mgr.cfg

    # --- Bereiche ---
    def ensure_areas(self) -> None:
        db = self.mgr.server.db
        for tag, spec in self.cfg.tic_areas.items():
            local = str(spec.get("area") or tag.lower())
            if not re.match(r"^[A-Za-z0-9_\-]{1,20}$", local):
                log.error("TIC: ungültiger Bereichsname %r", local)
                continue
            if db.file_area_by_tag(local) is None:
                db.create_file_area(local, str(spec.get("name") or tag), "FidoNet file area %s" % tag,
                                    read_level=0, download_level=10, upload_level=255)

    def local_area(self, tag: str) -> Optional[str]:
        spec = self.cfg.tic_areas.get(tag.upper())
        return None if spec is None else str(spec.get("area") or tag.lower())

    @staticmethod
    def link_allows(link, tag: str) -> bool:
        return "*" in link.tic_areas or tag.upper() in link.tic_areas or tag.upper() in link.tic_add

    # --- Eigene Dateien verteilen (Auto-Hatch) ---
    def _seen(self) -> Dict[str, List[str]]:
        try:
            data = json.loads((self.mgr.inbound.parent / "hatched.json").read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _store_seen(self, data: Dict[str, List[str]]) -> None:
        path = self.mgr.inbound.parent / "hatched.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)

    def remember(self, local: str, sha: str) -> None:
        data = self._seen()
        for tag in self.cfg.tic_areas:
            if tag in data and self.local_area(tag) == local and sha not in data[tag]:
                data[tag].append(sha)
                self._store_seen(data)

    def hatch(self) -> int:
        """Neue Dateien der Bereiche mit `"hatch": true` an die Links schicken. Liefert die Zahl der Dateien."""
        if not self.cfg.tic_enabled:
            return 0
        db = self.mgr.server.db
        data, sent, changed = self._seen(), 0, False
        for tag, spec in self.cfg.tic_areas.items():
            if not spec.get("hatch"):
                changed |= data.pop(tag, None) is not None          # später wieder an: Bestand gilt erneut als bekannt
                continue
            area = db.file_area_by_tag(self.local_area(tag))
            if area is None:
                continue
            files = db.list_files(area["id"])
            if tag not in data:                                     # beim Einschalten: den Bestand nicht verschicken
                data[tag] = [f["sha256"] for f in files]
                changed = True
                continue
            known = set(data[tag])
            targets = [l for l in self.mgr.cfg.links if l.tic_password and l.receives(tag)]
            for f in files:
                if f["sha256"] in known:
                    continue
                result = self._hatch_one(tag, f, targets)
                if result is None:                                  # gleicher Name liegt noch im Ausgang: später
                    continue
                sent += result
                data[tag].append(f["sha256"])
                known.add(f["sha256"])
                changed = True
        if changed:
            self._store_seen(data)
        return sent

    def _hatch_one(self, tag: str, f: Dict[str, Any], targets) -> Optional[int]:
        mgr = self.mgr
        name = f["name"]
        path = mgr.server.storage.path(f)
        if not FILE_RE.match(name) or name.lower().endswith(".tic"):
            log.warning("Auto-Hatch: %r geht nicht, der Name ist für TIC ungeeignet", name)
            return 0
        if not targets:
            return 0
        if not path.is_file() or any((mgr.out_dir(l) / name).exists() for l in targets):
            return None
        ours = _short(mgr.cfg.address)
        crc, size = crc32_file(path), path.stat().st_size
        lines = [_clean(x) for x in colordesc.strip(str(f.get("description") or "")).splitlines() if x.strip()][:20]
        seen = [ours] + [_short(l.address) for l in targets]
        stamp = time.strftime("%a %b %d %H:%M:%S %Y UTC", time.gmtime())
        for link in targets:
            tic = Tic(area=tag, file=name, size=size, crc=crc, desc=lines[0] if lines else name, ldesc=lines[1:] and lines,
                      origin=ours, from_=ours, to=_short(link.address), pw=link.tic_password, seenby=seen,
                      path=["%s %d %s Phosphor" % (ours, int(time.time()), stamp)])
            d = mgr.out_dir(link)
            shutil.copyfile(path, d / name)
            n = 0
            while (d / ("%08x.tic" % ((int(time.time() * 100) + n) & 0xFFFFFFFF))).exists():
                n += 1
            (d / ("%08x.tic" % ((int(time.time() * 100) + n) & 0xFFFFFFFF))).write_bytes(format_tic(tic))
            mgr.server.audit("ftn tic: %s hatched to %s" % (name, link.address))
        return 1

    # --- Eingang ---
    def process(self, res: Dict[str, int]) -> None:
        inbound = self.mgr.inbound
        for p in sorted(inbound.iterdir()):
            if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".tic":
                try:
                    self._one(p, res)
                except Exception:
                    log.exception("TIC %s", p.name)
                    self._reject(p, None, res, "internal error")

    def _reject(self, tic_path: Path, data_path: Optional[Path], res: Dict[str, int], why: str) -> None:
        log.warning("TIC %s abgelehnt: %s", tic_path.name, why)
        res["bad"] += 1
        stamp = "%d_" % time.time()
        for p in (tic_path, data_path):
            if p is not None and p.exists():
                shutil.move(str(p), str(self.mgr.bad / (stamp + p.name)))

    def _find_file(self, name: str) -> Optional[Path]:
        want = name.lower()
        for p in self.mgr.inbound.iterdir():
            n = p.name.lower()
            if p.is_file() and not p.is_symlink() and p.suffix.lower() not in (".tic", ".part") and (
                    n == want or re.fullmatch(r"\d+_" + re.escape(want), n)):
                return p
        return None

    def hand_over(self, p: Path, managers: List) -> None:
        """TIC eines fremden Netzes weiterreichen. Das Passwort prüft erst der Empfänger."""
        if p.stat().st_size > TIC_MAX:
            return
        try:
            tic = parse(p.read_bytes())
            frm = Addr.parse(_addr_of(tic.from_))
        except (TicError, ValueError):
            return                                                   # lehnt process() ab
        if self.mgr.link_for(frm) is not None:
            return
        other = next((m for m in managers if m is not self.mgr and m.link_for(frm) is not None), None)
        if other is None:
            return
        for src in (self._find_file(tic.file), p):                   # erst die Datei, dann die TIC
            if src is not None:
                dst = other.inbound / src.name
                if dst.exists():
                    dst = other.inbound / ("%d_%s" % (time.time(), src.name))
                shutil.move(str(src), str(dst))

    def _one(self, p: Path, res: Dict[str, int]) -> None:
        mgr = self.mgr
        tic = None
        try:
            if p.stat().st_size > TIC_MAX:
                raise TicError("TIC too large")
            tic = parse(p.read_bytes())
            sender = self._authenticate(tic)
            local = self.local_area(tic.area) or self.mgr.auto_file_area(sender, tic.area, tic.areadesc)
            if tic.areadesc:
                self.mgr.learn_descriptions("f", tic.area, tic.areadesc)       # Areadesc: Beschreibung des Bereichs vom Hub
            if local is None:
                raise TicError("area %s not configured" % tic.area)
            if not self.link_allows(sender, tic.area):
                raise TicError("%s may not send area %s" % (sender.address, tic.area))
        except (TicError, OSError) as exc:
            return self._reject(p, self._find_file(tic.file) if tic is not None else None, res, str(exc))
        data = self._find_file(tic.file)
        if data is None:
            if time.time() - p.stat().st_mtime > PENDING_DAYS * 86400:
                self._reject(p, None, res, "file %s never arrived" % tic.file)
            return                                                   # wartet auf die Datei
        size = data.stat().st_size
        if tic.size is not None and tic.size != size:
            return self._reject(p, data, res, "size mismatch (%d, TIC says %d)" % (size, tic.size))
        if crc32_file(data) != tic.crc:
            return self._reject(p, data, res, "CRC32 mismatch for %s" % tic.file)
        ours = _short(mgr.cfg.address)
        if any(_addr_of(x) == ours for x in tic.path):
            res["dupes"] += 1
            p.unlink(missing_ok=True)
            data.unlink(missing_ok=True)
            return
        sha = sha256_file(data)
        try:
            fid, why = import_file(mgr, data, local, tic.file, "\n".join(tic.ldesc) if tic.ldesc else tic.desc, sha)
        except TicError as exc:
            return self._reject(p, data, res, str(exc))
        p.unlink(missing_ok=True)
        if fid is None:
            if why == "duplicate":
                res["dupes"] += 1
                data.unlink(missing_ok=True)
                return
            return self._reject(p, data, res, why)
        res["tic"] += 1
        mgr.server.plugins.post("file_received", area={"tag": str(local)}, name=tic.file, file_id=fid)
        self.remember(local, sha)                   # Empfangenes wird nie selbst wieder verteilt
        mgr.server.audit("ftn tic: %s -> %s (%d bytes) from %s" % (tic.file, local, size, sender.address))
        self._replace(tic, local, fid)
        self._feed_nodelist(tic.file, mgr.server.storage.path({"id": fid}), res)
        if mgr.cfg.hub:
            self._forward(tic, sender, mgr.server.storage.path({"id": fid}))

    def _feed_nodelist(self, name: str, stored: Path, res: Dict[str, int]) -> None:
        """Eine Nodelist oder Nodediff aus einem TIC-Bereich auch in den Nodelist-Browser übernehmen (Einstellung wie beim Eingang).
        Geprüft wird an einer Kopie, die Datei im Bereich bleibt."""
        m = re.match(r"^node(list|diff)\.([a-z]\d\d|\d{3}|zip)$", name, re.I)
        if not self.mgr.cfg.nodelist_accept_inbound:
            return
        if not m:
            return self._feed_named_nodelist(name, stored, res)
        with tempfile.TemporaryDirectory(dir=str(self.mgr.nodelist_dir.parent)) as tmp:
            copy = Path(tmp) / name
            shutil.copyfile(stored, copy)
            accept = self.mgr._accept_nodelist if m.group(1).lower() == "list" else self.mgr._accept_nodediff
            accept(copy, res)

    def _feed_named_nodelist(self, name: str, stored: Path, res: Dict[str, int]) -> None:
        """Netze nennen ihre Liste oft nach sich selbst (CNET.001, FSXNET.Z01, MICRONET.001). Übernommen wird eine Datei
        nur, wenn sie sich wie eine Nodelist liest, die CRC stimmt und sie die eigene Zone enthält."""
        if not re.match(r"^[a-z0-9_\-]{2,20}\.(z\d\d|\d{3}|zip)$", name, re.I):
            return
        try:
            raw = read_raw(stored)
            if not raw.startswith(b";") or b"Day number" not in raw[:200]:
                return
            nl = Nodelist.parse(raw)
        except (NodelistError, OSError):
            return
        if nl.crc_ok is not True or not nl.day or not any(k[0] == self.mgr.cfg.address.zone for k in nl.nodes):
            return
        (self.mgr.nodelist_dir / ("nodelist.%03d" % nl.day)).write_bytes(raw)
        prune(self.mgr.nodelist_dir)
        res["nodelist"] += 1
        self.mgr.server.audit("ftn: new nodelist %s (%d nodes)" % (name, len(nl)))
        self.mgr.reload_nodelist(force=True)

    def _authenticate(self, tic: Tic):
        try:
            frm = Addr.parse(_addr_of(tic.from_))
        except ValueError:
            raise TicError("From address missing or invalid")
        link = self.mgr.link_for(frm)
        if link is None:
            raise TicError("TIC from unknown node %s" % tic.from_[:40])
        if not link.tic_password or not hmac.compare_digest(tic.pw.lower().encode("utf-8", "replace"),
                                                             link.tic_password.lower().encode("utf-8", "replace")):
            raise TicError("wrong TIC password from %s" % link.address)
        return link

    def _replace(self, tic: Tic, local: str, new_id: int) -> None:
        """`Replaces` löscht ältere Versionen im selben Bereich (nur Namensmuster, höchstens MAX_REPLACE Dateien)."""
        if not tic.replaces:
            return
        db = self.mgr.server.db
        area = db.file_area_by_tag(local)
        pat = tic.replaces.lower()
        done = 0
        for f in db.list_files(area["id"]):
            if f["id"] != new_id and fnmatch.fnmatchcase(f["name"].lower(), pat) and done < MAX_REPLACE:
                self.mgr.server.storage.delete(f)
                db.delete_file(f["id"])
                done += 1
        if done:
            try:
                self.mgr.server.storage.refile(new_id)          # die alte Datei ist weg: der Originalname ist wieder frei
            except (OSError, ValueError):
                pass
            self.mgr.server.audit("ftn tic: %s replaced %d older file(s)" % (tic.file, done))

    # --- Weiterleitung (Hub) ---
    def _forward(self, tic: Tic, sender, stored: Path) -> None:
        mgr = self.mgr
        ours = _short(mgr.cfg.address)
        known = {_addr_of(x) for x in tic.seenby} | {_addr_of(x) for x in tic.path}
        targets = [l for l in mgr.cfg.links if l is not sender and l.tic_password and l.receives(tic.area)
                   and _short(l.address) not in known]
        if not targets:
            return
        seen = list(tic.seenby)
        for a in [ours, _short(sender.address)] + [_short(l.address) for l in targets]:
            if a not in {_addr_of(x) for x in seen}:
                seen.append(a)
        stamp = time.strftime("%a %b %d %H:%M:%S %Y UTC", time.gmtime())
        for link in targets:
            out = Tic(area=tic.area, file=tic.file, size=tic.size, crc=tic.crc, desc=tic.desc, ldesc=list(tic.ldesc),
                      origin=tic.origin, from_=ours, to=_short(link.address), pw=link.tic_password,
                      replaces=tic.replaces, magic=tic.magic, areadesc=tic.areadesc, seenby=seen,
                      path=list(tic.path) + ["%s %d %s Phosphor" % (ours, int(time.time()), stamp)])
            d = mgr.out_dir(link)
            shutil.copyfile(stored, d / tic.file)
            n = 0
            while True:
                name = "%08x.tic" % ((int(time.time() * 100) + n) & 0xFFFFFFFF)
                if not (d / name).exists():
                    break
                n += 1
            (d / name).write_bytes(format_tic(out))
            mgr.server.audit("ftn tic: %s forwarded to %s" % (tic.file, link.address))


# --- FREQ ----------------------------------------------------------------------------------------------
class FreqHandler:
    PENDING_DAYS = 7

    def __init__(self, mgr):
        self.mgr = mgr
        root = mgr.server.base_dir / "data" / "ftn"
        self.dir = root / "freq"
        self.out_root = root / "freq_out"
        self.in_dir = root / "freq_in"
        self.pending_file = root / "freq_pending.json"
        for d in (self.dir, self.out_root, self.in_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._count: Dict[str, Tuple[str, int]] = {}

    @property
    def cfg(self):
        return self.mgr.cfg

    def allowed(self, link) -> bool:
        return bool(link is not None and self.cfg.freq_enabled and link.freq)

    # --- Auskunft ---
    def _candidates(self) -> List[Tuple[str, Path]]:
        out: List[Tuple[str, Path]] = []
        if self.dir.exists():
            out += [(p.name, p) for p in sorted(self.dir.iterdir()) if p.is_file() and not p.is_symlink()]
        db = self.mgr.server.db
        for tag in self.cfg.freq_areas:
            area = db.file_area_by_tag(tag)
            if area is None:
                continue
            for f in db.list_files(area["id"]):
                p = self.mgr.server.storage.path(f)
                if self.mgr.server.storage.available(f):
                    out.append((safe_name(f["name"]), p))
        return out

    def _magic(self, name: str) -> Optional[Tuple[str, Path]]:
        if name.upper() == "NODELIST":
            from .nodelist import find_latest
            p = find_latest(self.mgr.nodelist_dir, self.cfg.nodelist)
            return (p.name, p) if p else None
        return None

    def reply(self, link, req_files: List[Path], tmp_dir: Path) -> List[Path]:
        """Liest die empfangenen .REQ-Dateien (und löscht sie) und kopiert die freigegebenen Dateien nach `tmp_dir`."""
        text = ""
        for p in req_files:
            try:
                if p.stat().st_size <= 16384:
                    text += p.read_text(encoding="latin-1") + "\n"
            except OSError:
                pass
            p.unlink(missing_ok=True)
        return self.serve(link, text, tmp_dir)

    def serve(self, link, text: str, tmp_dir: Path) -> List[Path]:
        cfg = self.cfg
        if not self.allowed(link):
            return []
        today = time.strftime("%Y-%m-%d")
        day, used = self._count.get(link.key, (today, 0))
        if day != today:
            used = 0
        room = max(0, min(cfg.freq_max_files, cfg.freq_daily - used))
        limit_bytes = cfg.freq_max_mb * 1024 * 1024
        picked: Dict[str, Tuple[str, Path]] = {}
        total = 0
        cands = None
        for line in text.splitlines()[:50]:
            toks = line.strip()[:120].split()
            if not toks or not PATTERN_RE.match(toks[0]):
                continue
            name = toks[0]
            pw = next((t[1:] for t in toks[1:] if t.startswith("!")), "")
            if link.freq_password and not hmac.compare_digest(pw.lower().encode(), link.freq_password.lower().encode()):
                log.warning("FREQ von %s: falsches Passwort", link.address)
                continue
            magic = self._magic(name)
            if magic:
                found = [magic]
            else:
                cands = cands if cands is not None else self._candidates()
                found = [c for c in cands if fnmatch.fnmatchcase(c[0].lower(), name.lower())]
            for fname, src in found:
                key = fname.lower()
                try:
                    size = src.stat().st_size
                except OSError:
                    continue
                if key in picked or len(picked) >= room or size == 0 or size > 32 * 1024 * 1024 or total + size > limit_bytes:
                    continue
                picked[key] = (fname, src)
                total += size
        files: List[Path] = []
        for name, src in picked.values():
            dst = tmp_dir / name
            shutil.copyfile(src, dst)
            files.append(dst)
        self._count[link.key] = (today, used + len(files))
        if files:
            self.mgr.server.audit("ftn freq: %d file(s) for %s" % (len(files), link.address))
        return files

    def new_tmp(self) -> Path:
        return Path(tempfile.mkdtemp(prefix="r", dir=self.out_root))

    # --- Anforderung beim Link ---
    def _load_pending(self) -> List[Dict[str, Any]]:
        try:
            data = json.loads(self.pending_file.read_text(encoding="utf-8")) if self.pending_file.exists() else []
        except (OSError, ValueError):
            data = []
        cutoff = time.time() - self.PENDING_DAYS * 86400
        return [d for d in data if isinstance(d, dict) and d.get("t", 0) > cutoff and PATTERN_RE.match(str(d.get("p", "")))]

    def _save_pending(self, items: List[Dict[str, Any]]) -> None:
        tmp = self.pending_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(items), encoding="utf-8")
        os.replace(tmp, self.pending_file)

    def request(self, link, names: List[str], password: str = "") -> Path:
        names = [n.strip() for n in names if PATTERN_RE.match(n.strip())][:20]
        if not names:
            raise ValueError("no valid file names")
        if password and not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", password):
            raise ValueError("bad password")
        text = "".join("%s%s\r\n" % (n, " !" + password if password else "") for n in names)
        d = self.mgr.out_dir(link)
        path = d / ("%08x.req" % (int(time.time() * 100) & 0xFFFFFFFF))
        path.write_bytes(text.encode("latin-1"))
        items = self._load_pending() + [{"p": n.lower(), "t": time.time(), "link": link.key} for n in names]
        self._save_pending(items)
        self.mgr.server.audit("ftn freq: requested %s from %s" % (", ".join(names), link.address))
        return path

    def claim(self, path: Path) -> bool:
        """Gehört diese Datei zu einer offenen Anforderung? Dann wandert sie nach freq_in (oder in den Dateibereich)."""
        if not self.cfg.freq_enabled:
            return False
        items = self._load_pending()
        if not items:
            return False
        name = re.sub(r"^\d+_", "", path.name).lower()
        hit = next((i for i in items if fnmatch.fnmatchcase(name, i["p"])), None)
        if hit is None:
            return False
        if not any(c in hit["p"] for c in "*?"):
            items.remove(hit)
        self._save_pending(items)
        clean = safe_name(re.sub(r"^\d+_", "", path.name))
        if self.cfg.freq_import_area:
            try:
                fid, why = import_file(self.mgr, path, self.cfg.freq_import_area, clean, "Received by FREQ")
            except TicError as exc:
                fid, why = None, str(exc)
            if fid is not None:
                self.mgr.server.audit("ftn freq: %s imported into %s" % (clean, self.cfg.freq_import_area))
                return True
            if why == "duplicate":
                path.unlink(missing_ok=True)
                return True
            log.warning("FREQ-Import von %s fehlgeschlagen: %s", clean, why)
        target = self.in_dir / clean
        if target.exists():
            target = self.in_dir / ("%d_%s" % (time.time(), clean))
        shutil.move(str(path), str(target))
        self.mgr.server.audit("ftn freq: received %s" % target.name)
        return True
