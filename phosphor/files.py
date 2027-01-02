"""Dateibereiche: Listen, Suchen, Up-/Download (Zmodem/Ymodem/Xmodem), Prüfung, Freigabe."""
from __future__ import annotations

from . import colordesc
from . import choice

import asyncio
import hashlib
import logging
import os
import re
import shlex
import shutil
import tempfile
import time
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .storage import StorageError
from . import access, archives, descriptions, listview, tree, xfer
from . import gallery
from .menus import LogoutRequest, action
from .terminal import clean_text, esc
from .theme import read_art

log = logging.getLogger("phosphor.files")

TEXT_EXT = {".txt", ".nfo", ".diz", ".md", ".asc", ".me", ".1st", ".doc", ".log", ".cfg", ".ini"}
VIEW_MAX = 200_000


def listed(s, files):
    """Reihenfolge der Anzeige: wie eingegangen, oder nach Dateinamen (Einstellung `files_by_name`)."""
    return sorted(files, key=lambda f: f["name"].lower()) if s.server.config.files_by_name else files


def safe_name(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^A-Za-z0-9._\-+()\[\] ]", "_", name).strip(". ")[:80]
    return name or "file"


def human(n: int) -> str:
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%.1f K" % (n / 1024)
    return "%.1f M" % (n / 1024 / 1024)


def parse_numbers(text: str, maximum: int) -> List[int]:
    """'1,3-5' -> [1, 3, 4, 5]; ungültige oder doppelte Angaben werden ignoriert."""
    out: List[int] = []
    for part in re.split(r"[,\s]+", text.strip()):
        m = re.match(r"^(\d+)(?:-(\d+))?$", part)
        if not m:
            continue
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        for n in range(a, min(b, maximum) + 1):
            if 1 <= n <= maximum and n not in out:
                out.append(n)
    return out


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stored(s, f: Dict[str, Any]) -> Path:
    return s.server.storage.path(f)


def _zmodem(s) -> Tuple[Optional[str], Optional[str]]:
    cfg = s.server.config
    sz, rz = xfer.find_zmodem()
    return (cfg.sz_path or sz or None, cfg.rz_path or rz or None)


# --- Protokollwahl und Übertragung ----------------------------------------
async def choose_protocol(s, direction: str) -> Optional[str]:
    sz, rz = _zmodem(s)
    opts: List[Tuple[str, str]] = []
    if (sz if direction == "down" else rz):
        opts.append(("Z", "Zmodem"))
    opts += [("Y", "Ymodem-Batch"), ("1", "Xmodem-1K"), ("X", "Xmodem-CRC")]
    keys = [k for k, _ in opts]
    fixed = (s.user or {}).get("protocol", "")
    if fixed in keys:                                     # festes Protokoll aus dem Profil: nicht jedes Mal fragen
        await s.say("xfer.fixed", proto=dict(opts)[fixed])
        s.protocol = fixed
        return fixed
    default = getattr(s, "protocol", None)
    if default not in keys:
        default = opts[0][0]
    key = await choice.prompt(s, "xfer.choose", default=default, opts="  ".join("|14[%s]|07 %s" % o for o in opts))
    await s.term.send("\n")
    if key in ("ESC", "CTRL_C") or (len(key) == 1 and key.upper() == "Q"):
        return None
    chosen = key.upper() if len(key) == 1 and key.upper() in [k for k, _ in opts] else default
    s.protocol = chosen
    return chosen


async def _settle(s) -> None:
    """Nach der Übertragung: Reste verwerfen und zurück in den Textmodus."""
    await asyncio.sleep(1.0)
    await s.stream.purge_raw()
    await s.stream.end_binary()
    await asyncio.sleep(0.3)
    await s.stream.purge_raw()


async def send_files(s, files: List[Tuple[str, Path]]) -> List[Tuple[str, Path]]:
    """Schickt Dateien (Anzeigename, Pfad) zum Benutzer. Gibt die tatsächlich gesendeten zurück."""
    proto = await choose_protocol(s, "down")
    if proto is None:
        return []
    if proto in ("X", "1") and len(files) > 1:
        await s.say("xfer.single")
        files = files[:1]
    await s.say("xfer.start.down", n=len(files))
    await s.stream.negotiate_binary()
    ch = xfer.TelnetChannel(s.stream)
    ok, reason = False, ""
    try:
        if proto == "Z":
            with tempfile.TemporaryDirectory(dir=str(s.server.tmp_dir)) as tmp:
                names = xfer.link_for_send(files, Path(tmp))
                rc = await xfer.run_external(ch, [_zmodem(s)[0], "-b", "-e"] + names, Path(tmp))
                ok = rc == 0
        elif proto == "Y":
            await xfer.send_ymodem(ch, files)
            ok = True
        else:
            await xfer.send_xmodem(ch, files[0][1], use_1k=(proto == "1"))
            ok = True
    except xfer.TransferError as exc:
        reason = str(exc)
    finally:
        await _settle(s)
    await s.say("xfer.done.down" if ok else "xfer.failed", why=esc(reason))
    return files if ok else []


def upload_limit(cfg, *folders: Path) -> int:
    """Wie groß ein Upload jetzt sein darf: `file_max_mb`, aber nie so groß, dass weniger als `upload_min_free_mb` frei bliebe."""
    limit = cfg.file_max_mb * 1024 * 1024
    if cfg.upload_min_free_mb <= 0:
        return limit
    for folder in folders:
        folder = Path(folder)
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        limit = min(limit, shutil.disk_usage(str(folder)).free - cfg.upload_min_free_mb * 1024 * 1024)
    return max(0, limit)


async def _receive_into(s, proto: str, tmp: Path, max_size: int = 0) -> Tuple[List[Tuple[Optional[str], Path]], str]:
    max_size = max_size or s.server.config.file_max_mb * 1024 * 1024
    await s.say("xfer.start.up", mb=max(1, max_size // (1024 * 1024)))
    await s.stream.negotiate_binary()
    ch = xfer.TelnetChannel(s.stream)
    got: List[Tuple[Optional[str], Path]] = []
    reason = ""
    try:
        if proto == "Z":
            # Kein "-e": fordert rz das Maskieren aller Steuerzeichen an, verwirft SyncTERM das Zeilenende (0x8A)
            # der rz-Antworten und der Upload bleibt nach dem Dateinamen stehen. Telnet läuft hier ohnehin binär.
            rc = await xfer.run_external(ch, [_zmodem(s)[1], "-b", "-y"], tmp,
                                         max_bytes=max_size * 2 + (1 << 20))
            for p in sorted(tmp.iterdir()):
                if p.is_file() and not p.is_symlink():
                    got.append((p.name, p))
            if rc != 0 and not got:
                reason = "zmodem exit code %s" % rc
        else:
            got = await xfer.receive(ch, tmp, max_size)
    except xfer.TransferError as exc:
        reason = str(exc)
        got = []
    finally:
        await _settle(s)
    return got, reason


# --- Upload-Prüfung ------------------------------------------------------
def _inspect_zip(path: Path, full: bool = True) -> Tuple[bool, str]:
    """Prüft ein ZIP und liest FILE_ID.DIZ. Gibt (ok, Beschreibung) zurück.

    Mit `full=False` wird nur das Inhaltsverzeichnis gelesen, nicht jede Datei darin entpackt."""
    try:
        if not zipfile.is_zipfile(path):
            return False, ""
        with zipfile.ZipFile(path) as zf:
            if full and zf.testzip() is not None:
                return False, ""
            for info in zf.infolist():
                if os.path.basename(info.filename).lower() == "file_id.diz":
                    raw = zf.open(info).read(2000)
                    text = raw.decode("cp437", "replace")
                    return True, descriptions.clean(text, True)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        return False, ""
    return True, ""


async def verify_upload(s, name: str, path: Path) -> Tuple[bool, str, str]:
    """Rückgabe: (ok, Fehlerschlüssel, vorgeschlagene Beschreibung)."""
    loop = asyncio.get_running_loop()
    diz = ""
    if name.lower().endswith(".zip"):
        ok, _diz = await loop.run_in_executor(None, _inspect_zip, path)
        if not ok:
            return False, "files.reject.zip", ""
    cmd = s.server.config.scan_command.strip()
    if cmd:
        argv = [a.replace("{file}", str(path)) for a in shlex.split(cmd)]
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            rc = await asyncio.wait_for(proc.wait(), 180)
        except (OSError, asyncio.TimeoutError):
            log.error("Scan-Befehl nicht ausführbar: %s", cmd)
            return False, "files.reject.scan", ""
        if rc != 0:
            log.warning("Scan meldet Fund/Fehler (rc=%s) für %s", rc, name)
            return False, "files.reject.scan", ""
    # erst nach dem Virenscan in das Archiv schauen (externe Programme)
    cfg = s.server.config
    diz = (await loop.run_in_executor(None, lambda: descriptions.describe(path, cfg.desc_sources, name, index_cfg=cfg)))[0]
    return True, "", diz


async def ingest(s, area: Dict[str, Any], name: Optional[str], path: Path) -> None:
    db, cfg = s.server.db, s.server.config
    if not name:
        name = (await s.prompt("files.askname", 60)).strip()
    name = safe_name(name or "upload")
    size = path.stat().st_size
    if size == 0:
        return await s.say("files.reject.empty", name=esc(name))
    sha = await asyncio.get_running_loop().run_in_executor(None, _sha256, path)
    if db.find_file_by_hash(sha):
        return await s.say("files.reject.dup", name=esc(name))
    ok, why, diz = await verify_upload(s, name, path)
    if not ok:
        return await s.say(why, name=esc(name))
    await s.say("files.received", name=esc(name), size=human(size))
    for line in diz.split("\n") if diz else []:                    # die ganze Beschreibung zeigen; Enter übernimmt sie
        await s.term.send("    %s\n" % colordesc.show(line, 78, "|07", cfg.desc_colors))
    desc_in = (await s.prompt("files.desc", 60, default=esc(colordesc.strip(diz.split("\n")[0]).strip()) if diz else "-")).strip()
    description = desc_in or diz
    status = "pending" if cfg.upload_approval and s.level < 200 else "ok"
    fid = db.add_file(area["id"], name, description[:descriptions.FULL_DESC * 3], size, sha, s.user["id"], status)
    try:
        s.server.storage.place(fid, path, area["id"], name)
    except (OSError, StorageError) as exc:
        db.delete_file(fid)
        log.error("Upload %s konnte nicht gespeichert werden: %s", name, exc)
        return await s.say("files.reject.store", name=esc(name))
    credit = access.award_upload(cfg, db, s.user["id"], size) if status == "ok" else 0
    log.info("Upload: %s (%d Bytes) von %s, Status %s", name, size, s.user["handle"], status)
    await s.server.plugins.emit("file_uploaded", session=s, file_id=fid, name=name, status=status)
    await s.say("files.stored.pending" if status == "pending" else "files.stored.ok", name=esc(name))
    if credit:
        await s.say("ratio.earned", credit=human(credit))


async def do_upload(s, area: Dict[str, Any]) -> None:
    if s.level < area["upload_level"] or not s.server.db.acs_ok(area.get("upload_acs", ""), s.user["id"], s.level):
        return await s.say("msg.noaccess")
    room = upload_limit(s.server.config, s.server.tmp_dir, s.server.storage.area_dir(area))
    if not room:
        return await s.say("files.reject.full")
    proto = await choose_protocol(s, "up")
    if proto is None:
        return
    with tempfile.TemporaryDirectory(dir=str(s.server.tmp_dir)) as tmp:
        got, reason = await _receive_into(s, proto, Path(tmp), room)
        if not got:
            return await s.say("xfer.failed", why=esc(reason))
        for name, path in got:
            if path.stat().st_size > room:                      # sz/rz begrenzt nur grob
                await s.say("files.reject.full")
                continue
            await ingest(s, area, name, path)


# --- Anzeige -------------------------------------------------------------
def fit_name(name: str, width: int) -> str:
    """Auf `width` Zeichen: lange Namen werden in der Mitte gekürzt, damit Anfang und Ende (Disk 2 of 3, Endung) lesbar bleiben."""
    if len(name) <= width:
        return name
    tail = (width - 1) // 2
    return name[:width - 1 - tail] + "~" + name[-tail:]


_UPLOADER = 12                                                          # Breite der Uploader-Spalte in der Dateiliste


def _row(n: int, f: Dict[str, Any], show_area: bool, width: int = 28, digits: int = 3, colour: bool = True,
         moving: bool = False) -> List[str]:
    date = time.strftime("%Y-%m-%d", time.localtime(f["uploaded"]))
    name = fit_name(f["name"], width)
    lines = ["|14%*d |15%s|11%8s |07%s |08%3dx|07" % (
        digits, n,
        listview.field(f["name"], width, short=name + " " * (width - len(name))) if moving else esc(name) + " " * (width - len(name)), human(f["size"]), date, f["downloads"])]
    if f.get("uploader"):
        lines[0] += " |03%s|07" % esc(f["uploader"][:_UPLOADER])
    desc = f["description"].split("\n") if f["description"] else []
    if show_area:
        desc = ["[%s]" % f["area_name"]] + desc
    for l in desc:
        lines.append("    " + colordesc.show(l, 74, "|08", colour))
    if f.get("offline"):
        lines[0] += " |12[offline]|07"
    return lines


async def _paged_lines(s, lines: List[str], limit: int) -> bool:
    count = 0
    for line in lines:
        await s.term.send(line + "\n")
        count += 1
        if count >= limit:
            count = 0
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await s.term.send("|07\r\x1b[K" if s.term.ansi else "|07\n")                  # Weiter-Zeile wieder entfernen
            if key.upper() == "Q":
                return False
    return True


async def view_file(s, f: Dict[str, Any]) -> None:
    path = _stored(s, f)
    if Path(f["name"]).suffix.lower() not in TEXT_EXT or f["size"] > VIEW_MAX or not s.server.storage.available(f):
        return await s.say("files.noview")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp437", "replace")
    lines = []
    for l in text.replace("\t", "    ").splitlines()[:2000]:
        l = "".join(c for c in l if c.isprintable())[:s.term.width - 1]
        lines.append(esc(l))
    await _paged_lines(s, lines, max(5, s.term.height - 3))


async def download_rows(s, picked: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Prüft Rechte, Tageslimit und Guthaben, schickt die Dateien und bucht ab. Liefert die wirklich gesendeten."""
    db = s.server.db
    allowed = [f for f in picked if s.level >= f["download_level"] and s.server.storage.available(f)
               and db.acs_ok(f.get("download_acs", ""), s.user["id"], s.level)]
    if picked and len(allowed) < len(picked):
        await s.say("msg.noaccess")
    left = s.dl_remaining()
    need = sum(f["size"] for f in allowed)
    if allowed and left is not None and need > left:
        await s.say("limits.dl.over", left=human(left), need=human(need))
        allowed = []
    cost = access.download_cost(s.server.config, db, db.get_user(s.user["id"]), allowed) if allowed else 0
    if cost:
        have = access.balance(s.server.config, db, s.user["id"])
        if cost > have:
            await s.say("ratio.low", have=human(max(0, have)), need=human(cost))
            allowed = []
    if not allowed:
        return []
    sent = await send_files(s, [(f["name"], _stored(s, f)) for f in allowed])
    sent_names = {name for name, _ in sent}
    done = [f for f in allowed if f["name"] in sent_names]
    for f in done:
        db.count_download(f["id"])
        f["downloads"] += 1
        s.server.plugins.post("download", session=s, file_id=f["id"], name=f["name"])
    if done:
        db.add_usage(s.user["id"], s.day, dl_bytes=sum(f["size"] for f in done))
        access.charge_download(s.server.config, db, db.get_user(s.user["id"]), done)
    return done


QUEUE_MAX = 50


def _queue(s) -> List[int]:
    """Die Download-Warteschlange dieses Anrufs (Dateinummern). Sie gilt nur für die laufende Sitzung."""
    if not hasattr(s, "dl_queue"):
        s.dl_queue = []
    return s.dl_queue


async def queue_add(s, picked: List[Dict[str, Any]]) -> None:
    queue = _queue(s)
    added = dup = 0
    for f in picked:
        if f["id"] in queue:
            dup += 1
        elif len(queue) >= QUEUE_MAX:
            await s.say("files.queue.full", n=QUEUE_MAX)
            break
        else:
            queue.append(f["id"])
            added += 1
    await s.say("files.queue.added", added=added, dup=dup, total=len(queue))


async def _queue_rows(s) -> List[Dict[str, Any]]:
    """Die Dateien der Warteschlange von heute: verschwundene oder inzwischen unsichtbare fliegen raus."""
    queue, db = _queue(s), s.server.db
    rows = [f for f in (db.visible_file(i, s.level, s.user["id"]) for i in queue) if f]
    if len(rows) < len(queue):
        queue[:] = [f["id"] for f in rows]
        await s.say("files.queue.gone")
    return rows


@action("file_queue")
async def file_queue(s, arg: str) -> None:
    s.activity = "files"
    while True:
        rows = await _queue_rows(s)
        await s.term.send("|CL|09══[ |15%s|09 ]══|07\n" % esc(s.t("files.queue.title")))
        if not rows:
            await s.say("files.queue.empty")
            return await s.pause()
        for n, f in enumerate(rows, 1):
            await s.term.send("|14%3d |15%-28s|11%8s |08[%s]|07\n" % (n, esc(f["name"][:28]), human(f["size"]), esc(f["area_name"][:20])))
        await s.say("files.queue.total", n=len(rows), size=human(sum(f["size"] for f in rows)))
        key = await choice.prompt(s, "files.queue.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k in ("D", "H"):
            done = await download_rows(s, rows)
            sent = {f["id"] for f in done}
            _queue(s)[:] = [i for i in _queue(s) if i not in sent]
            if k == "H" and len(done) == len(rows):     # nur auflegen, wenn wirklich alles angekommen ist
                await s.say("files.queue.hangup")
                raise LogoutRequest()
            await s.pause()
        elif k == "R":
            nums = parse_numbers(await s.prompt("files.nums", 40), len(rows))
            drop = {rows[n - 1]["id"] for n in nums}
            _queue(s)[:] = [i for i in _queue(s) if i not in drop]
        elif k == "C":
            _queue(s).clear()


ZIP_LIST_MAX = 2000
ZIP_TEXT_MAX = 256 * 1024
ZIP_TEXT_SUFFIXES = (".txt", ".nfo", ".diz", ".asc", ".ans", ".doc", ".md", ".me", ".1st")


def zip_text(path: Path, index: int) -> Optional[List[str]]:
    """Den Eintrag `index` eines ZIP als Anzeigezeilen (mit Farbcodes nur bei .ans); None, wenn das nicht geht."""
    try:
        with zipfile.ZipFile(path) as zf:
            info = zf.infolist()[index]
            with zf.open(info) as src:                      # die Größenangabe im Archiv kann lügen: selbst begrenzen
                raw = src.read(ZIP_TEXT_MAX + 1)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, IndexError, zlib.error):
        return None
    if len(raw) > ZIP_TEXT_MAX or raw[:4096].count(0) > 0 and b"\x1a" not in raw:
        return None
    if info.filename.lower().endswith(".ans"):
        return gallery.lines(raw)
    text = read_art(raw).replace("\r\n", "\n").replace("\r", "\n").expandtabs(8)
    return ["|07" + esc("".join(c for c in line if c.isprintable())) for line in text.split("\n")]


async def zip_contents(s, f: Dict[str, Any]) -> None:
    """Inhalt eines Archivs anzeigen (ohne auszupacken). Namen im Archiv sind fremde Eingaben und werden bereinigt."""
    cfg = s.server.config
    what = archives.kind(f["name"], cfg.archivers)
    if not what or not s.server.storage.available(f):
        return await s.say("files.zip.no")
    path = _stored(s, f)
    loop = asyncio.get_running_loop()
    try:
        if what == "zip":
            with zipfile.ZipFile(path) as zf:
                infos = [(i.filename, i.file_size, i.is_dir(), "%04d-%02d-%02d" % i.date_time[:3]) for i in zf.infolist()]
        elif what == "tar":
            infos = [e + ("",) for e in await loop.run_in_executor(None, archives.entries, path, f["name"], cfg)]
        else:
            output = await loop.run_in_executor(None, archives.listing, path, f["name"], cfg)
            await s.term.send("|CL|09══[ |15%s|09 ]══|07\n" % esc(f["name"]))
            await _paged_lines(s, ["|07" + esc(l[:s.term.width - 1]) for l in output[:ZIP_LIST_MAX]], max(5, s.term.height - 4))
            return
    except archives.ArchiveError as exc:
        return await s.say("files.unpack.err." + exc.reason)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        return await s.say("files.zip.no")
    await s.term.send("|CL|09══[ |15%s|09 ]══|07\n" % esc(f["name"]))
    lines, readable = [], {}
    for index, (name, size, is_dir, date) in enumerate(infos[:ZIP_LIST_MAX]):
        number = ""
        if what == "zip" and not is_dir and size <= ZIP_TEXT_MAX and name.lower().endswith(ZIP_TEXT_SUFFIXES):
            readable[len(readable) + 1] = index
            number = str(len(readable))
        name = "".join(c for c in name if c.isprintable())[:42]
        col = "|08%8s" % "<DIR>" if is_dir else "|11%8s" % human(size)
        lines.append("|14%3s |15%-42s%s |07%s" % (number, esc(name), col, date))
    await _paged_lines(s, lines, max(5, s.term.height - 4))
    await s.say("files.zip.total", n=len(infos), size=human(sum(i[1] for i in infos)), shown=min(len(infos), ZIP_LIST_MAX))
    while readable:
        raw = (await s.prompt("files.zip.read", 4)).strip()
        if not raw.isdigit() or int(raw) not in readable:
            return
        text = zip_text(path, readable[int(raw)])
        if text is None:
            await s.say("files.zip.unreadable")
            continue
        await s.term.send("|CL")
        await _paged_lines(s, text, max(5, s.term.height - 4))


async def file_info(s, f: Dict[str, Any], show_area: bool) -> str:
    """Einzelansicht einer Datei (Enter in der Lightbar-Liste). Liefert die gewählte Aktion: D, A, Z, V oder ''."""
    date = time.strftime("%Y-%m-%d %H:%M", time.localtime(f["uploaded"]))
    lines = ["|CL|09══[ |15%s|09 ]══|07" % esc(f["name"][:60]), "",
             "|11%s |15%s|07" % (s.t("files.info.size"), human(f["size"])),
             "|11%s |15%s|07" % (s.t("files.info.date"), date),
             "|11%s |15%d|07" % (s.t("files.info.downloads"), f["downloads"])]
    if f.get("uploader"):
        lines.append("|11%s |15%s|07" % (s.t("files.info.uploader"), esc(f["uploader"])))
    if show_area and f.get("area_name"):
        lines.append("|11%s |15%s|07" % (s.t("files.info.area"), esc(f["area_name"])))
    lines.append("")
    for l in f["description"].split("\n") if f["description"] else []:
        lines.append(colordesc.show(l, s.term.width - 2, "|07", s.server.config.desc_colors))
    await s.term.send("\n".join(lines) + "\n\n")
    key = await choice.prompt(s, "files.info.cmds")
    await s.term.send("|07\n")
    return key.upper() if len(key) == 1 and key.upper() in "DAZV" else ""


def _name_width(term_width: int, rows: List[Dict[str, Any]], space: int) -> int:
    """Breite der Namensspalte: so lang wie der längste Name, höchstens was neben Nummer, Größe, Datum und Zähler bleibt."""
    digits = max(3, len(str(len(rows))))
    room = term_width - space - digits - 26 - _UPLOADER - 1
    return max(20, min(room, max((len(f["name"]) for f in rows), default=0), 100))


def _lb_row(n: int, f: Dict[str, Any], show_area: bool, marked: bool, width: int = 28, digits: int = 3,
            colour: bool = True) -> List[str]:
    lines = _row(n, f, show_area, width, digits, colour, moving=True)
    lines[0] = ("|10*" if marked else " ") + lines[0][:]
    return lines


async def _browse_lightbar(s, title: str, rows: List[Dict[str, Any]], area: Optional[Dict[str, Any]]) -> None:
    """Dateiliste mit Lightbar: scrollbar, Leertaste markiert, D/A/Z/V/K/E/M wirken auf die Markierten oder die Zeile
    unter dem Balken, Enter zeigt die Einzelansicht."""
    db = s.server.db
    show_area = area is None
    marks: Set[int] = set()
    at = 0
    keys = "DAZVE" + ("U" if area is not None else "") + ("KMX" if s.level >= 200 else "")
    hint = s.t("files.lb.hint") + (s.t("files.lb.hint.sysop") if s.level >= 200 else "") + \
        (s.t("files.lb.hint.up") if area is not None else "")
    while rows:
        head = "|09══[ |15%s|09 ]══|07\n" % esc(title)
        ev, at = await listview.pick(
            s, len(rows), lambda i: _lb_row(i + 1, rows[i], show_area, i in marks, _name_width(s.term.width, rows, 6),
                                                max(3, len(str(len(rows)))), s.server.config.desc_colors), header=head, hint=hint, keys=keys,
            start=at, marks=marks, layout=listview.Layout("head_files", esc(title)))
        if ev == "back":
            return
        picked = sorted(marks) if marks else [at]
        await s.term.send("|CL")
        if ev == "enter":
            ev = await file_info(s, rows[at], show_area)
            picked = [at]
            if not ev:
                continue
        if ev == "D":
            await download_rows(s, [rows[n] for n in picked])
            await s.pause()
            marks.clear()
        elif ev == "A":
            await queue_add(s, [rows[n] for n in picked])
            await s.pause()
            marks.clear()
        elif ev == "Z":
            await zip_contents(s, rows[picked[0]])
            await s.pause()
        elif ev == "V":
            await view_file(s, rows[picked[0]])
            await s.pause()
        elif ev == "U" and area is not None:
            await do_upload(s, area)
            rows[:] = listed(s, db.list_files(area["id"]))
            marks.clear()
            await s.pause()
        elif ev in ("E", "M", "X") and s.level >= 200:
            await _sysop_tool(s, ev, rows, area, [n + 1 for n in picked] if ev == "M" else [picked[0] + 1])
            marks.clear()
        elif ev == "K" and s.level >= 200:
            if await s.confirm("files.delete.confirm", default=False):
                for n in sorted(picked, reverse=True):
                    f = rows.pop(n)
                    s.server.storage.delete(f)
                    db.delete_file(f["id"])
                await s.say("files.deleted")
                await s.pause()
            marks.clear()
        at = min(at, max(0, len(rows) - 1))
    if not rows and area is not None:
        await s.say("files.empty")
        await s.pause()


async def browse(s, title: str, rows: List[Dict[str, Any]], area: Optional[Dict[str, Any]] = None) -> None:
    db = s.server.db
    s.activity = "files"
    show_area = area is None
    if rows and listview.enabled(s):
        return await _browse_lightbar(s, title, rows, area)
    while True:
        await s.term.send("|CL|09══[ |15%s|09 ]══|07\n" % esc(title))
        if not rows:
            await s.say("files.empty")
        else:
            width, digits = _name_width(s.term.width, rows, 1), max(3, len(str(len(rows))))
            lines = [l for n, f in enumerate(rows, 1) for l in _row(n, f, show_area, width, digits, s.server.config.desc_colors)]
            if not await _paged_lines(s, lines, max(5, s.term.height - 4)):
                pass
        if s.level >= 200:
            await s.say("files.sysop.cmds")
        key = await choice.prompt(s, "files.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k in ("E", "M", "X") and rows and s.level >= 200:
            await _sysop_tool(s, k, rows, area)
        elif k == "D" and rows:
            nums = parse_numbers(await s.prompt("files.nums", 40), len(rows))
            await download_rows(s, [rows[n - 1] for n in nums])
            await s.pause()
        elif k == "A" and rows:
            nums = parse_numbers(await s.prompt("files.nums", 40), len(rows))
            await queue_add(s, [rows[n - 1] for n in nums])
        elif k == "Z" and rows:
            nums = parse_numbers(await s.prompt("files.num", 6), len(rows))
            if nums:
                await zip_contents(s, rows[nums[0] - 1])
                await s.pause()
        elif k == "V" and rows:
            nums = parse_numbers(await s.prompt("files.num", 6), len(rows))
            if nums:
                await view_file(s, rows[nums[0] - 1])
                await s.pause()
        elif k == "U" and area is not None:
            await do_upload(s, area)
            rows[:] = listed(s, db.list_files(area["id"]))
            await s.pause()
        elif k == "K" and rows and s.level >= 200:
            nums = parse_numbers(await s.prompt("files.num", 6), len(rows))
            if nums and await s.confirm("files.delete.confirm", default=False):
                f = rows.pop(nums[0] - 1)
                s.server.storage.delete(f)
                db.delete_file(f["id"])
                await s.say("files.deleted")
                await s.pause()


async def _unpack(s, rows: List[Dict[str, Any]], f: Dict[str, Any], area: Optional[Dict[str, Any]]) -> None:
    """Sysop: ein Archiv in einen Dateibereich entpacken. Das Archiv selbst bleibt."""
    from . import filetools
    db, server = s.server.db, s.server
    if not server.storage.available(f) or not archives.kind(f["name"], server.config.archivers):
        await s.say("files.unpack.err.unknown")
        return await s.pause()
    areas = db.all_areas("f")
    for n, a in enumerate(areas, 1):
        await s.term.send("|14%3d |15%s|07\n" % (n, esc(a["name"])))
    pick = parse_numbers(await s.prompt("files.unpack.area", 6), len(areas))
    if not pick:
        return
    target = areas[pick[0] - 1]
    await s.say("files.import.working")
    loop = asyncio.get_running_loop()
    with tempfile.TemporaryDirectory(dir=str(server.tmp_dir)) as tmp:
        try:
            cands = await loop.run_in_executor(None, filetools.unpack_prepare, server.config, server.storage.path(f), f["name"],
                                               target["tag"], Path(tmp))
        except archives.ArchiveError as exc:
            await s.say("files.unpack.err." + exc.reason)
            return await s.pause()
        report = filetools.commit(db, server.storage, cands, s.user["id"])
    ok = 0
    for r in report:
        if r["status"] == "ok":
            ok += 1
            await s.say("files.import.ok", name=esc(r["name"]), area=esc(r["area"]))
        else:
            await s.say("files.import.skip", name=esc(r["name"]), why=s.t("files.import.why." + r["status"]))
    server.audit("%s unpacked file %d into area %s: %d added, %d skipped" % (s.user["handle"], f["id"], target["tag"], ok, len(report) - ok))
    await s.say("files.import.done", ok=ok, skipped=len(report) - ok)
    if area is not None:
        rows[:] = listed(s, db.list_files(area["id"]))
    await s.pause()


async def _sysop_tool(s, k: str, rows: List[Dict[str, Any]], area: Optional[Dict[str, Any]],
                      nums: Optional[List[int]] = None) -> None:
    """Sysop in der Dateiliste: `E` Name und Beschreibung ändern, `M` in einen anderen Bereich verschieben.
    Mit `nums` (Lightbar) entfällt die Nummernabfrage."""
    from . import filetools
    db = s.server.db
    if nums is None:
        nums = parse_numbers(await s.prompt("files.nums" if k == "M" else "files.num", 40), len(rows))
    if not nums:
        return
    if k == "X":
        return await _unpack(s, rows, rows[nums[0] - 1], area)
    if k == "E":
        f = rows[nums[0] - 1]
        name = clean_text(await s.prompt("files.edit.name", 80, default=esc(f["name"]))).strip()
        desc = await s.prompt("files.edit.desc", 60, default="-")
        desc = desc.strip()
        new = filetools.rename_file(db, f["id"], name or None, None if not desc else ("" if desc == "-" else desc), storage=s.server.storage)
        s.server.audit("%s edited file %d (%s)" % (s.user["handle"], f["id"], new["name"]))
        f.update(new)
        return await s.say("files.edited")
    areas = db.all_areas("f")
    await s.say("files.move.title")
    for n, a in enumerate(areas, 1):
        await s.term.send("|14%3d |15%s|07\n" % (n, esc(a["name"])))
    pick = parse_numbers(await s.prompt("files.move.prompt", 6), len(areas))
    if not pick:
        return
    target = areas[pick[0] - 1]
    moved = []
    for n in nums:
        f = rows[n - 1]
        if f["area_id"] == target["id"]:
            continue
        new = filetools.move_file(db, f["id"], target["id"], storage=s.server.storage)
        s.server.audit("%s moved file %d (%s) to area %s" % (s.user["handle"], f["id"], new["name"], target["tag"]))
        moved.append(f)
        f.update(new)
    if area is not None:                                       # in einer Bereichsliste verschwindet die Datei
        rows[:] = [f for f in rows if f not in moved]
    await s.say("files.moved", n=len(moved), area=esc(target["name"]))


# --- Menüaktionen -----------------------------------------------------------
@action("file_massupload")
async def file_massupload(s, arg: str) -> None:
    """Sysop: neue Dateien aus den Bereichsordnern eintragen (mit Vorschau)."""
    from . import filetools
    if s.level < 200:
        return await s.say("msg.noaccess")
    db, server = s.server.db, s.server
    await s.say("files.mass.working")
    cands = filetools.scan_areas(server.storage, server.config)
    await asyncio.get_running_loop().run_in_executor(None, filetools.prepare, server.config, cands)
    uploader = filetools.uploader_for(db, server.config, s.user["id"])
    preview = filetools.commit(db, server.storage, cands, uploader, dry_run=True)
    preview += filetools.apply_index(db, server.storage, server.config, dry_run=True)
    if not preview:
        filetools.apply_index(db, server.storage, server.config)                  # evtl. nur die fertige Liste wegräumen
        await s.say("files.mass.none")
        return await s.pause()
    lines = []
    for r in preview:
        if r["status"] in ("ok", "update"):
            key = "files.import.ok" if r["status"] == "ok" else "files.mass.update"
            lines.append(s.t(key, name=esc(r["name"]), area=esc(r["area"])))
            if r["description"]:
                lines.append("    " + colordesc.show(r["description"].split("\n")[0], 74, "|08", s.server.config.desc_colors))
        else:
            lines.append(s.t("files.import.skip", name=esc(r["name"]), why=s.t("files.import.why." + r["status"])))
    if not await _paged_lines(s, lines, 20):
        return
    if not any(r["status"] in ("ok", "update") for r in preview) or not await s.confirm("files.mass.confirm", default=False):
        return await s.pause()
    report = filetools.commit(db, server.storage, cands, uploader)
    changed = len(filetools.apply_index(db, server.storage, server.config, skip=report))
    ok = sum(1 for r in report if r["status"] == "ok")
    server.audit("%s mass upload: %d added, %d updated, %d skipped" % (s.user["handle"], ok, changed, len(report) - ok))
    await s.say("files.import.done", ok=ok, skipped=len(report) - ok)
    await s.pause()


@action("file_import")
async def file_import(s, arg: str) -> None:
    """Sysop: Dateien aus `import/` in die Dateibereiche übernehmen."""
    from . import filetools
    if s.level < 200:
        return await s.say("msg.noaccess")
    db, server = s.server.db, s.server
    cands = filetools.find_files(server.base_dir, filetools.skip_patterns(server.config))
    if not cands:
        await s.say("files.import.none")
        return await s.pause()
    loose = [c for c in cands if c.area_tag is None]
    await s.say("files.import.found", n=len(cands), loose=len(loose))
    default = None
    if loose:
        areas = db.all_areas("f")
        for n, a in enumerate(areas, 1):
            await s.term.send("|14%3d |15%s|07\n" % (n, esc(a["name"])))
        pick = parse_numbers(await s.prompt("files.import.area", 6), len(areas))
        default = areas[pick[0] - 1] if pick else None
    if not await s.confirm("files.import.confirm", default=False):
        return
    await s.say("files.import.working")
    await asyncio.get_running_loop().run_in_executor(None, filetools.prepare, server.config, cands)
    report = filetools.commit(db, server.storage, cands, filetools.uploader_for(db, server.config, s.user["id"]), default)
    ok = 0
    for r in report:
        if r["status"] == "ok":
            ok += 1
            await s.say("files.import.ok", name=esc(r["name"]), area=esc(r["area"]))
        else:
            await s.say("files.import.skip", name=esc(r["name"]), why=s.t("files.import.why." + r["status"]))
    server.audit("%s imported files: %d imported, %d skipped" % (s.user["handle"], ok, len(report) - ok))
    await s.say("files.import.done", ok=ok, skipped=len(report) - ok)
    await s.pause()


@action("file_areas")
async def file_areas(s, arg: str) -> None:
    db = s.server.db

    async def balance_line() -> str:
        me = db.get_user(s.user["id"])
        if s.server.config.ratio_enabled and not access.ratio_exempt(db, me):
            return s.t("ratio.balance", credits=human(max(0, access.balance(s.server.config, db, me["id"]))),
                       factor=access.factor_for(s.server.config, db, me)) + "\n"
        return ""

    async def open_area(area: Dict[str, Any]) -> None:
        await browse(s, area["name"], listed(s, db.list_files(area["id"])), area)

    await tree.browse(s, "f", open_area, "files.areas.title", "files.areas.header", "files.areas.prompt",
                      "files.areas.none", pre_header=balance_line)


@action("file_newscan")
async def file_newscan(s, arg: str) -> None:
    db = s.server.db
    rows = db.new_files(s.user["id"], s.level)
    if not rows:
        await s.say("files.scan.none")
        return await s.pause()
    await browse(s, s.t("files.scan.title"), rows)
    db.mark_files_seen(s.user["id"])


@action("file_master")
async def file_master(s, arg: str) -> None:
    """Alle Dateien aller sichtbaren Bereiche in einer Liste, sortierbar."""
    rows = s.server.db.master_files(s.level, s.user["id"])
    if not rows:
        await s.say("files.scan.none")
        return await s.pause()
    key = (await choice.prompt(s, "files.master.sort")).upper()
    await s.term.send("|07\n")
    order = {"N": lambda f: (f["name"].lower(), f["id"]), "S": lambda f: (-f["size"], f["id"]),
             "P": lambda f: (-f["downloads"], f["id"]), "A": lambda f: (f["area_name"].lower(), f["name"].lower())}
    if key in order:
        rows.sort(key=order[key])                          # N Name, S Größe, P beliebteste, A Bereich; sonst neueste zuerst
    await browse(s, s.t("files.master.title"), rows)


LIST_LIMIT = 20000


def file_list_text(rows: List[Dict[str, Any]], title: str) -> str:
    """Gesamtdateiliste als Text, nach Bereichen und Namen sortiert."""
    out = [title, "=" * len(title)]
    area = None
    for f in sorted(rows, key=lambda f: (f["area_name"].casefold(), f["name"].casefold())):
        if f["area_name"] != area:
            area = f["area_name"]
            out += ["", "--- %s ---" % area, ""]
        out.append("%s  (%s, %s)" % (f["name"], human(f["size"]), time.strftime("%Y-%m-%d", time.localtime(f["uploaded"]))))
        out += ["    " + "".join(c for c in line if c.isprintable()) for line in colordesc.strip(f["description"] or "").splitlines()]
    out += ["", "%d files" % len(rows)]
    return "\r\n".join(out) + "\r\n"


def write_file_list_zip(path: Path, rows: List[Dict[str, Any]], title: str) -> None:
    """Inventar als ZIP: je Dateibrett eine Textdatei (CP437) und `FILES.TXT` mit allem."""
    areas: Dict[int, List[Dict[str, Any]]] = {}
    for f in rows:
        areas.setdefault(f["area_id"], []).append(f)
    used = {"files.txt"}
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("FILES.TXT", file_list_text(rows, title).encode("cp437", "replace"))
        for area_id, part in sorted(areas.items(), key=lambda kv: kv[1][0]["area_name"].casefold()):
            base = re.sub(r"[^A-Za-z0-9_-]+", "_", str(part[0].get("area_tag") or part[0]["area_name"])).strip("_") or "AREA%d" % area_id
            name, n = base + ".TXT", 1
            while name.casefold() in used:                      # zwei Bretter dürfen nicht dieselbe Datei belegen
                n += 1
                name = "%s_%d.TXT" % (base, n)
            used.add(name.casefold())
            z.writestr(name, file_list_text(part, "%s - %s" % (title, part[0]["area_name"])).encode("cp437", "replace"))


@action("file_list_get")
async def file_list_get(s, arg: str) -> None:
    """FILES.ZIP mit allen Dateien, die dieser Benutzer sehen darf (eine Textdatei je Brett), zum Herunterladen. Zählt nicht als Download."""
    rows = s.server.db.master_files(s.level, s.user["id"], LIST_LIMIT)
    if not rows:
        await s.say("files.list.empty")
        return await s.pause()
    title = "%s - %s" % (s.server.config.bbs_name, time.strftime("%Y-%m-%d"))
    await s.say("files.list.ready", n=len(rows))
    with tempfile.TemporaryDirectory(dir=str(s.server.tmp_dir)) as tmp:
        path = Path(tmp) / "FILES.ZIP"
        write_file_list_zip(path, rows, title)
        sent = await send_files(s, [("FILES.ZIP", path)])
    if sent:
        await s.say("files.list.done")
    await s.pause()


@action("file_search")
async def file_search(s, arg: str) -> None:
    text = (await s.prompt("files.search", 40)).strip()
    if not text:
        return
    rows = s.server.db.search_files(text, s.level, s.user["id"])
    await browse(s, s.t("files.search.title", q=text), rows)


@action("file_approve")
async def file_approve(s, arg: str) -> None:
    if s.level < 200:
        return await s.say("msg.noaccess")
    db = s.server.db
    pending = db.pending_files()
    if not pending:
        await s.say("files.pending.none")
        return await s.pause()
    for f in pending:
        await s.say("files.pending.item", name=esc(f["name"]), size=human(f["size"]),
                    who=esc(f["uploader"]), area=esc(f["area_name"]))
        for line in (f["description"] or "").split("\n"):
            await s.term.send("    %s\n" % colordesc.show(line, 78, "|08", s.server.config.desc_colors))
        while True:
            key = await choice.prompt(s, "files.pending.cmds")
            await s.term.send("|07\n")
            k = key.upper() if len(key) == 1 else key
            if k == "A":
                db.set_file_status(f["id"], "ok")
                access.award_upload(s.server.config, db, f["uploader_id"], f["size"])
                await s.say("files.approved")
                break
            if k == "R":
                s.server.storage.delete(f)
                db.delete_file(f["id"])
                await s.say("files.rejected")
                break
            if k == "V":
                await view_file(s, f)
                continue
            if k == "S":
                break
            if k in ("Q", "ESC"):
                return


@action("filearea_add")
async def filearea_add(s, arg: str) -> None:
    if s.level < 200:
        return await s.say("msg.noaccess")
    db = s.server.db
    tag = (await s.prompt("sysop.area.tag", 40)).strip().lower()
    if not re.match(r"^[a-z0-9_]{2,40}$", tag):
        return await s.say("sysop.area.badtag")
    if db.file_area_tag_exists(tag):
        return await s.say("sysop.area.exists")
    name = (await s.prompt("sysop.area.name", 30)).strip()
    if not name:
        return await s.say("msg.cancelled")
    desc = (await s.prompt("sysop.area.desc", 60)).strip()
    db.create_file_area(tag, name, desc)
    await s.say("sysop.area.done")
    await s.pause()
