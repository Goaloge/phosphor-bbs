"""Kommandozeile:  python -m phosphor init | run"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import colordesc
from . import __version__, auth, backup, nodediff
from .nodelist import NodelistError
from .config import Config
from .db import Database
from .server import BBSServer, setup_logging


def cmd_init(args) -> int:
    base = Path(args.dir)
    cfg_path = base / "config" / "bbs.json"
    if cfg_path.exists():
        cfg = Config.load(cfg_path)
        print("Konfiguration vorhanden: %s" % cfg_path)
        for flag, given, current in (("--name", args.name, cfg.bbs_name), ("--sysop", args.sysop, cfg.sysop_name)):
            if given is not None and given != current:        # nichts stillschweigend ignorieren
                print("Hinweis: %s %r wurde NICHT übernommen, die Instanz ist schon eingerichtet (aktuell %r). "
                      "Ändere es in der Steuer-Oberfläche (Einstellungen) oder in config/bbs.json." % (flag, given, current),
                      file=sys.stderr)
    else:
        cfg = Config(bbs_name=args.name or "Phosphor BBS", sysop_name=args.sysop or "Sysop")
        if args.port:
            cfg.port = args.port
        cfg.save(cfg_path)
        print("Konfiguration angelegt: %s" % cfg_path)
    (base / "data").mkdir(parents=True, exist_ok=True)
    doors_path = base / "config" / "doors.json"
    if not doors_path.exists():
        doors_path.write_text(json.dumps([{
            "key": "G", "name": "Number Guess / Zahlenraten", "level": 10, "pty": False, "encoding": "utf8",
            "max_minutes": 15, "command": ["{python}", "-m", "phosphor.doors_examples.guess"]}],
            indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    from .games import install_all
    for note in install_all(base):
        print(note)
    db = Database(base / "data" / "bbs.db")
    if db.get_user_by_handle(cfg.sysop_name):
        print("Sysop-Konto '%s' existiert bereits." % cfg.sysop_name)
        return 0
    pw = os.environ.get("PHOSPHOR_SYSOP_PASSWORD")
    if not pw:
        pw = getpass.getpass("Passwort für Sysop '%s': " % cfg.sysop_name)
        if pw != getpass.getpass("Wiederholen: "):
            print("Passwörter stimmen nicht überein.", file=sys.stderr)
            return 1
    if len(pw) < cfg.min_password:
        print("Passwort zu kurz (mind. %d Zeichen)." % cfg.min_password, file=sys.stderr)
        return 1
    db.create_user(cfg.sysop_name, auth.hash_password(pw), level=255, lang=cfg.default_lang)
    print("Sysop-Konto '%s' angelegt. Start:  python -m phosphor run --dir %s" % (cfg.sysop_name, base))
    return 0


def cmd_run(args) -> int:
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Konfiguration in %s - zuerst:  python -m phosphor init --dir %s" % (base, base),
              file=sys.stderr)
        return 1
    setup_logging(base)
    server = BBSServer(base)
    if args.port:
        server.config.port = args.port
    if args.host:
        server.config.host = args.host
    try:
        asyncio.run(server.serve_forever())
    except KeyboardInterrupt:
        print("\nBeendet.")
    return 0


def cmd_purge(args) -> int:
    """Bereinigung sofort ausführen (alte Nachrichten, inaktive und abgelaufene Konten), ohne die BBS zu starten."""
    import asyncio
    from .maintenance import run_job
    from .server import BBSServer
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    server = BBSServer(base)
    try:
        print(asyncio.run(run_job(server, "purge")))
    finally:
        server.db.close()
    return 0


def cmd_countries(args) -> int:
    from . import geoblock
    base = Path(args.dir)
    codes = geoblock.parse_codes(" ".join(args.codes))
    if not codes:
        print("Gib Länderkürzel an, zum Beispiel: python3 -m phosphor countries ru cn", file=sys.stderr)
        return 2
    print("Lade die Adresslisten von ipdeny.com nach %s ..." % (base / "config" / "countries"))
    res = geoblock.fetch(base, codes)
    for c, r in res.items():
        print("  %s: %s" % (c.upper(), r))
    print("Trage die Länder unter Einstellungen → „Benutzer & Anmeldung“ → „Gesperrte Länder“ ein und starte die BBS neu.")
    return 0 if all(r == "ok" for r in res.values()) else 1


def cmd_backup(args) -> int:
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    path = backup.create_backup(base, db, cfg.backup_files, cfg.backup_keep)
    from .storage import Storage
    storage = Storage(base, db, cfg.file_roots)
    legacy = storage.legacy.resolve()
    outside = [a["name"] for a in db.all_areas("f") if a["path"] and legacy not in storage.area_dir(a).resolve().parents]
    areas = [(a["tag"], storage.area_dir(a)) for a in db.all_areas("f")]
    db.close()
    status = backup.finish(base, path, cfg, backup.mirror_sources(base, areas))
    for text in backup.problems(status):
        print("Achtung: %s" % text)
    if outside and cfg.backup_files:
        print("Hinweis: nicht in der Sicherung (Ordner außerhalb von data/files): %s" % ", ".join(outside))
    print("Sicherung erstellt: %s" % path)
    return 0


def cmd_restore(args) -> int:
    base = Path(args.dir)
    print("ACHTUNG: Die BBS darf dabei nicht laufen. Die bisherige Datenbank bleibt als bbs.db.before-restore erhalten.")
    if not args.yes and input("Wirklich aus %s wiederherstellen? [j/N] " % args.archive).strip().lower() not in ("j", "y"):
        print("Abgebrochen.")
        return 1
    try:
        backup.restore_backup(Path(args.archive), base)
    except backup.BackupError as exc:
        print("Fehler: %s" % exc, file=sys.stderr)
        return 1
    print("Wiederhergestellt.")
    return 0


def cmd_menucheck(args) -> int:
    """menus.json des gewählten Themes auf Fehler prüfen (unbekannte Aktionen, fehlende Menüs und Texte, doppelte Tasten)."""
    from . import session  # noqa: F401  (registriert alle Menüaktionen)
    from .config import Config
    from .menus import check_menus
    from . import pluginpkg
    from .theme import Theme
    base = Path(args.dir)
    cfg = Config.load(base / "config" / "bbs.json") if (base / "config" / "bbs.json").exists() else Config()
    theme = Theme(base, cfg.theme)
    problems = check_menus(theme.menus(), {l: theme._lang[l] for l in cfg.languages if l in theme._lang},
                           pluginpkg.actions(base, cfg.plugins_enabled))
    for line in problems:
        print(line)
    print("%d Menü(s), %d Problem(e)." % (len(theme.menus()), len(problems)))
    return 1 if problems else 0


def cmd_files_relocate(args) -> int:
    """Alte Nummern-Dateien (oder mit --all alle falsch liegenden) in die Ordner ihrer Bereiche verschieben."""
    from .storage import Storage
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    try:
        storage = Storage(base, db, cfg.file_roots)
        if args.undo:
            journal = Path(args.undo)
            if not journal.is_file():
                print("Protokoll nicht gefunden: %s" % journal, file=sys.stderr)
                return 1
            r = storage.undo(journal)
            print("%d Datei(en) zurückgelegt, %d übersprungen." % (r["restored"], r["skipped"]))
            return 0
        items = storage.plan(args.all)
        for i in items:
            print("%-6d %-30s %s" % (i["id"], i["name"][:30], "PROBLEM: " + i["problem"] if i["problem"] else "-> " + i["target"]))
        movable = sum(1 for i in items if not i["problem"])
        if not args.apply:
            print("%d Datei(en) würden verschoben, %d mit Problem. Mit --apply ausführen." % (movable, len(items) - movable)
                  if items else "Nichts zu tun.")
            return 0
        r = storage.relocate(args.all)
    finally:
        db.close()
    print("%d verschoben, %d übersprungen, %d gescheitert." % (r["moved"], r["skipped"], r["failed"]))
    if r["journal"]:
        print("Datenbank-Sicherung: %s\nZurücknehmen: python3 -m phosphor files-relocate --dir %s --undo %s" % (r["backup"], args.dir, r["journal"]))
    return 1 if r["failed"] else 0


def cmd_files_check(args) -> int:
    from .storage import Storage
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    try:
        r = Storage(base, db, cfg.file_roots).check()
    finally:
        db.close()
    print("%(checked)d geprüft, %(offline)d offline, %(back)d wieder da, %(resized)d Größen geändert." % r)
    return 0


def cmd_files_pack(args) -> int:
    from .storage import Storage
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    try:
        r = Storage(base, db, cfg.file_roots).pack(args.yes)
    finally:
        db.close()
    for name in r["missing"]:
        print("fehlt: %s" % name)
    for name in r["skipped"]:
        print("Bereich „%s“ übersprungen: Ordner nicht erreichbar." % name)
    print("%d Einträge ohne Datei, %d entfernt.%s" % (len(r["missing"]), r["removed"], "" if args.yes else " Zum Entfernen mit --yes."))
    return 0


def cmd_mass_upload(args) -> int:
    from . import filetools
    from .storage import Storage
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    try:
        area_ids = None
        if args.area:
            area = db.file_area_by_tag(args.area)
            if area is None:
                print("Unbekannter Dateibereich: %s" % args.area, file=sys.stderr)
                return 1
            area_ids = [area["id"]]
        sysop = next((u for u in db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
        if sysop is None:
            print("Kein Sysop-Konto gefunden.", file=sys.stderr)
            return 1
        report = filetools.mass_upload(db, Storage(base, db, cfg.file_roots), cfg, sysop["id"], area_ids, args.dry_run)
    finally:
        db.close()
    if not report:
        print("Nichts Neues in den Bereichsordnern.")
        return 0
    words = {"ok": "würde eingetragen" if args.dry_run else "eingetragen",
             "update": "Beschreibung würde geändert" if args.dry_run else "Beschreibung geändert"}
    for r in report:
        print("%-40s %-20s %s" % (r["file"][:40], r["area"][:20], words.get(r["status"], "übersprungen (%s)" % r["status"])))
        if r["status"] in words and r["description"]:
            print("      [%s] %s" % (r["source"] or "-", colordesc.strip(r["description"].split("\n")[0])))
    return 0


def cmd_unpack(args) -> int:
    import tempfile
    from . import archives, filetools
    from .storage import Storage
    base = Path(args.dir)
    archive = Path(args.archive)
    if not (base / "config" / "bbs.json").exists() or not archive.is_file():
        print("Instanz oder Archiv nicht gefunden.", file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    try:
        area = db.file_area_by_tag(args.area)
        sysop = next((u for u in db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
        if area is None or sysop is None:
            print("Unbekannter Dateibereich oder kein Sysop-Konto.", file=sys.stderr)
            return 1
        (base / "data" / "tmp").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(base / "data" / "tmp")) as tmp:
            try:
                cands = filetools.unpack_prepare(cfg, archive, archive.name, area["tag"], Path(tmp))
            except archives.ArchiveError as exc:
                print("Entpacken abgelehnt: %s" % exc.reason, file=sys.stderr)
                return 1
            report = filetools.commit(db, Storage(base, db, cfg.file_roots), cands, sysop["id"])
    finally:
        db.close()
    for r in report:
        print("%-40s %s" % (r["name"][:40], "übernommen" if r["status"] == "ok" else "übersprungen (%s)" % r["status"]))
    print("%d Datei(en) übernommen." % sum(1 for r in report if r["status"] == "ok"))
    return 0


def cmd_qwk_poll(args) -> int:
    """QWK-Netz jetzt abfragen (die BBS darf dabei laufen; dann ihren eigenen Zeitplan beachten)."""
    from . import qwknet
    from .server import BBSServer
    base = Path(args.dir).resolve()
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    hubs = qwknet.load(base)
    if not hubs:
        print("Keine Hubs: config/qwknet.json fehlt oder ist unbrauchbar.", file=sys.stderr)
        return 1
    server = BBSServer(base)

    async def run() -> int:
        results = [await qwknet.poll(server, h) for h in hubs]
        print("\n".join(results))
        return 1 if any(": failed:" in r for r in results) else 0

    try:
        return asyncio.run(run())
    finally:
        server.db.close()


def cmd_import_files(args) -> int:
    """Dateien aus <instanz>/import/ in die Dateibereiche übernehmen (BBS darf dabei laufen)."""
    from . import filetools
    from .server import BBSServer
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    server = BBSServer(base)
    try:
        area = None
        if args.area:
            area = server.db.file_area_by_tag(args.area)
            if area is None:
                print("Unbekannter Dateibereich: %s" % args.area, file=sys.stderr)
                return 1
        sysop = next((u for u in server.db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
        if sysop is None:
            print("Kein Sysop-Konto gefunden.", file=sys.stderr)
            return 1
        report = filetools.import_all(server, sysop["id"], area)
    finally:
        server.db.close()
    if not report:
        print("Nichts zu importieren in %s" % filetools.import_dir(base))
    for r in report:
        print("%-40s %-20s %s" % (r["name"][:40], r["area"][:20], "übernommen" if r["status"] == "ok" else "übersprungen (%s)" % r["status"]))
    return 0


def cmd_passwd(args) -> int:
    """Passwort eines Benutzers zurücksetzen (z. B. wenn der Sysop ausgesperrt ist)."""
    base = Path(args.dir)
    db = Database(base / "data" / "bbs.db")
    user = db.get_user_by_handle(args.handle)
    if not user:
        print("Benutzer '%s' nicht gefunden." % args.handle, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    pw = os.environ.get("PHOSPHOR_PASSWORD") or getpass.getpass("Neues Passwort für %s: " % user["handle"])
    if len(pw) < cfg.min_password:
        print("Passwort zu kurz (mind. %d Zeichen)." % cfg.min_password, file=sys.stderr)
        return 1
    db.set_password(user["id"], auth.hash_password(pw), forced=True)
    db.update_user(user["id"], locked=0)
    print("Passwort gesetzt, Konto entsperrt.")
    return 0


def cmd_nodediff(args) -> int:
    """Eine Nodediff-Datei von Hand auf die aktuelle Nodelist anwenden (das laufende BBS lädt die neue Liste selbst)."""
    base = Path(args.dir)
    pattern = "nodelist.*"
    try:
        pattern = str(json.loads((base / "config" / "ftn.json").read_text(encoding="utf-8")).get("nodelist", pattern))
    except (OSError, ValueError):
        pass
    directory = base / "data" / "ftn" / "nodelist"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        target, nl, again = nodediff.apply_file(directory, pattern, Path(args.file))
    except (NodelistError, OSError) as exc:
        print("Nodediff abgelehnt: %s" % exc, file=sys.stderr)
        return 1
    print("%s: %s (%d Knoten, Tag %d)" % ("Schon vorhanden" if again else "Neue Nodelist", target.name, len(nl), nl.day))
    return 0


def cmd_import_echos(args) -> int:
    """FIDONET.NA oder (mit --files) FILEBONE.NA in config/ftn.json übernehmen."""
    from . import echolist
    config = Path(args.dir) / "config" / "ftn.json"
    try:
        added = echolist.merge(config, echolist.read(Path(args.file)), files=args.files, link=args.link,
                               group=args.group, apply=not args.dry_run)
    except (OSError, ValueError, KeyError) as exc:
        print("Fehler: %s" % exc, file=sys.stderr)
        return 1
    for tag in added:
        print(tag)
    print("%d neue Bereiche%s." % (len(added), " (nur Probelauf)" if args.dry_run else ", BBS neu starten"))
    return 0


def cmd_toplists(args) -> int:
    """Die Top-Listen als Anzeigedatei schreiben (zum Zeigen mit `show:toplists` oder für eine Webseite)."""
    from .extras import toplist_text
    from .theme import Theme
    base = Path(args.dir)
    path = base / "config" / "bbs.json"
    cfg = Config.load(path) if path.is_file() else Config()
    if not (base / "data" / "bbs.db").is_file():
        print("Keine Datenbank unter %s." % base, file=sys.stderr)
        return 1
    theme = Theme(base, cfg.theme)
    db = Database(base / "data" / "bbs.db")
    try:
        text = toplist_text(db, theme, args.lang or cfg.default_lang, cfg.new_user_level)
    finally:
        db.close()
    out = Path(args.out) if args.out else base / "themes" / cfg.theme / "screens" / "toplists.ans"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out)
    return 0


def cmd_descriptions(args) -> int:
    """Leere Dateibeschreibungen aus dem Inhalt (FILE_ID.DIZ usw.) nachtragen. Ohne --apply nur anzeigen."""
    from . import descriptions
    from .storage import Storage
    base = Path(args.dir)
    if not (base / "config" / "bbs.json").exists():
        print("Keine Instanz in %s" % base, file=sys.stderr)
        return 1
    cfg = Config.load(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    found = empty = 0
    try:
        storage = Storage(base, db, cfg.file_roots)
        for row in db.conn.execute("SELECT id FROM files WHERE TRIM(description)='' ORDER BY id").fetchall():
            f = db.get_file(row["id"])
            empty += 1
            if not storage.available(f):
                continue
            text = descriptions.describe(storage.path(f), cfg.desc_sources, f["name"], index_cfg=cfg)[0]
            if text:
                found += 1
                print("%s: %s" % (f["name"], text.split("\n")[0][:60]))
                if args.apply:
                    db.update_file(f["id"], description=text[:2000])
    finally:
        db.close()
    print("%d ohne Beschreibung, %d %s." % (empty, found, "nachgetragen" if args.apply else "ließen sich nachtragen (--apply speichert)"))
    return 0


def cmd_archivers(args) -> int:
    """Zeigen, womit jedes Archivformat hier geöffnet wird."""
    import shlex
    from . import archives
    path = Path(args.dir) / "config" / "bbs.json"
    cfg = Config.load(path) if path.is_file() else Config()
    print("zip, tar, tar.gz   eingebaut")
    missing = 0
    for ext in sorted(archives.parse_archivers(cfg.archivers)):
        words = shlex.split(archives.command(ext, 1, cfg.archivers))
        program = archives.find_program(words[0]) if words else None
        missing += program is None
        print("%-18s %s" % (ext[1:], program or "FEHLT (%s)" % (words[0] if words else "kein Befehl")))
    if missing:
        print("\n7-Zip deckt 7z, arj, lha/lzh, rar und cab ab: „Zusatzpakete installieren.command“, unter Windows: winget install 7zip.7zip")
    return 0


def cmd_cert(args) -> int:
    """Selbstsigniertes TLS-Zertifikat für Telnet-über-TLS erzeugen (braucht das Programm openssl)."""
    base = Path(args.dir)
    cfg = Config.load(base / "config" / "bbs.json")
    cert, key = (Path(p) if Path(p).is_absolute() else base / p for p in (cfg.tls_cert, cfg.tls_key))
    if (cert.exists() or key.exists()) and not args.force:
        print("Zertifikat existiert schon (%s). Mit --force überschreiben." % cert, file=sys.stderr)
        return 1
    openssl = shutil.which("openssl")
    if not openssl:
        print("openssl nicht gefunden. Zertifikat und Schlüssel manuell nach %s bzw. %s legen." % (cert, key),
              file=sys.stderr)
        return 1
    cert.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
                    "-out", str(cert), "-days", "825", "-subj", "/CN=" + args.host],
                   check=True, capture_output=True)
    os.chmod(key, 0o600)
    print("Zertifikat erzeugt: %s\nJetzt in %s einen Port setzen, z. B. \"tls_port\": 2325, und neu starten."
          % (cert, base / "config" / "bbs.json"))
    return 0


def cmd_local(args) -> int:
    from . import localconsole
    return localconsole.main(Path(args.dir).resolve(), args.user, args.port)


def cmd_gui(args) -> int:
    from . import gui
    return gui.serve(Path(args.dir).resolve(), args.port, not args.no_browser)


def cmd_app(args) -> int:
    from . import app
    return app.run(Path(args.dir).resolve(), args.port)


def cmd_setup(args) -> int:
    from . import setup
    return setup.run(args)


def cmd_launch(args) -> int:
    from . import setup
    return setup.launch(args)


def cmd_remote(args) -> int:
    from . import remote
    return remote.run(args)


def cmd_wiki(args) -> int:
    from . import manual
    if args.export:
        print("%d Seiten nach %s geschrieben (Start: index.html)" % (manual.export(Path(args.export)), args.export))
    elif args.page:
        try:
            print("\n".join(manual.to_text(manual.page(args.page, args.lang))))
        except ValueError:
            print("Unbekannte Seite: %s" % args.page, file=sys.stderr)
            return 1
    else:
        for p in manual.pages(args.lang):
            print("%-22s %s" % (p["id"], p["title"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="phosphor", description="Phosphor BBS %s" % __version__)
    p.add_argument("--version", action="version", version="Phosphor BBS %s" % __version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init", help="Instanz anlegen (Konfiguration, Datenbank, Sysop)")
    pi.add_argument("--dir", default="instance")
    pi.add_argument("--name", default=None)
    pi.add_argument("--sysop", default=None)
    pi.add_argument("--port", type=int, default=0)
    pr = sub.add_parser("run", help="BBS starten")
    pr.add_argument("--dir", default="instance")
    pr.add_argument("--port", type=int, default=0)
    pr.add_argument("--host", default="")
    pco = sub.add_parser("countries", help="Adresslisten gesperrter Länder laden (config/countries/)")
    pco.add_argument("codes", nargs="+", help="Länderkürzel, z. B. ru cn")
    pco.add_argument("--dir", default="instance")
    pb = sub.add_parser("backup", help="Sicherung erstellen (data/backups/)")
    pb.add_argument("--dir", default="instance")
    px = sub.add_parser("restore", help="Sicherung wiederherstellen (BBS vorher stoppen!)")
    px.add_argument("archive")
    px.add_argument("--dir", default="instance")
    px.add_argument("--yes", action="store_true", help="ohne Rückfrage")
    pp = sub.add_parser("passwd", help="Passwort eines Benutzers zurücksetzen")
    pp.add_argument("handle")
    pp.add_argument("--dir", default="instance")
    pi = sub.add_parser("import-files", help="Dateien aus <instanz>/import/ in die Dateibereiche übernehmen")
    pi.add_argument("--dir", default="instance")
    pi.add_argument("--area", default="", help="Bereichskürzel für lose Dateien direkt in import/")
    pr = sub.add_parser("files-relocate", help="alte Dateien in die Bereichsordner umziehen (ohne --apply nur Probelauf)")
    pr.add_argument("--dir", default="instance")
    pr.add_argument("--apply", action="store_true", help="wirklich verschieben (sichert vorher die Datenbank)")
    pr.add_argument("--all", action="store_true", help="auch schon einsortierte Dateien in den aktuellen Ordner ihres Bereichs")
    pr.add_argument("--undo", default="", help="Umzug anhand eines Protokolls (data/backups/umzug-*.jsonl) zurücknehmen")
    pk = sub.add_parser("files-check", help="Dateien auf der Platte prüfen: Fehlendes als offline markieren, Größen nachziehen")
    pk.add_argument("--dir", default="instance")
    fp = sub.add_parser("files-pack", help="Einträge ohne Datei entfernen (ohne --yes nur anzeigen)")
    fp.add_argument("--dir", default="instance")
    fp.add_argument("--yes", action="store_true", help="wirklich entfernen")
    mu = sub.add_parser("mass-upload", help="neue Dateien aus den Bereichsordnern eintragen")
    mu.add_argument("--dir", default="instance")
    mu.add_argument("--area", default="", help="nur dieser Bereich (Kürzel)")
    mu.add_argument("--dry-run", action="store_true", help="nur anzeigen, was eingetragen würde")
    up = sub.add_parser("unpack", help="ein Archiv in einen Dateibereich entpacken")
    up.add_argument("archive")
    up.add_argument("--area", required=True, help="Kürzel des Zielbereichs")
    up.add_argument("--dir", default="instance")
    pw = sub.add_parser("qwk-poll", help="QWK-Netz: die Hubs aus config/qwknet.json jetzt abfragen")
    pw.add_argument("--dir", default="instance")
    pm = sub.add_parser("menucheck", help="menus.json des Themes auf Fehler prüfen")
    pm.add_argument("--dir", default="instance")
    pu = sub.add_parser("purge", help="Bereinigung jetzt: alte Nachrichten, inaktive und abgelaufene Konten")
    pu.add_argument("--dir", default="instance")
    pn = sub.add_parser("nodediff", help="Nodediff-Datei auf die aktuelle Nodelist anwenden")
    pn.add_argument("file")
    pn.add_argument("--dir", default="instance")
    pe = sub.add_parser("import-echos", help="Echoliste (FIDONET.NA, FILEBONE.NA) in ftn.json übernehmen")
    pe.add_argument("file")
    pe.add_argument("--dir", default="instance")
    pe.add_argument("--files", action="store_true", help="Dateiechos (FILEBONE.NA) statt Nachrichtenechos")
    pe.add_argument("--link", default="", help="die neuen Bereiche gleich diesem Link zuordnen")
    pe.add_argument("--group", default="", help="Echo-Gruppe für die neuen Bereiche")
    pe.add_argument("--dry-run", action="store_true", help="nur anzeigen")
    pt = sub.add_parser("toplists", help="Top-Listen als Anzeigedatei schreiben")
    pt.add_argument("--dir", default="instance")
    pt.add_argument("--out", default="")
    pt.add_argument("--lang", choices=("de", "en"), default="")
    pd = sub.add_parser("descriptions", help="leere Dateibeschreibungen aus den Archiven nachtragen")
    pd.add_argument("--dir", default="instance")
    pd.add_argument("--apply", action="store_true", help="speichern (sonst nur anzeigen)")
    pv = sub.add_parser("archivers", help="prüfen, welche Archivformate geöffnet werden können")
    pv.add_argument("--dir", default="instance")
    pc = sub.add_parser("cert", help="selbstsigniertes TLS-Zertifikat erzeugen")
    pc.add_argument("--dir", default="instance")
    pc.add_argument("--host", default="localhost", help="Hostname im Zertifikat")
    pc.add_argument("--force", action="store_true")
    pl = sub.add_parser("local", help="Lokaler Login: Sysop-Konsole im Terminal (ohne Passwort, nur auf diesem Rechner)")
    pl.add_argument("--dir", default="instance")
    pl.add_argument("--user", default=None, help="Konto statt des Sysops")
    pl.add_argument("--port", type=int, default=0, help="Telnet-Port der laufenden BBS (Standard: aus der Konfiguration)")
    pa = sub.add_parser("app", help="Steuer-Oberfläche als eigene App (Fenster, kein Browser)")
    pa.add_argument("--dir", default="instance")
    pa.add_argument("--port", type=int, default=0, help="Port der Oberfläche (0 = fester Port dieser Instanz)")
    pg = sub.add_parser("gui", help="Steuer-Oberfläche im Browser (BBS starten/stoppen, Konfiguration)")
    pg.add_argument("--dir", default="instance")
    pg.add_argument("--port", type=int, default=0, help="Port der Oberfläche (0 = frei wählen)")
    pg.add_argument("--no-browser", action="store_true", help="Browser nicht automatisch öffnen")
    ps = sub.add_parser("setup", help="Einrichtungsassistent: BBS anlegen, Zusatzpakete, Verknüpfung, Start beim Hochfahren")
    ps.add_argument("--dir", default="", help="Ordner der BBS (ohne Angabe: Rückfrage, Vorschlag ~/bbs)")
    sub.add_parser("launch", help="Menüeintrag: Steuer-Oberfläche der BBS in ~/bbs öffnen (beim ersten Mal Einrichtung)")
    prm = sub.add_parser("remote", help="Steuer-Oberfläche einer BBS auf einem anderen Rechner (z. B. Raspberry Pi) per SSH öffnen")
    prm.add_argument("target", nargs="?", default="", help="benutzer@adresse")
    prm.add_argument("--dir", default="~/bbs", help="Ordner der BBS auf dem anderen Rechner")
    prm.add_argument("--port", type=int, default=0)
    ppl = sub.add_parser("plugin", help="Erweiterungen entwickeln: new, check, test, pack")
    ppl.add_argument("tool", choices=("new", "check", "test", "pack"), help="Werkzeug")
    ppl.add_argument("target", help="Name (bei new) oder Ordner des Plugins")
    ppl.add_argument("--port", type=int, default=0, help="Telnet-Port für test (Vorgabe 2399)")
    pm2 = sub.add_parser("wiki", help="Handbuch lesen oder als HTML ausgeben")
    pm2.add_argument("page", nargs="?", default="", help="Kennung der Seite; ohne Angabe die Liste")
    pm2.add_argument("--export", default="", help="ganzes Handbuch als HTML in diesen Ordner")
    pm2.add_argument("--lang", choices=("de", "en"), default="de", help="Sprache")
    return p


def cmd_plugin(args) -> int:
    from . import plugintool
    return plugintool.run(args.tool, args.target, args.port)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return {"plugin": cmd_plugin, "wiki": cmd_wiki, "init": cmd_init, "local": cmd_local, "gui": cmd_gui, "setup": cmd_setup, "launch": cmd_launch, "remote": cmd_remote, "app": cmd_app, "run": cmd_run, "backup": cmd_backup, "countries": cmd_countries, "cert": cmd_cert,
            "restore": cmd_restore, "passwd": cmd_passwd, "nodediff": cmd_nodediff, "purge": cmd_purge, "menucheck": cmd_menucheck, "import-files": cmd_import_files,
            "files-relocate": cmd_files_relocate, "files-check": cmd_files_check, "files-pack": cmd_files_pack, "mass-upload": cmd_mass_upload, "unpack": cmd_unpack, "qwk-poll": cmd_qwk_poll, "import-echos": cmd_import_echos, "toplists": cmd_toplists, "archivers": cmd_archivers, "descriptions": cmd_descriptions}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
