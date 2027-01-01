"""Datenverwaltung für die Steuer-Oberfläche: Benutzer, Gruppen, Nachrichten- und Dateibereiche.

Arbeitet direkt auf der SQLite-Datenbank der Instanz (WAL, daher gleichzeitig mit der laufenden BBS möglich) und hält
sich an dieselben Regeln wie die Sysop-Menüs der BBS. Jede Änderung wird in data/logs/audit.log protokolliert.
Fehler der Eingabe sind `ValueError` mit einem lesbaren deutschen Text.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import control
from . import acs, auth, extras, profile
from .access import MB
from . import homepage
from .config import Config
from .db import Database
from .storage import Storage
from . import filetools
from .session import HANDLE_RE, RESERVED

GROUP_RE = re.compile(r"^[A-Za-z0-9_]{2,24}$")
log = logging.getLogger("phosphor.gui")
TAG_RE = re.compile(r"^[a-z0-9_]{2,40}$")
ACS_LABELS = {"acs": "sehen/lesen", "post_acs": "schreiben", "download_acs": "Download", "upload_acs": "Upload"}
TEXT_MAX = {"real_name": 60, "email": 100, "location": 60, "name": 40, "description": 100}


def _int(value: Any, label: str, lo: int, hi: int, none_ok: bool = False) -> Optional[int]:
    if value is None or (isinstance(value, str) and not value.strip()):
        if none_ok:
            return None
        raise ValueError("%s: Zahl erwartet" % label)
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not re.fullmatch(r"-?\d{1,9}", str(value).strip()):
        raise ValueError("%s: ganze Zahl erwartet" % label)
    n = int(value)
    if not lo <= n <= hi:
        raise ValueError("%s: Wert zwischen %d und %d erwartet" % (label, lo, hi))
    return n


def _text(value: Any, label: str, maxlen: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError("%s: Text erwartet" % label)
    value = value.strip()
    if any(ord(c) < 32 for c in value):
        raise ValueError("%s: Steuerzeichen sind nicht erlaubt" % label)
    if len(value) > maxlen:
        raise ValueError("%s: höchstens %d Zeichen" % (label, maxlen))
    if required and not value:
        raise ValueError("%s: darf nicht leer sein" % label)
    return value


def _bool(value: Any, label: str) -> int:
    if not isinstance(value, bool):
        raise ValueError("%s: Ja oder Nein erwartet" % label)
    return 1 if value else 0


def _ids(value: Any, label: str) -> List[int]:
    if not isinstance(value, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in value):
        raise ValueError("%s: Liste von Nummern erwartet" % label)
    return list(dict.fromkeys(value))


KICK_HINT = " Läuft die BBS, wird ein angemeldeter Anrufer innerhalb weniger Sekunden getrennt."

def _date(v: Any, label: str) -> Optional[int]:
    """Datum `JJJJ-MM-TT` (Ortszeit, 00:00 Uhr) als Zeitstempel; leer oder None = kein Ablauf."""
    if v in (None, "", False):
        return None
    if isinstance(v, bool) or not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        raise ValueError("%s: bitte JJJJ-MM-TT" % label)
    try:
        when = int(time.mktime(time.strptime(v.strip(), "%Y-%m-%d")))
    except (ValueError, OverflowError):
        raise ValueError("%s: kein gültiges Datum" % label)
    if when <= 0:
        raise ValueError("%s: kein gültiges Datum" % label)
    return when


class Data:
    READS = {"users", "user", "groups", "levels", "areas", "polls", "bbslist", "menus", "menu", "screens", "screen_get", "art_load", "texts", "overview", "online", "sysopchat", "poll_state", "event_state", "poll_log", "held_state", "hub_list", "stats", "network", "events", "monitor", "themes", "plugins", "homepage", "netadmin", "infotexts", "cds"}
    WRITES = {"infotexts_save", "infotexts_preview", "netadmin_settings", "netadmin_accept", "netadmin_reject", "netadmin_nodelist", "user_create", "user_update", "user_password", "user_groups", "user_credits", "user_delete",
              "group_save", "group_delete", "group_members", "levels_save", "mass_upload", "mass_start", "area_save", "area_delete",
              "folder_save", "folder_delete", "reorder", "poll_create", "poll_close", "poll_delete",
              "bbs_save", "bbs_status", "bbs_delete", "menu_save", "menu_delete", "screen_save", "screen_delete", "art_save", "art_export", "gallery_upload",
              "text_save", "text_reset", "text_preview", "kick", "sysopchat_act", "areafix", "poll_now", "event_run", "door_install", "door_window", "browse", "make_dir", "arrange",
              "theme_create", "theme_delete", "theme_set", "language_create", "language_delete", "language_set",
              "plugin_enable", "plugin_settings", "plugin_install", "plugin_remove", "allow_root",
              "homepage_save", "homepage_look", "homepage_preview",
              "cd_preview", "cd_insert", "cd_eject", "cd_describe"}

    def __init__(self, base: Path):
        self.progress: Dict[str, Any] = {}      # Stand eines langen Vorgangs, von der Oberfläche nebenher abgefragt
        self.base = Path(base)

    # -- Grundlagen
    def _config(self) -> Config:
        return Config.load(self.base / "config" / "bbs.json")

    @contextmanager
    def _db(self) -> Iterator[Database]:
        path = self.base / "data" / "bbs.db"
        if not path.exists():
            raise ValueError("Die Datenbank existiert noch nicht.")
        db = Database(path)
        db.conn.execute("PRAGMA busy_timeout=8000")
        try:
            yield db
        finally:
            db.close()

    def _audit(self, text: str) -> None:
        """Eine Zeile im Format der BBS an audit.log anhängen (jedes Mal neu geöffnet, so stört eine Rotation durch die BBS nicht)."""
        logdir = self.base / "data" / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        now = time.time()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)) + ",%03d" % int((now % 1) * 1000)
        line = "%s INFO phosphor.audit: [GUI] %s\n" % (stamp, text.replace("\n", " ").replace("\r", " "))
        with open(logdir / "audit.log", "a", encoding="utf-8") as f:
            f.write(line)

    # -- Menüs und ANSI-Dateien (siehe gui_menus.py)
    def _menus(self):
        from .gui_menus import MenuStore
        return MenuStore(self.base, self._audit)

    def menus(self) -> Dict[str, Any]:
        return self._menus().menus()

    def menu(self, mid: str) -> Dict[str, Any]:              # nicht „id“: die Abfrage wandelt dieses Feld in eine Zahl um
        return self._menus().menu(mid)

    def menu_save(self, **kw: Any) -> Dict[str, Any]:
        return self._menus().menu_save(**kw)

    def menu_delete(self, id: str) -> Dict[str, Any]:
        return self._menus().menu_delete(id)

    # -- Übersicht, wer ist online, Trennen (siehe gui_overview.py und control.py)
    def overview(self) -> Dict[str, Any]:
        from . import gui_overview
        cfg = self._config()
        try:
            with self._db() as db:
                data = gui_overview.counts_and_recent(db)
                data["calling"] = [c.get("node") for c in control.read_calls(self.base) if not c.get("ended") and not c.get("sysop")]
        except ValueError:
            data = {"counts": {}, "recent": []}
        data["attention"] = gui_overview.attention(self.base, cfg, data["counts"])
        data["online"] = gui_overview.online(self.base)
        data["reach"] = gui_overview.reach(cfg)
        from . import gui_stats
        try:
            data["polls"] = gui_stats.schedule(self.base)
        except (OSError, ValueError):
            data["polls"] = []
        from . import syscheck
        data["programs"] = syscheck.check(self.base, cfg)
        data["system"] = syscheck.current_system()
        return data

    def monitor(self, days: Any = 30) -> Dict[str, Any]:
        from . import monitor
        with self._db() as db:
            return monitor.report(self.base, db, _int(days, "Zeitraum", 1, 365))

    def stats(self) -> Dict[str, Any]:
        from . import gui_stats
        with self._db() as db:
            return gui_stats.stats(db)

    def network(self) -> Dict[str, Any]:
        from . import gui_stats
        with self._db() as db:
            return gui_stats.network(self.base, db)

    def events(self, limit: int = 80) -> Dict[str, Any]:
        from . import gui_stats
        return gui_stats.events(self.base, int(limit))

    def online(self) -> Dict[str, Any]:
        from . import control
        return control.read_online(self.base)

    def sysopchat(self) -> Dict[str, Any]:
        """Die Sysop-Rufe; wer das fragt, hat das Backend offen (die BBS lässt Rufe dann auch ohne Terminal-Sysop zu)."""
        from . import control
        control.touch_panel(self.base)
        return {"calls": control.read_calls(self.base), "name": self._config().sysop_name or "Sysop"}

    def sysopchat_act(self, op: Any = None, id: Any = None, text: Any = "") -> Dict[str, Any]:
        from . import control
        return {"ok": True, "message": control.request_chat(self.base, op, id, text)}

    def kick(self, node: Any = None, handle: Any = None) -> Dict[str, Any]:
        from . import control
        message = control.request_kick(self.base, node, handle)
        self._audit("requested disconnect of node %s (%s)" % (node, handle or "not logged in"))
        return {"ok": True, "message": message}

    # -- Texteditor (siehe gui_texts.py)
    def _texts(self):
        from .gui_texts import TextStore
        return TextStore(self.base, self._audit)

    def texts(self) -> Dict[str, Any]:
        return self._texts().texts()

    def text_save(self, key: str = "", values: Any = None) -> Dict[str, Any]:
        return self._texts().text_save(key, values)

    def text_reset(self, key: str = "", langs: Any = None) -> Dict[str, Any]:
        return self._texts().text_reset(key, langs)

    def text_preview(self, text: Any = "", lang: str = "") -> Dict[str, Any]:
        return self._texts().text_preview(text, lang)

    def screens(self) -> Dict[str, Any]:
        return self._menus().screens()

    def screen_get(self, name: str) -> Dict[str, Any]:
        return self._menus().screen_get(name)

    def screen_save(self, name: str, text: Any = None, data: Any = None) -> Dict[str, Any]:
        return self._menus().screen_save(name, text, data)

    def art_load(self, name: str) -> Dict[str, Any]:
        return self._menus().art_load(name)

    def art_save(self, name: str, rows: Any, width: Any = 80, clear: Any = False, tickers: Any = None) -> Dict[str, Any]:
        return self._menus().art_save(name, rows, width, clear, tickers)

    def art_export(self, rows: Any, width: Any = 80, clear: Any = False, title: str = "") -> Dict[str, Any]:
        return self._menus().art_export(rows, width, clear, title)

    def screen_delete(self, name: str) -> Dict[str, Any]:
        return self._menus().screen_delete(name)

    def gallery_upload(self, name: str = "", data: Any = "", replace: Any = False) -> Dict[str, Any]:
        """Ein Bild in die Gemäldesammlung (gallery/) legen, unverändert."""
        from . import gallery
        stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(str(name)).name).strip("._-")
        suffix = Path(stem).suffix.lower()
        if suffix not in gallery.SUFFIXES:
            stem, suffix = stem + ".ans", ".ans"
        stem = stem[:-len(suffix)][:40]
        if not stem:
            raise ValueError("Bitte einen Dateinamen angeben.")
        try:
            raw = base64.b64decode(str(data), validate=True)
        except ValueError:
            raise ValueError("Die Datei ließ sich nicht lesen.")
        if not raw or len(raw) > gallery.MAX_SIZE:
            raise ValueError("Die Datei ist leer oder zu groß.")
        path = self.base / "gallery" / (stem + suffix)
        if path.is_symlink() or (path.exists() and not replace):
            return {"ok": False, "exists": True, "name": path.name}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        self._audit("Gemäldesammlung: %s hochgeladen" % path.name)
        return {"ok": True, "name": path.name, "message": "Bild gespeichert."}

    # -- Themes und Sprachen (siehe gui_themes.py)
    def _themes(self):
        from .gui_themes import ThemeStore
        return ThemeStore(self.base, self._audit)

    def themes(self) -> Dict[str, Any]:
        return self._themes().overview()

    def theme_create(self, name: str = "", copy_from: str = "") -> Dict[str, Any]:
        return self._themes().theme_create(name, copy_from)

    def theme_delete(self, name: str = "") -> Dict[str, Any]:
        return self._themes().theme_delete(name)

    def theme_set(self, name: str = "", what: str = "", on: Any = True) -> Dict[str, Any]:
        return self._themes().theme_set(name, what, bool(on))

    def language_create(self, code: str = "", title: str = "", fallback: str = "en") -> Dict[str, Any]:
        return self._themes().language_create(code, title, fallback)

    def language_delete(self, code: str = "") -> Dict[str, Any]:
        return self._themes().language_delete(code)

    def language_set(self, code: str = "", what: str = "", on: Any = True) -> Dict[str, Any]:
        return self._themes().language_set(code, what, bool(on))

    # -- Erweiterungen (siehe gui_plugins.py)
    def _plugins(self):
        from .gui_plugins import PluginStore
        return PluginStore(self.base, self._audit)

    def plugins(self) -> Dict[str, Any]:
        return self._plugins().overview()

    def plugin_enable(self, name: str = "", on: Any = True) -> Dict[str, Any]:
        return self._plugins().enable(name, bool(on))

    def plugin_settings(self, name: str = "", values: Any = None, network: Any = False) -> Dict[str, Any]:
        return self._plugins().settings(name, values if isinstance(values, dict) else {}, bool(network))

    def plugin_install(self, data: str = "") -> Dict[str, Any]:
        return self._plugins().install(str(data))

    def plugin_remove(self, name: str = "") -> Dict[str, Any]:
        return self._plugins().remove(name)

    # -- Homepage
    def homepage(self, design: str = "") -> Dict[str, Any]:
        cfg = self._config()
        conf = homepage.settings(self.base)
        design = design if homepage.NAME.match(design or "") else conf["design"]
        name = design or cfg.theme
        look = homepage.look(self.base, name)
        roots = [self.base / "themes", homepage.PKG_THEMES]
        screens = sorted({p.name for d in homepage.dirs(self.base, name) for p in (d / "screens").glob("*.ans")
                          if homepage.ART_NAME.match(p.name)})
        return {"settings": conf, "design": design, "active_theme": cfg.theme,
                "themes": sorted({p.name for r in roots if r.is_dir() for p in r.iterdir() if p.is_dir() and homepage.NAME.match(p.name)}),
                "screens": screens, "colors": look["colors"], "css": look["css"], "has_logo": bool(look["logo"]),
                "web_port": cfg.web_port, "web_host": cfg.web_host, "web_tls": cfg.web_tls}

    def homepage_save(self, settings: Any = None, web_port: Any = None, web_host: Any = None) -> Dict[str, Any]:
        if not isinstance(settings, dict):
            raise ValueError("Ungültige Angaben.")
        cfg = self._config()
        port = cfg.web_port if web_port in (None, "") else int(web_port)
        host = cfg.web_host if web_host is None else str(web_host).strip()
        if not (port == 0 or 1 <= port <= 65535):
            raise ValueError("Der Port muss zwischen 1 und 65535 liegen (0 = aus).")
        if not re.match(r"^[0-9A-Za-z.:_-]{1,64}$", host):
            raise ValueError("Ungültige Adresse für den Webserver.")
        conf = homepage.clean(settings)
        path = self.base / "config" / "homepage.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")
        restart = (port, host) != (cfg.web_port, cfg.web_host)
        if restart:
            cfg.web_port, cfg.web_host = port, host
            cfg.save(self.base / "config" / "bbs.json")
        self._audit("homepage saved (%s)" % ("on" if conf["enabled"] else "off"))
        return {"ok": True, "message": "Gespeichert." + (" Port und Adresse gelten nach einem Neustart der BBS." if restart else "")}

    def homepage_look(self, design: str = "", colors: Any = None, css: Any = "", logo: str = "", logo_type: str = "",
                      remove_logo: Any = False) -> Dict[str, Any]:
        """Aussehen eines Designs in die eigene Instanz schreiben (mitgelieferte Dateien bleiben unberührt)."""
        name = design or self._config().theme
        if not homepage.NAME.match(name):
            raise ValueError("Ungültiger Name.")
        folder = self.base / "themes" / name / "web"
        picked = {k: v for k, v in (colors or {}).items() if k in homepage.COLORS and isinstance(v, str) and homepage.HEX.match(v)}
        css = str(css)
        if len(css) > homepage.MAX_CSS:
            raise ValueError("Das CSS ist zu lang.")
        data = None
        if logo:
            kind = homepage.LOGO_TYPES.get(logo_type)
            try:
                data = base64.b64decode(logo, validate=True)
            except ValueError:
                data = None
            if not kind or not data or len(data) > homepage.MAX_LOGO or not data.startswith(kind[1]):
                raise ValueError("Das Logo muss ein PNG, JPG, GIF oder WebP bis 512 KB sein.")
        folder.mkdir(parents=True, exist_ok=True)
        given = homepage.look(self.base, name, own=False)       # nur Abweichungen speichern, sonst kämen neue Fassungen nie an
        picked = {k: v for k, v in picked.items() if v.lower() != given["colors"][k].lower()}
        for file, content in (("web.json", json.dumps(picked, indent=2) if picked else ""),
                              ("style.css", "" if css.replace("\r", "") == given["css"] else css)):
            if content:
                (folder / file).write_text(content, encoding="utf-8")
            elif (folder / file).is_file():
                (folder / file).unlink()
        if data or remove_logo:
            for ext in homepage.LOGO_TYPES:
                if (folder / ("logo." + ext)).is_file():
                    (folder / ("logo." + ext)).unlink()
        if data:
            (folder / ("logo." + logo_type)).write_bytes(data)
        self._audit("homepage design %s saved" % name)
        return {"ok": True, "message": "Aussehen gespeichert."}

    def homepage_preview(self, settings: Any = None) -> Dict[str, Any]:
        conf = homepage.clean(settings) if isinstance(settings, dict) else homepage.settings(self.base)
        with self._db() as db:
            return {"ok": True, "html": homepage.render(self.base, self._config(), db, conf, inline=True)}

    def read(self, name: str, args: Dict[str, Any]) -> Any:
        if name not in self.READS:
            raise ValueError("Unbekannte Abfrage")
        return getattr(self, name)(**args)

    def write(self, name: str, args: Dict[str, Any]) -> Any:
        if name not in self.WRITES:
            raise ValueError("Unbekannte Aktion")
        return getattr(self, name)(**args)

    # -- Info-Texte beim Login (siehe infotexts.py)
    def infotexts(self) -> Dict[str, Any]:
        from . import infotexts
        screens = self._menus().screens()
        return {"items": infotexts.load(self.base), "files": sorted({s["name"] for s in screens["screens"]} | set(screens["builtin"]))}

    def infotexts_save(self, items: Any = None) -> Dict[str, Any]:
        from . import infotexts
        from .gui import atomic_write
        clean = infotexts.clean(items)
        atomic_write(infotexts.path_of(self.base), json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
        self._audit("saved info texts (%d)" % len(clean))
        return {"ok": True, "items": clean, "message": "Gespeichert. Gilt ab dem nächsten Login."}

    def infotexts_preview(self, text: Any = "", art: str = "") -> Dict[str, Any]:
        from . import infotexts
        if art:
            if not infotexts.ART_RE.match(str(art)):
                raise ValueError("Diese Anzeigedatei ist nicht erlaubt.")
            theme = self._menus()._effective()
            path = next((d / "screens" / art for d in theme.dirs if (d / "screens" / art).is_file()), None)
            if path is None:
                raise ValueError("Die Datei gibt es nicht.")
            from .theme import read_art
            return self._texts().screen_preview(read_art(path.read_bytes()) + "\n" + str(text)[:infotexts.MAX_TEXT])
        return self._texts().screen_preview(str(text)[:infotexts.MAX_TEXT])

    # -- Eigenes Netz: Anträge, Aufnahme, Nodelist (siehe netadmin.py)
    def netadmin(self) -> Dict[str, Any]:
        from . import netadmin
        data = netadmin.raw_config(self.base)
        nets = [{"name": n["name"], "title": n["title"], "address": n["address"], "open": n["open"],
                 "host": str(n["entry"].get("public_host", "")), "echoes": len(n["entry"].get("areas", {})),
                 "members": len(n["entry"].get("links", []))} for n in netadmin.networks(data)]
        with self._db() as db:
            return {"networks": nets, "applications": db.applications()}

    def _net_save(self, data: Dict[str, Any]) -> None:
        from .gui import atomic_write, validate_ftn
        atomic_write(self.base / "config" / "ftn.json", validate_ftn(json.dumps(data)))

    def netadmin_settings(self, network: str = "", open: Any = False, host: str = "") -> Dict[str, Any]:
        from . import netadmin
        data = netadmin.raw_config(self.base)
        entry = netadmin.network(data, network)["entry"]
        host = str(host).strip()
        if host and not netadmin.HOST_RE.match(host):
            raise ValueError("Rechnername: nur Buchstaben, Ziffern, Punkt und Bindestrich.")
        entry["join_open"], entry["public_host"] = bool(open), host
        self._net_save(data)
        self._audit("netadmin settings %s: open=%s" % (network or "main", bool(open)))
        return {"ok": True, "message": "Gespeichert."}

    def _application(self, db, app_id: Any) -> Dict[str, Any]:
        app = next((a for a in db.applications() if a["id"] == int(app_id)), None)
        if app is None or app["status"] != "open":
            raise ValueError("Diesen offenen Antrag gibt es nicht.")
        return app

    def netadmin_accept(self, id: int = 0) -> Dict[str, Any]:
        from . import netadmin
        sysop = self._config().sysop_name
        with self._db() as db:
            app = self._application(db, id)
            data = netadmin.raw_config(self.base)
            link = netadmin.add_member(data, app["network"], app["bbs_name"], app["host"])
            text = netadmin.infopack(data, app["network"], link, sysop)
            self._net_save(data)
            db.set_application(app["id"], "ok", link["address"])
            boss = db.get_user_by_handle(sysop)
            db.send_mail((boss or {"id": app["user_id"]})["id"], app["user_id"], "Netz-Aufnahme %s" % link["address"], text)
        self._audit("netadmin accept %s as %s" % (app["bbs_name"][:40], link["address"]))
        return {"ok": True, "infopack": text, "message": "Aufgenommen als %s. Das Infopaket ging als private Nachricht an %s. "
                "Zum Übernehmen die BBS neu starten." % (link["address"], app["handle"])}

    def netadmin_reject(self, id: int = 0, reason: str = "") -> Dict[str, Any]:
        sysop = self._config().sysop_name
        with self._db() as db:
            app = self._application(db, id)
            db.set_application(app["id"], "no")
            boss = db.get_user_by_handle(sysop)
            db.send_mail((boss or {"id": app["user_id"]})["id"], app["user_id"], "Netz-Antrag abgelehnt",
                         "Dein Antrag für „%s“ wurde nicht angenommen. %s" % (app["bbs_name"], str(reason)[:500]))
        self._audit("netadmin reject %s" % app["bbs_name"][:40])
        return {"ok": True, "message": "Abgelehnt."}

    def netadmin_nodelist(self, network: str = "") -> Dict[str, Any]:
        from . import netadmin
        data = netadmin.raw_config(self.base)
        with self._db() as db:
            details = {a["address"]: {"bbs_name": a["bbs_name"], "location": a["location"],
                                      "sysop": a["real_name"] or a["handle"] or ""}
                       for a in db.applications() if a["status"] == "ok" and a["network"] == network}
        text = netadmin.nodelist(data, network, self._config().sysop_name, details)
        folder = self.base / "data" / "netz"
        folder.mkdir(parents=True, exist_ok=True)
        name = "%s.%03d" % (network or "nodelist", time.localtime().tm_yday)
        (folder / name).write_bytes(text.encode("latin-1", "replace"))
        return {"ok": True, "text": text, "file": "data/netz/" + name, "message": "Nodelist erzeugt: data/netz/" + name}

    # -- AreaFix-Anfrage an einen Uplink
    def area_choices(self) -> Dict[str, List[Dict[str, str]]]:
        """Bretter und Dateibereiche zum Ankreuzen (Einstellungen der Dateimeldung), nach Ordnern geordnet."""
        out: Dict[str, List[Dict[str, str]]] = {}
        with self._db() as db:
            for key, table, kind in (("filenews_boards", "msg_areas", "m"), ("filenews_areas", "file_areas", "f"), ("ad_boards", "msg_areas", "m"), ("ad_art_boards", "msg_areas", "m")):
                folders = {f["id"]: f["name"] for f in db.list_folders(kind)}
                echo = "a.echotag" if kind == "m" else "''"
                rows = db.conn.execute("SELECT a.tag, a.name, a.folder_id, %s AS echotag FROM %s a" % (echo, table)).fetchall()
                items = [{"value": r["tag"], "label": r["name"], "echo": r["echotag"] or "",
                          "folder": folders.get(r["folder_id"], "")} for r in rows]
                out[key] = sorted(items, key=lambda x: (x["folder"].lower(), x["label"].lower()))
        from . import advert
        out["ad_art"] = [{"value": n, "label": n} for n in advert.pictures(self.base)]
        return out

    def areafix(self, address: str = "", add: Any = None, remove: Any = None, query: str = "", robot: str = "AreaFix",
                rescan_days: int = 0, resend: str = "") -> Dict[str, Any]:
        """Netmail an „AreaFix“ (oder „FileFix“ für Dateibereiche) der Gegenstelle in den Ausgang legen: Passwort im Betreff, Befehle im Text."""
        if robot not in ("AreaFix", "FileFix"):
            raise ValueError("Unbekannter Dienst")
        from .ftn import Addr, FtnConfig
        main = FtnConfig.load(self.base / "config" / "ftn.json")
        want = Addr.parse(address)
        link = next((l for c in [main] + main.networks for l in c.links if l.address == want), None)
        if link is None:
            raise ValueError("Diese Gegenstelle ist nicht gespeichert oder nicht aktiv.")
        if not link.netmail:
            raise ValueError("Für „%s“ zuerst „Netmail über diesen Link“ einschalten und speichern." % link.name)
        if not link.uplink_password:
            raise ValueError("Für „%s“ fehlt das AreaFix-Passwort." % link.name)
        lines = []
        for sign, tags in (("+", add), ("-", remove)):
            for tag in tags or []:
                tag = str(tag).strip().upper()
                if not re.match(r"^[^\s]{1,60}$", tag):
                    raise ValueError("Ungültiger Echoname")
                lines.append(sign + tag)
        if query:
            allowed = ("list", "query", "help", "linked", "unlinked", "all", "-all")
            if robot == "FileFix":
                allowed += ("pause", "resume")                       # htick
            if query not in allowed:
                raise ValueError("Unbekannte Anfrage")
            lines.append("%" + query.upper())
        if resend:
            name = str(resend).strip()
            if robot != "FileFix" or not re.match(r"^[^\s/\\%]{1,80}$", name):
                raise ValueError("Ungültiger Dateiname")
            lines.append("%RESEND " + name)
        if rescan_days:
            if robot == "FileFix":                               # Mystic und htick kennen %RESCAN bei Dateien nicht
                raise ValueError("Rückblick gibt es nur für Bretter.")
            if not 1 <= int(rescan_days) <= 365:
                raise ValueError("Rückblick: 1 bis 365 Tage")
            lines.append("%%RESCAN D=%d" % int(rescan_days))            # Mystic-Schreibweise: alle Nachrichten der letzten n Tage
        if not lines:
            raise ValueError("Nichts zu bestellen.")
        with self._db() as db:
            user = db.get_user_by_handle(self._config().sysop_name)
            if user is None:
                raise ValueError("Das Sysop-Konto wurde nicht gefunden.")
            db.add_netmail_out(user["id"], robot, str(link.address), link.uplink_password[:71], "\n".join(lines))
        self._audit("%s request to %s: %s" % (robot.lower(), link.address, " ".join(lines)))
        return {"ok": True, "message": "Anfrage an %s liegt im Ausgang und geht beim nächsten Abruf raus." % link.name}

    # -- FidoNet: Gegenstelle jetzt anrufen (der Anruf kommt aus der laufenden BBS, siehe control.py)
    def poll_state(self) -> Dict[str, Any]:
        from . import control
        return {"running": control.read_online(self.base)["running"], "links": control.read_polls(self.base)}

    # -- Ereignisse: letzter Lauf und „Jetzt ausführen“
    def event_state(self) -> Dict[str, Any]:
        from . import control, events
        return {"running": control.read_online(self.base)["running"], "state": events.read_state(self.base), "actions": events.ACTIONS,
                "help": events.ACTION_HELP, "signals": events.SIGNALS, "next": events.read_next(self.base), "now": int(__import__("time").time())}

    def event_run(self, name: str = "") -> Dict[str, Any]:
        from . import control
        message = control.request_event(self.base, name)
        self._audit("event run requested: %s" % name[:60])
        return {"ok": True, "message": message}

    def held_state(self) -> Dict[str, Any]:
        from . import control
        info = control.read_held(self.base)
        if info["dropped"]:                                  # nur zeigen, wofür es noch kein Brett gibt
            try:
                with self._db() as db:
                    have = {str(r[0]).upper() for r in db.conn.execute("SELECT echotag FROM msg_areas WHERE echotag IS NOT NULL")}
                info["dropped"] = {t: n for t, n in info["dropped"].items() if t.upper() not in have}
                info["dropped_total"] = sum(info["dropped"].values())
            except ValueError:                               # noch keine Datenbank
                pass
        return info

    def hub_list(self, address: str = "", robot: str = "AreaFix") -> Dict[str, Any]:
        """Was der Hub anbietet, soweit die BBS es aus seiner Antwort auf %LIST (und aus TIC-Dateien) kennt."""
        import json
        from .ftn import Addr, FtnConfig
        main = FtnConfig.load(self.base / "config" / "ftn.json")
        want = Addr.parse(address)
        root = self.base / "data" / "ftn"
        for cfg in [main] + main.networks:
            if any(l.address == want for l in cfg.links):
                if cfg is not main:
                    root = root / "nets" / cfg.name
                net = cfg
                break
        else:
            return {"items": []}                                  # noch nicht gespeichert
        kind = "f" if robot == "FileFix" else "m"
        try:
            auto = json.loads((root / "auto_areas.json").read_text(encoding="utf-8"))
            descs = auto["desc"][kind]
            done, ordered = self._hub_state(net, str(want), robot, auto)
            return {"items": [{"tag": t, "desc": str(d),
                               "state": "done" if t.upper() in done and ordered.get(t.upper(), "+") == "+" else
                                        "ordered" if ordered.get(t.upper()) == "+" else ""}
                              for t, d in sorted(descs.items())]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"items": []}

    def _hub_state(self, net, address: str, robot: str, auto: Dict[str, Any]):
        """(schon eingerichtete Tags, {Tag: "+"/"-"} laut den eigenen Bestellungen an diese Gegenstelle)."""
        files = robot == "FileFix"
        done = {str(t).upper() for t in (net.tic_areas if files else net.areas)}
        done |= {str(t).upper() for t in (auto.get("files" if files else "areas") or {})}
        linked = (auto.get("linked") or {}).get("f" if files else "m") or []       # Stern in der Liste des Hubs
        ordered: Dict[str, str] = {str(t).upper(): "+" for t in linked}
        try:
            with self._db() as db:
                if not files:
                    done |= {str(r[0]).upper() for r in db.conn.execute("SELECT echotag FROM msg_areas WHERE echotag IS NOT NULL")}
                for r in db.conn.execute("SELECT body FROM netmail_out WHERE to_name=? AND to_addr=? ORDER BY id", (robot, address)):
                    for line in str(r[0]).split("\n"):
                        if line[:1] in ("+", "-"):
                            ordered[line[1:].strip().upper()] = line[0]
        except ValueError:                                        # noch keine Datenbank
            pass
        return done, ordered

    def poll_log(self, address: str = "") -> Dict[str, Any]:
        """Die Zeilen des letzten Anrufs bei dieser Gegenstelle aus fidopoll.log (siehe pollog.py)."""
        from . import pollog
        from .ftn import Addr
        if address:
            try:
                address = str(Addr.parse(address))
            except ValueError:
                raise ValueError("Ungültige Adresse.")
        return {"lines": pollog.tail(self.base, address)}

    def poll_now(self, address: str = "") -> Dict[str, Any]:
        from . import control
        from .ftn import Addr, FtnConfig
        main = FtnConfig.load(self.base / "config" / "ftn.json")
        if not main.any_enabled():
            raise ValueError("Kein Netz ist eingeschaltet. Einschalten, speichern und die BBS neu starten.")
        want = Addr.parse(address)
        link = next((l for c in [main] + main.networks for l in c.links if l.address == want), None)
        if link is None:
            raise ValueError("Diese Gegenstelle ist nicht gespeichert oder auf „nicht aktiv“ gestellt. Erst „Prüfen & Speichern“.")
        if not (link.host or link.use_nodelist):
            raise ValueError("Für „%s“ ist kein Rechner (Host) eingetragen, die BBS kann sie nicht anrufen." % link.name)
        message = control.request_poll(self.base, link.address)
        self._audit("poll requested for %s" % link.address)
        return {"ok": True, "message": message}

    # -- DOS-Doors einrichten
    def door_install(self, source: str = "", name: str = "", key: str = "") -> Dict[str, Any]:
        from . import door_install
        result = door_install.install(self.base, str(source), str(name), str(key))
        self._audit("door installed: %s -> %s" % (str(name)[:40], result["dir"]))
        text = "Eingerichtet. Startbefehl: %s." % result["start"]
        if result["setup"]:
            text += " Das Spiel hat ein Einrichtungsprogramm (%s): bitte einmal ausführen." % result["setup"]
        return {"ok": True, "message": text, **result}

    def _file_storage(self):
        from .storage import Storage
        cfg = self._config()
        return Storage(self.base, None, cfg.file_roots, cfg.files_dir)

    # --- CD-Laufwerk -------------------------------------------------------------------------------------------
    def cds(self) -> Dict[str, Any]:
        from . import cdrom
        drive = cdrom.drive_dir(self.base)
        drive.mkdir(parents=True, exist_ok=True)
        inserted = cdrom.discs(self.base)
        used = {str(Path(d["source"])) for d in inserted.values()}
        shelf = [str(p) for p in sorted(drive.iterdir(), key=lambda p: p.name.lower())
                 if not p.name.startswith(".") and not p.is_symlink() and (p.is_dir() or p.suffix.lower() == ".iso")]
        return {"ok": True, "drive": str(drive), "shelf": [p for p in shelf if p not in used],
                "discs": [dict(d, id=k, missing=not Path(d["source"]).exists()) for k, d in inserted.items()]}

    def cd_preview(self, source: str = "") -> Dict[str, Any]:
        from . import cdrom
        try:
            return {"ok": True, **cdrom.preview(self._file_storage(), str(source))}
        except OSError as exc:
            raise ValueError("Nicht lesbar: %s" % exc)

    def cd_insert(self, source: str = "", title: str = "", read_level: Any = 0, download_level: Any = 10) -> Dict[str, Any]:
        from . import cdrom
        from .db import Database
        from .storage import Storage
        cfg = self._config()
        read_level, download_level = _int(read_level, "Sichtstufe", 0, 255), _int(download_level, "Download-Stufe", 0, 255)
        db = Database(self.base / "data" / "bbs.db")
        try:
            sysop = db.conn.execute("SELECT id FROM users ORDER BY level DESC, id LIMIT 1").fetchone()
            if not sysop:
                raise ValueError("Es gibt noch keinen Benutzer.")
            storage = Storage(self.base, db, cfg.file_roots, cfg.files_dir)
            return {"ok": True, **cdrom.insert(db, storage, cfg, sysop["id"], str(source), _text(title, "Titel", 26),
                                              read_level, download_level)}
        except OSError as exc:
            raise ValueError("Nicht lesbar: %s" % exc)
        finally:
            db.close()

    def cd_describe(self, id: Any = None) -> Dict[str, Any]:
        from . import cdrom
        from .db import Database
        from .storage import Storage
        cfg = self._config()
        db = Database(self.base / "data" / "bbs.db")
        try:
            storage = Storage(self.base, db, cfg.file_roots, cfg.files_dir)
            return {"ok": True, **cdrom.redescribe(db, storage, cfg, str(_int(id, "CD", 1, 10**9)))}
        except OSError as exc:
            raise ValueError("Nicht lesbar: %s" % exc)
        finally:
            db.close()

    def cd_eject(self, id: Any = None) -> Dict[str, Any]:
        from . import cdrom
        from .db import Database
        db = Database(self.base / "data" / "bbs.db")
        try:
            return {"ok": True, **cdrom.eject(db, self.base, str(_int(id, "CD", 1, 10**9)))}
        finally:
            db.close()

    def browse(self, path: str = "", mode: str = "dir", area: Any = False) -> Dict[str, Any]:
        from . import gui_browse
        out = {"ok": True, **gui_browse.browse(self.base, path, mode)}
        if area:                                       # Ordner für einen Dateibereich: ist er freigegeben?
            out["allowed"] = self._file_storage().allowed(Path(out["path"]))
        return out

    def allow_root(self, path: str = "") -> Dict[str, Any]:
        """Einen Ordner zu „Weitere erlaubte Ordner“ (file_roots) hinzufügen."""
        folder = Path(str(path))
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("Diesen Ordner gibt es nicht.")
        real = Path(os.path.realpath(str(folder)))
        inst = Path(os.path.realpath(str(self.base)))
        system = ("/etc", "/usr", "/bin", "/sbin", "/boot", "/dev", "/proc", "/sys", "/root", "/System", "/Library", "/private/etc")
        if real == inst or real in inst.parents or str(real) == real.anchor:
            raise ValueError("Dieser Ordner enthält die BBS selbst und ist zu weit gefasst. Bitte einen Unterordner wählen.")
        if any(str(real) == s or str(real).startswith(s + "/") for s in system) or any(p.startswith(".") for p in real.parts):
            raise ValueError("System- und versteckte Ordner werden nicht freigegeben.")
        cfg = self._config()
        if str(folder) not in cfg.file_roots:
            cfg.file_roots = list(cfg.file_roots) + [str(folder)]
            cfg.save(self.base / "config" / "bbs.json")
            self._audit("folder allowed for file areas: %s" % folder)
        return {"ok": True, "message": "Ordner freigegeben. Für die laufende BBS gilt das nach einem Neustart."}

    def make_dir(self, parent: str = "", name: str = "") -> Dict[str, Any]:
        from . import gui_browse
        path = gui_browse.make_dir(self.base, parent, name)
        self._audit("folder created: %s" % path)
        return {"ok": True, "message": "Ordner angelegt.", "path": path}

    def door_window(self, key: str = "", program: str = "") -> Dict[str, Any]:
        from . import door_install
        door_install.open_window(self.base, str(key), str(program))
        self._audit("door setup window: %s %s" % (str(key)[:2], str(program)[:20]))
        return {"ok": True, "message": "DOSBox-X läuft auf dem Bildschirm des BBS-Rechners. Nach dem Einrichten dort „exit“ eingeben."}

    # -- Benutzer
    @staticmethod
    def _user(db: Database, uid: Any) -> Dict[str, Any]:
        if isinstance(uid, bool) or not isinstance(uid, int):
            raise ValueError("Benutzer-Nummer fehlt")
        u = db.get_user(uid)
        if not u or u["system"] or u["pw_hash"] == "!":          # '!' = gelöschtes (anonymisiertes) Konto
            raise ValueError("Benutzer nicht gefunden")
        return u

    @staticmethod
    def _last_sysop(db: Database, uid: int) -> bool:
        """True, wenn es außer diesem Konto keinen aktiven Sysop (Stufe 200+, nicht gesperrt) gibt."""
        n = db.conn.execute("SELECT COUNT(*) FROM users WHERE system=0 AND locked=0 AND level>=200 AND id!=?",
                            (uid,)).fetchone()[0]
        return n == 0

    def users(self, q: str = "", limit: int = 500) -> Dict[str, Any]:
        q = str(q or "").strip().lower()[:60]
        with self._db() as db:
            rows = [u for u in db.list_users() if u["pw_hash"] != "!"]
            if q:
                rows = [u for u in rows if q in u["handle"].lower() or q in (u["real_name"] or "").lower()
                        or q in (u["email"] or "").lower() or q in (u["location"] or "").lower()]
            total = len(rows)
            out = [{"id": u["id"], "handle": u["handle"], "level": u["level"], "locked": bool(u["locked"]),
                    "last_login": u["last_login"], "call_count": u["call_count"], "location": u["location"],
                    "created": u["created"]} for u in rows[:max(1, min(int(limit), 2000))]]
            return {"users": out, "total": total, "all": sum(1 for u in db.list_users() if u["pw_hash"] != "!")}

    def user(self, id: int) -> Dict[str, Any]:
        cfg = self._config()
        with self._db() as db:
            u = self._user(db, int(id))
            return {"id": u["id"], "handle": u["handle"], "real_name": u["real_name"], "email": u["email"],
                    "location": u["location"], "level": u["level"], "lang": u["lang"], "locked": bool(u["locked"]),
                    "created": u["created"], "last_login": u["last_login"], "call_count": u["call_count"],
                    "time_limit": u["time_limit"], "dl_limit_mb": u["dl_limit_mb"],
                    "ratio_factor": u["ratio_factor"], "ratio_free": bool(u["ratio_free"]),
                    "expires": u["expires"], "expire_to": u["expire_to"], "bank_minutes": u["bank_minutes"],
                    "address": u["address"], "phone": u["phone"], "birthdate": u["birthdate"], "gender": u["gender"],
                    "note": u["note"], "invisible": bool(u["invisible"]),
                    "zipcode": u["zipcode"], "mobile": u["mobile"], "user_note": u["user_note"], "date_format": u["date_format"],
                    "editor_mode": u["editor_mode"], "msg_index": u["msg_index"], "points": u["points"], "email_verified": bool(u["email_verified"]), "start_menu": u["start_menu"], "failed_logins": u["failed_logins"],
                    "screen_width": u["screen_width"], "screen_height": u["screen_height"], "protocol": u["protocol"], "menu_mode": u["menu_mode"],
                    "balance_mb": round((cfg.ratio_start_mb * MB + u["credits"]) / MB, 1),
                    "up_mb": round(u["up_bytes"] / MB, 1), "dl_mb": round(u["dl_total"] / MB, 1),
                    "up_files": u["up_files"], "dl_files": u["dl_files"],
                    "groups": [g["id"] for g in db.user_groups(u["id"])]}

    def user_create(self, handle: str, password: str, level: Any = None, real_name: str = "", email: str = "") -> Dict[str, Any]:
        cfg = self._config()
        handle = _text(handle, "Name", 20, True)
        if not HANDLE_RE.match(handle) or handle.lower() in RESERVED:
            raise ValueError("Name: 3 bis 20 Zeichen aus Buchstaben, Ziffern, Leerzeichen, _ und -; nicht reserviert")
        if not isinstance(password, str) or len(password) < cfg.min_password:
            raise ValueError("Passwort: mindestens %d Zeichen" % cfg.min_password)
        lvl = _int(level if level not in (None, "") else cfg.new_user_level, "Stufe", 0, 255)
        real_name, email = _text(real_name, "Echter Name", 60), _text(email, "E-Mail", 100)
        with self._db() as db:
            if db.get_user_by_handle(handle):
                raise ValueError("Diesen Namen gibt es schon.")
            uid = db.create_user(handle, auth.hash_password(password), real_name=real_name, email=email,
                                 level=lvl, lang=cfg.default_lang)
            db.join_groups(uid, cfg.new_user_groups)
        self._audit("created user %s (level %d)" % (handle, lvl))
        return {"id": uid, "message": "Benutzer %s angelegt." % handle}

    def user_update(self, id: int, **f: Any) -> Dict[str, Any]:
        known = {"level", "locked", "real_name", "email", "location", "lang", "time_limit", "dl_limit_mb",
                 "ratio_factor", "ratio_free", "expires", "expire_to", "bank_minutes", "address", "phone", "birthdate", "gender", "note",
                 "invisible", "start_menu", "screen_width", "screen_height", "protocol", "menu_mode", "email_verified",
                 "zipcode", "mobile", "user_note", "date_format", "editor_mode", "msg_index", "points"}
        if set(f) - known:
            raise ValueError("Unbekannte Felder: %s" % ", ".join(sorted(set(f) - known)))
        cfg = self._config()
        with self._db() as db:
            u = self._user(db, id)
            new: Dict[str, Any] = {}
            if "level" in f:
                new["level"] = _int(f["level"], "Stufe", 0, 255)
            if "locked" in f:
                new["locked"] = _bool(f["locked"], "Gesperrt")
            for k in ("real_name", "email", "location"):
                if k in f:
                    new[k] = _text(f[k], k, TEXT_MAX[k])
            for k, label in (("address", "Adresse"), ("phone", "Telefon"), ("birthdate", "Geburtsdatum"), ("gender", "Geschlecht"),
                             ("zipcode", "Postleitzahl"), ("mobile", "Mobiltelefon"), ("user_note", "Über sich")):
                if k in f:
                    raw = _text(f[k], label, 60)
                    value, err = profile.normalize(k, raw)
                    if err or (raw and not value):
                        raise ValueError("%s: ungültige Angabe" % label)
                    new[k] = value
            if "start_menu" in f:
                new["start_menu"] = _text(f["start_menu"], "Start-Menü", 30)
                if new["start_menu"] and not re.fullmatch(r"[A-Za-z0-9_]{1,30}", new["start_menu"]):
                    raise ValueError("Start-Menü: nur Buchstaben, Ziffern und _")
            for k, label in (("screen_width", "Bildschirmbreite"), ("screen_height", "Bildschirmhöhe")):
                if k in f:
                    new[k] = _int(f[k], label, 0, 200, none_ok=True) or 0
            if "screen_width" in new or "screen_height" in new:
                w, h = new.get("screen_width", u["screen_width"]), new.get("screen_height", u["screen_height"])
                if not profile.valid_size(w, h):
                    raise ValueError("Bildschirmgröße: Breite 40-200, Höhe 10-100, jeweils 0 = automatisch")
            if "protocol" in f:
                if f["protocol"] not in profile.PROTOCOLS:
                    raise ValueError("Protokoll: unbekannter Wert")
                new["protocol"] = f["protocol"]
            if "menu_mode" in f:
                if f["menu_mode"] not in profile.MENU_MODES:
                    raise ValueError("Menü-Bedienung: unbekannter Wert")
                new["menu_mode"] = f["menu_mode"]
            for k, allowed_values in (("date_format", profile.DATE_FORMATS), ("editor_mode", profile.EDITOR_MODES),
                                      ("msg_index", profile.INDEX_MODES)):
                if k in f:
                    if f[k] not in allowed_values:
                        raise ValueError("%s: unbekannter Wert" % k)
                    new[k] = f[k]
            if "points" in f:
                new["points"] = _int(f["points"], "Punkte", 0, 100_000_000)
            if "note" in f:
                new["note"] = _text(f["note"], "Notiz", 200)
            if "invisible" in f:
                new["invisible"] = _bool(f["invisible"], "Unsichtbar")
            if "email_verified" in f:
                new["email_verified"] = _bool(f["email_verified"], "E-Mail bestätigt")
                if new["email_verified"]:
                    db.clear_verify_code(u["id"])             # ein offener Code ist dann überflüssig
            if "lang" in f:
                from .gui import available_languages
                if f["lang"] not in available_languages(self.base):
                    raise ValueError("Diese Sprache gibt es nicht.")
                new["lang"] = f["lang"]
            if "time_limit" in f:
                new["time_limit"] = _int(f["time_limit"], "Minuten pro Tag", 0, 1440, none_ok=True)
            if "dl_limit_mb" in f:
                new["dl_limit_mb"] = _int(f["dl_limit_mb"], "Download-MB pro Tag", 0, 10_000_000, none_ok=True)
            if "ratio_factor" in f:
                new["ratio_factor"] = _int(f["ratio_factor"], "Ratio-Faktor", 0, 100, none_ok=True)
            if "ratio_free" in f:
                new["ratio_free"] = _bool(f["ratio_free"], "Ratio befreit")
            if "expires" in f:
                new["expires"] = _date(f["expires"], "Ablaufdatum")
            if "expire_to" in f:
                new["expire_to"] = _int(f["expire_to"], "Stufe nach Ablauf", 0, 199)
            if "bank_minutes" in f:
                new["bank_minutes"] = _int(f["bank_minutes"], "Time-Bank-Guthaben", 0, max(cfg.timebank_max_minutes, 0))
            level, locked = new.get("level", u["level"]), new.get("locked", u["locked"])
            if (level < 200 or locked) and u["level"] >= 200 and not u["locked"] and self._last_sysop(db, u["id"]):
                raise ValueError("Das ist der letzte aktive Sysop. Er kann nicht gesperrt oder herabgestuft werden.")
            if not new:
                return {"message": "Nichts geändert."}
            db.update_user(u["id"], **new)
        for k, v in new.items():
            if k in ("level", "locked", "time_limit", "dl_limit_mb", "ratio_factor", "ratio_free", "expires", "expire_to", "bank_minutes", "address", "phone", "birthdate", "gender",
                     "note", "invisible", "start_menu", "screen_width", "screen_height", "protocol", "menu_mode", "email_verified") and v != u[k]:
                self._audit("set %s of %s to %s" % (k, u["handle"], "default" if v is None else v))
        if new.get("locked") and not u["locked"]:
            return {"message": "Gespeichert." + KICK_HINT}
        return {"message": "Gespeichert."}

    def user_password(self, id: int, password: str) -> Dict[str, Any]:
        cfg = self._config()
        if not isinstance(password, str) or len(password) < cfg.min_password:
            raise ValueError("Passwort: mindestens %d Zeichen" % cfg.min_password)
        with self._db() as db:
            u = self._user(db, id)
            db.set_password(u["id"], auth.hash_password(password), forced=True)
        self._audit("reset password of %s" % u["handle"])
        return {"message": "Passwort gesetzt."}

    def user_groups(self, id: int, group_ids: List[int]) -> Dict[str, Any]:
        want = set(_ids(group_ids, "Gruppen"))
        with self._db() as db:
            u = self._user(db, id)
            known = {g["id"]: g for g in db.list_groups()}
            if want - set(known):
                raise ValueError("Unbekannte Gruppe")
            have = {g["id"] for g in db.user_groups(u["id"])}
            for gid in want - have:
                db.add_to_group(u["id"], gid)
                self._audit("added %s to group %s" % (u["handle"], known[gid]["name"]))
            for gid in have - want:
                db.remove_from_group(u["id"], gid)
                self._audit("removed %s from group %s" % (u["handle"], known[gid]["name"]))
        return {"message": "Gruppen gespeichert."}

    def user_credits(self, id: int, delta_mb: Any) -> Dict[str, Any]:
        n = _int(delta_mb, "Guthaben (MB)", -999999, 999999)
        if not n:
            raise ValueError("Guthaben: Wert ungleich 0 erwartet")
        with self._db() as db:
            u = self._user(db, id)
            db.add_credits(u["id"], n * MB)
        self._audit("changed credits of %s by %d MB" % (u["handle"], n))
        return {"message": "Guthaben um %d MB geändert." % n}

    def user_delete(self, id: int) -> Dict[str, Any]:
        with self._db() as db:
            u = self._user(db, id)
            if u["level"] >= 200 and not u["locked"] and self._last_sysop(db, u["id"]):
                raise ValueError("Das ist der letzte aktive Sysop und kann nicht gelöscht werden.")
            db.anonymize_user(u["id"])
        self._audit("deleted (anonymized) %s" % u["handle"])
        return {"message": "Konto gelöscht (Beiträge bleiben anonym erhalten)." + KICK_HINT}

    # -- Gruppen
    def groups(self) -> Dict[str, Any]:
        with self._db() as db:
            groups = db.list_groups()
            for g in groups:
                g["member_ids"] = [m["id"] for m in db.group_members(g["id"])]
                g["ratio_free"] = bool(g["ratio_free"])
            users = [{"id": u["id"], "handle": u["handle"]} for u in db.list_users() if u["pw_hash"] != "!"]
            return {"groups": groups, "users": users}

    def group_save(self, id: Any = None, **f: Any) -> Dict[str, Any]:
        name = _text(f.get("name", ""), "Name", 24, True)
        if not GROUP_RE.match(name):
            raise ValueError("Name: 2 bis 24 Zeichen aus Buchstaben, Ziffern und _ (so lässt er sich in Zugriffs-Ausdrücken nutzen)")
        vals = {"description": _text(f.get("description", ""), "Beschreibung", 100),
                "ratio_factor": _int(f.get("ratio_factor"), "Ratio-Faktor", 0, 100, none_ok=True),
                "ratio_free": _bool(f.get("ratio_free", False), "Ratio befreit"),
                "extra_minutes": _int(f.get("extra_minutes", 0), "Zusatzminuten", 0, 1440),
                "extra_dl_mb": _int(f.get("extra_dl_mb", 0), "Zusatz-Download-MB", 0, 10_000_000)}
        with self._db() as db:
            other = db.group_by_name(name)
            if id is None:
                if other:
                    raise ValueError("Diese Gruppe gibt es schon.")
                gid = db.create_group(name, vals["description"])
            else:
                g = db.get_group(int(id))
                if not g:
                    raise ValueError("Gruppe nicht gefunden")
                if other and other["id"] != g["id"]:
                    raise ValueError("Diese Gruppe gibt es schon.")
                gid = g["id"]
            db.update_group(gid, name=name, **vals)
        self._audit("%s group %s" % ("created" if id is None else "changed", name))
        return {"id": gid, "message": "Gruppe gespeichert."}

    def group_delete(self, id: int) -> Dict[str, Any]:
        with self._db() as db:
            g = db.get_group(int(id))
            if not g:
                raise ValueError("Gruppe nicht gefunden")
            db.delete_group(g["id"])
        self._audit("deleted group %s" % g["name"])
        return {"message": "Gruppe gelöscht."}

    # -- Stufen (config/levels.json)
    def levels(self) -> Dict[str, Any]:
        from . import levels as lv
        cfg = self._config()
        path = self.base / "config" / "levels.json"
        rows, error = [], ""
        if path.exists():
            try:
                rows = lv.clean(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as exc:
                error = str(exc)
        return {"rows": rows, "error": error, "start_menu": cfg.start_menu,
                "defaults": {k: getattr(cfg, k, 0) for k in lv.NUMBERS}}

    def levels_save(self, rows: Any = None) -> Dict[str, Any]:
        from . import levels as lv
        rows = lv.clean(rows if rows is not None else [])
        path = self.base / "config" / "levels.json"
        if not rows:
            if path.exists():
                path.unlink()
            self._audit("levels cleared")
            return {"message": "Keine Stufen mehr: Es gelten wieder die allgemeinen Einstellungen."}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
        self._audit("levels saved (%d)" % len(rows))
        return {"message": "%d Stufe(n) gespeichert. Sie gelten sofort." % len(rows)}

    def group_members(self, id: int, user_ids: List[int]) -> Dict[str, Any]:
        want = set(_ids(user_ids, "Mitglieder"))
        with self._db() as db:
            g = db.get_group(int(id))
            if not g:
                raise ValueError("Gruppe nicht gefunden")
            valid = {u["id"] for u in db.list_users() if u["pw_hash"] != "!"}
            if want - valid:
                raise ValueError("Unbekannter Benutzer")
            have = {m["id"] for m in db.group_members(g["id"])}
            for uid in want - have:
                db.add_to_group(uid, g["id"])
            for uid in have - want:
                db.remove_from_group(uid, g["id"])
        self._audit("set members of group %s (%d)" % (g["name"], len(want)))
        return {"message": "Mitglieder gespeichert."}

    # -- Bereiche
    @staticmethod
    def _kind(kind: Any) -> str:
        if kind not in ("m", "f"):
            raise ValueError("Art muss m (Nachrichten) oder f (Dateien) sein")
        return kind

    def areas(self, kind: str) -> Dict[str, Any]:
        kind = self._kind(kind)
        with self._db() as db:
            rows = db.all_areas(kind)
            for a in rows:
                a["group_ids"] = [g["id"] for g in db.area_groups(kind, a["id"])]
                if kind == "f":
                    a["free_dl"] = bool(a["free_dl"])
                    a["dir"] = str(Storage(self.base, db, self._config().file_roots, self._config().files_dir).area_dir(a))
            folders = db.list_folders(kind)
            for f in folders:
                f["group_ids"] = [g["id"] for g in db.folder_groups(f["id"], kind)]
            return {"areas": rows, "folders": folders, "groups": [{"id": g["id"], "name": g["name"]} for g in db.list_groups()]}

    def area_save(self, kind: str, id: Any = None, **f: Any) -> Dict[str, Any]:
        kind = self._kind(kind)
        name = _text(f.get("name", ""), "Name", 30, True)
        desc = _text(f.get("description", ""), "Beschreibung", 60)
        if kind == "m":
            levels = {"read_level": _int(f.get("read_level", 0), "Lesestufe", 0, 255),
                      "write_level": _int(f.get("write_level", 10), "Schreibstufe", 0, 255)}
            exprs = {"acs": f.get("acs", ""), "post_acs": f.get("post_acs", "")}
            levels["max_messages"] = _int(f.get("max_messages", 0), "Höchstzahl Nachrichten", 0, 1_000_000)
            levels["max_age_days"] = _int(f.get("max_age_days", 0), "Höchstalter in Tagen", 0, 36500)
        else:
            levels = {"read_level": _int(f.get("read_level", 0), "Sichtstufe", 0, 255),
                      "download_level": _int(f.get("download_level", 10), "Download-Stufe", 0, 255),
                      "upload_level": _int(f.get("upload_level", 10), "Upload-Stufe", 0, 255),
                      "free_dl": _bool(f.get("free_dl", False), "Gratis-Downloads")}
            exprs = {"acs": f.get("acs", ""), "download_acs": f.get("download_acs", ""), "upload_acs": f.get("upload_acs", "")}
        for k, v in list(exprs.items()):
            v = _text(v, "Zugriffs-Ausdruck " + k, 200)
            err = acs.validate(v) if v else None
            if err:
                raise ValueError("Zugriffs-Ausdruck „%s“: %s (Position %d)" % (ACS_LABELS[k], err, err.pos + 1))
            exprs[k] = v
        group_ids = _ids(f.get("group_ids", []), "Gruppen")
        with self._db() as db:
            if group_ids and set(group_ids) - {g["id"] for g in db.list_groups()}:
                raise ValueError("Unbekannte Gruppe")
            folder_id = self._folder_ref(db, kind, f["folder_id"]) if "folder_id" in f else False
            if kind == "f" and "path" in f:                                          # vor dem Anlegen prüfen
                storage = Storage(self.base, db, self._config().file_roots, self._config().files_dir)
                levels["path"] = storage.check_area_path(_text(f["path"], "Ordner", 400), None if id is None else _int(id, "Bereich", 1, 2**31))
            if id is None:
                tag = _text(f.get("tag", ""), "Kürzel", 40, True).lower()
                if not TAG_RE.match(tag):
                    raise ValueError("Kürzel: 2 bis 40 Zeichen aus a-z, 0-9 und _")
                exists = db.area_tag_exists if kind == "m" else db.file_area_tag_exists
                if exists(tag):
                    raise ValueError("Dieses Kürzel gibt es schon.")
                aid = db.create_area(tag, name, desc) if kind == "m" else db.create_file_area(tag, name, desc)
            else:
                aid = _int(id, "Bereich", 1, 2**31)
                row = next((a for a in db.all_areas(kind) if a["id"] == aid), None)
                if not row:
                    raise ValueError("Bereich nicht gefunden")
                tag = row["tag"]
            db.update_area(kind, aid, name=name, description=desc, **levels, **exprs)
            db.set_area_groups(kind, aid, group_ids)
            if folder_id is not False:                                                   # nur wenn mitgeschickt
                current = db.conn.execute("SELECT folder_id FROM %s WHERE id=?" % db._AREA[kind][0], (aid,)).fetchone()[0]
                if id is None or current != folder_id:
                    db.move_area(kind, aid, folder_id)
        self._audit("%s %s area %s" % ("created" if id is None else "changed", "message" if kind == "m" else "file", tag))
        return {"id": aid, "message": "Bereich gespeichert."}

    @staticmethod
    def _folder_ref(db: Database, kind: str, value: Any) -> Optional[int]:
        """Ordner-Nummer prüfen; leer/None = oberste Ebene."""
        if value in (None, "", 0):
            return None
        n = _int(value, "Ordner", 1, 2**31)
        if not db.conn.execute("SELECT 1 FROM folders WHERE id=? AND kind=?", (n, kind)).fetchone():
            raise ValueError("Ordner nicht gefunden")
        return n

    def folder_save(self, kind: str, id: Any = None, **f: Any) -> Dict[str, Any]:
        kind = self._kind(kind)
        name = _text(f.get("name", ""), "Name", 30, True)
        desc = _text(f.get("description", ""), "Beschreibung", 60)
        level = _int(f.get("read_level", 0), "Sichtstufe", 0, 255)
        expr = _text(f.get("acs", ""), "Zugriffs-Ausdruck", 200)
        err = acs.validate(expr) if expr else None
        if err:
            raise ValueError("Zugriffs-Ausdruck: %s (Position %d)" % (err, err.pos + 1))
        group_ids = _ids(f.get("group_ids", []), "Gruppen")
        with self._db() as db:
            if group_ids and set(group_ids) - {g["id"] for g in db.list_groups()}:
                raise ValueError("Unbekannte Gruppe")
            parent = self._folder_ref(db, kind, f["parent_id"]) if "parent_id" in f else False
            if id is None:
                fid = db.create_folder(kind, parent or None, name, desc)
            else:
                fid = _int(id, "Ordner", 1, 2**31)
                row = db.conn.execute("SELECT * FROM folders WHERE id=? AND kind=?", (fid, kind)).fetchone()
                if not row:
                    raise ValueError("Ordner nicht gefunden")
                if parent is not False and parent != row["parent_id"]:
                    db.move_folder(kind, fid, parent)
            db.update_folder(fid, name=name, description=desc, read_level=level, acs=expr)
            db.set_folder_groups(fid, kind, group_ids)
        self._audit("%s %s folder %s" % ("created" if id is None else "changed", "message" if kind == "m" else "file", name))
        return {"id": fid, "message": "Ordner gespeichert."}

    def folder_delete(self, kind: str, id: int) -> Dict[str, Any]:
        kind = self._kind(kind)
        with self._db() as db:
            fid = _int(id, "Ordner", 1, 2**31)
            row = db.conn.execute("SELECT * FROM folders WHERE id=? AND kind=?", (fid, kind)).fetchone()
            if not row:
                raise ValueError("Ordner nicht gefunden")
            if not db.delete_folder(kind, fid):
                raise ValueError("Der Ordner ist nicht leer. Verschiebe oder lösche zuerst seine Bereiche und Unterordner.")
        self._audit("deleted %s folder %s" % ("message" if kind == "m" else "file", row["name"]))
        return {"message": "Ordner gelöscht."}

    def reorder(self, kind: str, what: str, id: int, delta: int) -> Dict[str, Any]:
        kind = self._kind(kind)
        if what not in ("folder", "area"):
            raise ValueError("what muss folder oder area sein")
        step = _int(delta, "Richtung", -1, 1)
        if not step:
            raise ValueError("Richtung: -1 oder 1")
        with self._db() as db:
            moved = db.reorder(kind, what, _int(id, "Nummer", 1, 2**31), step)
        if moved:
            self._audit("moved %s %s %s %d" % ("message" if kind == "m" else "file", what, id, step))
        return {"moved": moved}

    def arrange(self, kind: str, folders: Any = None, top: Any = None) -> Dict[str, Any]:
        """Organisierer: `folders` = [{"folder": Nummer|None, "items": [{"area": Nummer} | {"heading": Text}]}]."""
        kind = self._kind(kind)
        if not isinstance(folders, list):
            raise ValueError("Ungültige Eingabe.")
        layout = []
        for f in folders:
            if not isinstance(f, dict) or not isinstance(f.get("items"), list):
                raise ValueError("Ungültige Eingabe.")
            items: List[Any] = []
            for it in f["items"]:
                if isinstance(it, dict) and "heading" in it:
                    items.append(_text(it["heading"], "Trennzeile", 60))
                elif isinstance(it, dict):
                    items.append(_int(it.get("area"), "Bereich", 1, 2**31))
                else:
                    raise ValueError("Ungültige Eingabe.")
            folder = None if f.get("folder") is None else _int(f["folder"], "Ordner", 1, 2**31)
            layout.append((folder, items))
        order: List[Any] = []
        if top is not None:
            if not isinstance(top, list):
                raise ValueError("Ungültige Eingabe.")
            for it in top:
                if isinstance(it, dict) and "heading" in it:
                    order.append(_text(it["heading"], "Trennzeile", 60))
                elif isinstance(it, dict):
                    order.append(_int(it.get("folder"), "Ordner", 1, 2**31))
                else:
                    raise ValueError("Ungültige Eingabe.")
        with self._db() as db:
            count = db.arrange(kind, layout)
            if order:
                db.arrange_folders(kind, order)
        self._audit("arranged %d %s areas" % (count, "message" if kind == "m" else "file"))
        return {"message": "Anordnung gespeichert."}

    # -- Umfragen
    def polls(self) -> Dict[str, Any]:
        with self._db() as db:
            rows = db.list_polls(255, 0)
            for p in rows:
                p["options"] = db.poll_options(p["id"])
                p["closed"] = bool(p["closed"])
            return {"polls": rows, "max_open": extras.POLL_OPEN_MAX}

    def poll_create(self, question: Any, options: Any, min_level: Any = 0) -> Dict[str, Any]:
        question = _text(question, "Frage", extras.POLL_QUESTION_MAX, True)
        if not isinstance(options, list):
            raise ValueError("Antworten: Liste erwartet")
        opts = [_text(o, "Antwort", extras.POLL_OPTION_MAX) for o in options if not (isinstance(o, str) and not o.strip())]
        if not 2 <= len(opts) <= 10:
            raise ValueError("Eine Umfrage braucht 2 bis 10 Antworten.")
        level = _int(min_level, "Mindeststufe", 0, 255, none_ok=True) or 0
        with self._db() as db:
            if sum(1 for p in db.list_polls(255, 0) if not p["closed"]) >= extras.POLL_OPEN_MAX:
                raise ValueError("Es gibt schon %d offene Umfragen. Schließe erst eine." % extras.POLL_OPEN_MAX)
            pid = db.create_poll(question, opts, level)
        self._audit("created poll #%d: %s" % (pid, question))
        return {"id": pid, "message": "Umfrage angelegt."}

    def poll_close(self, id: int, closed: Any) -> Dict[str, Any]:
        closed = bool(_bool(closed, "Geschlossen"))
        with self._db() as db:
            if not db.get_poll(_int(id, "Umfrage", 1, 2**31)):
                raise ValueError("Umfrage nicht gefunden")
            db.set_poll_closed(id, closed)
        self._audit("%s poll #%d" % ("closed" if closed else "reopened", id))
        return {"message": "Umfrage geschlossen." if closed else "Umfrage wieder geöffnet."}

    def poll_delete(self, id: int) -> Dict[str, Any]:
        with self._db() as db:
            p = db.get_poll(_int(id, "Umfrage", 1, 2**31))
            if not p:
                raise ValueError("Umfrage nicht gefunden")
            db.delete_poll(p["id"])
        self._audit("deleted poll #%d: %s" % (p["id"], p["question"]))
        return {"message": "Umfrage samt Stimmen gelöscht."}

    # -- BBS-Liste
    def bbslist(self, status: str = "ok") -> Dict[str, Any]:
        if status not in ("ok", "pending"):
            raise ValueError("Unbekannter Status")
        with self._db() as db:
            return {"entries": db.list_bbs(status), "counts": {"ok": db.count_bbs("ok"), "pending": db.count_bbs("pending")}}

    def bbs_save(self, id: Any = None, **f: Any) -> Dict[str, Any]:
        host = _text(f.get("host", ""), "Adresse", 253, True).lower()
        if not extras.valid_host(host):
            raise ValueError("Adresse: kein gültiger Hostname und keine gültige IP-Adresse")
        vals = {"name": _text(f.get("name", ""), "Name", 40, True), "host": host,
                "port": _int(f.get("port", 23), "Port", 1, 65535, none_ok=True) or 23,
                "sysop": _text(f.get("sysop", ""), "Sysop", 30), "software": _text(f.get("software", ""), "Software", 30),
                "description": _text(f.get("description", ""), "Beschreibung", 70)}
        with self._db() as db:
            if id is None:
                if db.count_bbs() >= extras.BBS_MAX:
                    raise ValueError("Die Liste ist voll (%d Einträge)." % extras.BBS_MAX)
                new = db.add_bbs(vals["name"], host, vals["port"], vals["sysop"], vals["software"], vals["description"], None, "ok")
                if new is None:
                    raise ValueError("Diese Adresse steht schon in der Liste.")
            else:
                if not db.get_bbs(_int(id, "Eintrag", 1, 2**31)):
                    raise ValueError("Eintrag nicht gefunden")
                if not db.update_bbs(id, **vals):
                    raise ValueError("Diese Adresse steht schon in der Liste.")
        self._audit("%s BBS %s:%d" % ("added" if id is None else "changed", host, vals["port"]))
        return {"id": new if id is None else id, "message": "Eintrag gespeichert."}

    def bbs_status(self, id: int, status: str) -> Dict[str, Any]:
        if status not in ("ok", "pending"):
            raise ValueError("Unbekannter Status")
        with self._db() as db:
            b = db.get_bbs(_int(id, "Eintrag", 1, 2**31))
            if not b:
                raise ValueError("Eintrag nicht gefunden")
            db.set_bbs_status(b["id"], status)
        self._audit("%s BBS %s:%d" % ("approved" if status == "ok" else "unapproved", b["host"], b["port"]))
        return {"message": "Freigegeben." if status == "ok" else "Zurück auf „wartend“ gesetzt."}

    def bbs_delete(self, id: int) -> Dict[str, Any]:
        with self._db() as db:
            b = db.get_bbs(_int(id, "Eintrag", 1, 2**31))
            if not b:
                raise ValueError("Eintrag nicht gefunden")
            db.delete_bbs(b["id"])
        self._audit("deleted BBS %s:%d" % (b["host"], b["port"]))
        return {"message": "Eintrag gelöscht."}

    def mass_start(self, dry_run: Any = True) -> Dict[str, Any]:
        """Wie `mass_upload`, aber im Hintergrund: bei tausenden Dateien würde der Browser die Anfrage abbrechen.
        Stand und Ergebnis stehen in `progress` (Abfrage /api/progress)."""
        dry = bool(_bool(dry_run, "Probelauf"))
        if self.progress.get("running"):
            raise ValueError("Es wird schon eingelesen.")
        self.progress = {"running": True, "dry": dry, "done": 0, "total": 0, "file": ""}

        def job() -> None:
            try:
                self.progress = {"dry": dry, "result": self.mass_upload(dry_run)}
            except Exception as exc:                        # der Fehler muss in der Oberfläche ankommen
                log.exception("Einlesen fehlgeschlagen")
                self.progress = {"error": str(exc) or exc.__class__.__name__}

        threading.Thread(target=job, daemon=True).start()
        return {"started": True}

    def mass_upload(self, dry_run: Any = True) -> Dict[str, Any]:
        dry = _bool(dry_run, "Probelauf")
        cfg = self._config()
        with self._db() as db:
            sysop = next((u for u in db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
            if sysop is None:
                raise ValueError("Kein Sysop-Konto gefunden.")
            def step(done: int, total: int, name: str) -> None:
                self.progress = {"running": True, "dry": dry, "done": done, "total": total, "file": name}
            report = filetools.mass_upload(db, Storage(self.base, db, cfg.file_roots, cfg.files_dir), cfg, sysop["id"],
                                           dry_run=dry, progress=step,
                                           checked=self.__dict__.setdefault("checked_files", {}))
        ok = sum(1 for r in report if r["status"] == "ok")
        changed = sum(1 for r in report if r["status"] == "update")
        if not dry:
            self._audit("mass upload: %d added, %d updated, %d skipped" % (ok, changed, len(report) - ok - changed))
        return {"report": report, "ok": ok, "updated": changed,
                "message": "Probelauf fertig." if dry else "%d Datei(en) eingetragen, %d Beschreibung(en) geändert." % (ok, changed)}

    def area_delete(self, kind: str, id: int) -> Dict[str, Any]:
        kind = self._kind(kind)
        with self._db() as db:
            aid = _int(id, "Bereich", 1, 2**31)
            row = next((a for a in db.all_areas(kind) if a["id"] == aid), None)
            if not row:
                raise ValueError("Bereich nicht gefunden")
            if not db.delete_area(kind, aid):
                raise ValueError("Der Bereich ist nicht leer. Nur leere Bereiche lassen sich löschen.")
        self._audit("deleted %s area %s" % ("message" if kind == "m" else "file", row["tag"]))
        return {"message": "Bereich gelöscht."}
