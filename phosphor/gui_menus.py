"""Menü-Editor der Steuer-Oberfläche: eigene Menüs anlegen, eingebaute ändern, ANSI-Dateien verwalten.

Alles landet im Instanz-Ordner `themes/<theme>/` (`menus.json`, `lang/*.json`, `screens/*.ans`). Das eingebaute Theme bleibt
unangetastet; ein Menü im Instanz-Ordner ersetzt das gleichnamige eingebaute komplett, „Zurücksetzen“ löscht die Änderung.
Jede Änderung wird mit dem Menü-Prüfer der BBS (`check_menus`) abgesichert: sie wird nur gespeichert, wenn sie keine neuen
Probleme einführt.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
from pathlib import Path
from typing import Tuple, Any, Callable, Dict, List, Optional

from .config import Config
from . import ansiart, pluginpkg
from .theme import SCREEN_NAME, Theme, read_art

MENU_ID = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
SCREEN_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,40}(?:\.[a-z]{2})?(?:\.w\d{1,4})?(?:\.v\d{1,3})?\.ans$")
MAX_SCREEN = 65536
MAX_ITEMS = 40
MAX_TEXT = 80
ACTION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,30}$")
CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _write(path: Path, data: bytes) -> None:
    """Atomar schreiben (erst Hilfsdatei, dann umbenennen); eine vorhandene Datei bleibt als `.bak` erhalten."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.with_suffix(path.suffix + ".bak").write_bytes(path.read_bytes())
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(path))


def _json_load(path: Path) -> Dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError("%s ist kaputt (%s). Bitte von Hand reparieren." % (path.name, exc))
    if not isinstance(value, dict):
        raise ValueError("%s hat ein unerwartetes Format." % path.name)
    return value


def _int(value: Any, name: str, lo: int, hi: int, default: Optional[int] = None) -> Optional[int]:
    if value in (None, ""):
        return default
    try:
        n = int(str(value).strip())
    except ValueError:
        raise ValueError("%s muss eine Zahl sein." % name)
    if not lo <= n <= hi:
        raise ValueError("%s muss zwischen %d und %d liegen." % (name, lo, hi))
    return n


def _text(value: Any, name: str) -> str:
    text = str(value or "").strip()
    if CTRL.search(text):
        raise ValueError("%s enthält Steuerzeichen." % name)
    if not text:
        raise ValueError("%s fehlt." % name)
    if len(text) > MAX_TEXT:
        raise ValueError("%s ist zu lang (höchstens %d Zeichen)." % (name, MAX_TEXT))
    return text


def _art_width(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not ansiart.MIN_WIDTH <= value <= ansiart.MAX_WIDTH:
        raise ValueError("Ungültige Breite.")
    return value


def _doors_view(menu: Dict[str, Any]) -> Dict[str, Any]:
    """Die Spiele-Einstellung eines Menüs für die Oberfläche: an/aus, Spalten (Text), erste Zeile, Zeilen je Spalte, Breite."""
    from .menus import door_layout
    lay = door_layout(menu)
    if lay is None:
        return {"on": False, "x": "4,42", "y": 5, "rows": 5, "width": 34}
    return {"on": True, "x": ",".join(str(x) for x in lay["x"]), "y": lay["y"], "rows": lay["rows"], "width": lay["width"]}


def _check_one(one: str, known: set, where: str) -> None:
    """Ein Befehl einer Kette, mit oder ohne `[Bedingung]`; Mystic-Kürzel gelten auch."""
    from .acs import validate
    from .menus import canon, split_cond
    cond, name, _arg = split_cond(one)
    if cond and validate(cond):
        raise ValueError("%s: Bedingung [%s]: %s" % (where, cond[:60], validate(cond)))
    if canon(name) not in known:
        raise ValueError("%s: Die Aktion „%s“ gibt es nicht." % (where, name[:30]))


class MenuStore:
    def __init__(self, base: Path, audit: Callable[[str], None] = lambda _t: None):
        self.base = Path(base)
        self.audit = audit

    # -- Grundlagen
    def _cfg(self) -> Config:
        return Config.load(self.base / "config" / "bbs.json")

    def _theme_name(self) -> str:
        """Das Theme, das die Editoren bearbeiten: die Wahl der Seite „Themes“, sonst das aktive."""
        cfg = self._cfg()
        name = cfg.theme
        try:
            chosen = (self.base / "data" / "gui_theme").read_text(encoding="utf-8").strip()
        except OSError:
            chosen = ""
        if SCREEN_NAME.match(chosen) and (self.base / "themes" / chosen).is_dir():
            name = chosen
        if not SCREEN_NAME.match(name):
            raise ValueError("Der Theme-Name in bbs.json ist ungültig.")
        return name

    def _dir(self) -> Path:
        return self.base / "themes" / self._theme_name()

    def _load_theme(self, base: Path) -> Theme:
        try:
            return Theme(base, self._theme_name())
        except (ValueError, OSError) as exc:                       # kaputte JSON-Datei im Theme-Ordner
            raise ValueError("Das Theme lässt sich nicht laden (%s). Bitte die kaputte Datei im Ordner themes/%s von Hand reparieren."
                             % (exc, self._theme_name()))

    def _effective(self) -> Theme:
        return self._load_theme(self.base)

    def _builtin(self) -> Theme:
        return self._load_theme(self.base / "__keine_instanz__")

    def _own_menus(self) -> Dict[str, Any]:
        return _json_load(self._dir() / "menus.json")

    def _plugin_actions(self) -> Dict[str, str]:
        return pluginpkg.actions(self.base, self._cfg().plugins_enabled)

    def _actions(self) -> List[str]:
        from . import session  # noqa: F401  (registriert alle Aktionen)
        from .menus import ACTIONS
        return sorted(set(ACTIONS) | set(self._plugin_actions()))

    def _kept(self, menus: Dict[str, Any]) -> set:
        """Plugin-Aktionen, die schon in Menüs stehen (Plugin installiert, aber gerade aus oder nicht geladen):
        sie dürfen das Speichern und Umsortieren nicht verhindern."""
        from .menus import spec_names
        installed = set(pluginpkg.names(self.base))
        return {n for n in spec_names(menus) if "." in n and n.split(".")[0] in installed}

    def _problems(self, menus: Dict[str, Any], lang: Dict[str, Dict[str, str]], extra: set) -> List[str]:
        from . import session  # noqa: F401
        from .menus import check_menus
        return check_menus(menus, lang, extra)

    def _catalog(self) -> List[Dict[str, Any]]:
        from . import menu_catalog
        titles: Dict[str, str] = {}
        for action, name in self._plugin_actions().items():
            try:
                m = pluginpkg.read(pluginpkg.find(self.base, name))
            except pluginpkg.ManifestError:
                m = {}
            titles[action] = pluginpkg.text(m.get("title") or name)
        return menu_catalog.entries(titles)

    def _langs(self, theme: Theme) -> List[str]:
        cfg = self._cfg()
        return [l for l in theme.languages if l in cfg.languages] or theme.languages

    # -- Lesen
    def menus(self) -> Dict[str, Any]:
        theme, built = self._effective(), self._builtin()
        own = self._own_menus()
        langs = self._langs(theme)
        out = []
        for mid, menu in sorted(theme.menus().items()):
            source = ("changed" if mid in own else "builtin") if mid in built.menus() else "custom"
            out.append({"id": mid, "source": source, "items": len(menu.get("items", [])), "screen": menu.get("screen") or "",
                        "title": {l: theme.t(l, menu.get("title", "")) for l in langs}})
        from .doors import load_doors
        games = [{"key": str(d["key"]).upper()[:1], "name": str(d["name"])[:60], "level": int(d.get("level", 0) or 0), "acs": str(d.get("acs") or "")}
                 for d in load_doors(self.base) if not d.get("hidden")]
        return {"menus": out, "languages": langs, "actions": self._actions(), "catalog": self._catalog(), "theme": self._theme_name(),
                "games": games}

    def door_warnings(self) -> List[str]:
        """Warum fehlt ein Spiel im Menü „doors“? Belegte Tasten, fehlende oder verwaiste feste Punkte, zu wenig Plätze."""
        from .doors import load_doors
        from .menus import door_layout, specs, split_cond
        theme = self._effective()
        menu = theme.menus().get("doors")
        if menu is None:                                  # ohne Menü zeigt die BBS einfach alle Spiele
            return []
        doors = load_doors(self.base)
        shown = [d for d in doors if not d.get("hidden")]
        keys: Dict[str, str] = {}                         # Taste -> Text des festen Punkts
        started: set = set()                              # Kennungen, die ein fester Punkt startet
        targets: List[Tuple[str, str]] = []
        for item in menu.get("items") or []:
            key = str(item.get("key", "")).upper()
            text = theme.t(self._langs(theme)[0], str(item.get("text", "")))
            keys[key] = text
            for one in specs(item.get("actions") or item.get("action")):
                _, name, arg = split_cond(one)
                if name == "door" and arg.strip():
                    started.add(arg.strip().upper())
                    targets.append((text, arg.strip().upper()))
        out: List[str] = []
        layout = door_layout(menu)
        if layout is not None:                            # die Spiele werden selbst eingefügt
            placed = 0
            for d in shown:
                key = str(d["key"]).upper()
                if key in started:
                    continue
                if key[:1] in keys:
                    out.append("„%s“ wird nicht angezeigt: Die Taste %s ist im Menü „doors“ schon durch „%s“ belegt." % (d["name"], key[:1], keys[key[:1]]))
                elif not (d.get("x") and d.get("y")):
                    placed += 1
            slots = len(layout["x"]) * layout["rows"]
            if menu.get("screen") and placed > slots:
                out.append("Das Bild hat nur %d Plätze für %d Spiele: Anrufer sehen statt des Bildes die Liste." % (slots, placed))
        else:
            for d in shown:
                key = str(d["key"]).upper()
                if key in started:
                    continue
                if key in keys:
                    out.append("„%s“ fehlt im Menü „doors“, und die Taste %s ist dort schon durch „%s“ belegt. Andere Taste wählen und unter „Menüs“ ergänzen." % (d["name"], key, keys[key]))
                else:
                    out.append("„%s“ fehlt im Menü „doors“: unter „Menüs“ einen Punkt mit der Aktion door:%s ergänzen." % (d["name"], key))
        known = {str(d["key"]).upper() for d in doors}
        for text, target in targets:
            if target not in known:
                out.append("Der Menüpunkt „%s“ startet door:%s, dieses Door gibt es nicht." % (text, target))
        return out

    def menu(self, id: str) -> Dict[str, Any]:
        theme, built = self._effective(), self._builtin()
        menu = theme.menus().get(id)
        if menu is None:
            raise ValueError("Das Menü gibt es nicht.")
        langs = self._langs(theme)
        items = []
        for it in menu.get("items", []):
            acts = it.get("actions") or it.get("action") or ""
            items.append({"key": it.get("key", ""), "text_key": it.get("text", ""),
                          "text": {l: theme.t(l, it.get("text", "")) for l in langs},
                          "actions": ";".join(acts) if isinstance(acts, list) else str(acts),
                          "level": it.get("level", 0), "acs": it.get("acs", ""), "x": it.get("x"), "y": it.get("y"),
                          "width": it.get("width"), "fg": it.get("fg", ""), "hl": it.get("hl", ""), "keyfg": it.get("keyfg", ""),
                          "nav": " ".join("%s=%s" % kv for kv in it.get("nav", {}).items())})
        on_enter = menu.get("on_enter") or ""
        return {"id": id, "languages": langs, "title_key": menu.get("title", ""),
                "title": {l: theme.t(l, menu.get("title", "")) for l in langs}, "items": items,
                "on_enter": ";".join(on_enter) if isinstance(on_enter, list) else str(on_enter),
                "after": ";".join(menu["after"]) if isinstance(menu.get("after"), list) else str(menu.get("after") or ""),
                "level": menu.get("level", 0), "acs": menu.get("acs", ""), "fallback": menu.get("fallback", ""),
                "global": bool(menu.get("global")),
                "screen": menu.get("screen") or "", "prompt_y": menu.get("prompt_y"), "art_labels": bool(menu.get("art_labels")),
                "key_look": str(menu.get("key_look") or ""),
                "bar": menu.get("bar") or "", "doors": _doors_view(menu),
                "source": ("changed" if id in self._own_menus() else "builtin") if id in built.menus() else "custom"}

    # -- Menü speichern und löschen
    def menu_save(self, id: str, title: Dict[str, str], items: List[Dict[str, Any]], title_key: str = "", on_enter: str = "",
                  screen: str = "", prompt_y: Any = None, is_new: bool = False,
                  art_labels: Any = None, bar: Any = None, doors: Any = None, after: Any = None,
                  level: Any = None, acs: Any = None, fallback: Any = None, use_global: Any = None,
                  key_look: Any = None) -> Dict[str, Any]:
        from .acs import validate as acs_validate
        from .menus import specs
        if not isinstance(id, str) or not MENU_ID.match(id):
            raise ValueError("Die Menü-Kennung besteht aus 1–24 Zeichen: a–z, 0–9 und _, sie beginnt mit einem Buchstaben.")
        theme, built = self._effective(), self._builtin()
        if is_new and id in theme.menus():
            raise ValueError("Ein Menü mit dieser Kennung gibt es schon.")
        if not is_new and id not in theme.menus():
            raise ValueError("Das Menü gibt es nicht.")
        langs = self._langs(theme)
        if not isinstance(title, dict) or not isinstance(items, list):
            raise ValueError("Ungültige Eingabe.")
        if len(items) > MAX_ITEMS:
            raise ValueError("Höchstens %d Menüpunkte." % MAX_ITEMS)
        if screen and not SCREEN_NAME.match(str(screen)):
            raise ValueError("Der Name der ANSI-Datei darf nur Buchstaben, Ziffern, _ und - enthalten.")
        kept = self._kept(theme.menus())
        actions_known = set(self._actions()) | kept
        new_texts: Dict[str, Dict[str, str]] = {l: {} for l in langs}

        def keep_or_new(old_key: str, texts: Any, new_key: str, label: str) -> str:
            """Alten Textschlüssel behalten, wenn der Text gleich blieb; sonst eigenen Schlüssel anlegen."""
            if not isinstance(texts, dict):
                raise ValueError("%s: Texte fehlen." % label)
            clean = {l: _text(texts.get(l), "%s (%s)" % (label, l)) for l in langs}
            if old_key and all(theme.t(l, old_key) == clean[l] for l in langs):
                return old_key
            for l in langs:
                new_texts[l][new_key] = clean[l]
            return new_key

        menu: Dict[str, Any] = {"title": keep_or_new(str(title_key or ""), title, "custom.%s.title" % id, "Titel")}
        seen: Dict[str, int] = {}
        out_items = []
        for n, raw in enumerate(items, 1):
            where = "Punkt %d" % n
            if not isinstance(raw, dict):
                raise ValueError("%s: ungültig." % where)
            key = str(raw.get("key") or "")
            if len(key) != 1 or not key.isprintable() or key.isspace():
                raise ValueError("%s: Die Taste ist ein einzelnes sichtbares Zeichen." % where)
            if key.upper() in seen:
                raise ValueError("%s: Die Taste „%s“ ist schon bei Punkt %d vergeben." % (where, key, seen[key.upper()]))
            seen[key.upper()] = n
            acts = specs(str(raw.get("actions") or ""))
            if not acts:
                raise ValueError("%s: Eine Aktion fehlt." % where)
            for one in acts:
                _check_one(one, actions_known, where)
            item: Dict[str, Any] = {"key": key, "text": keep_or_new(str(raw.get("text_key") or ""), raw.get("text"),
                                                                    "custom.%s.item%d" % (id, ord(key)), where),
                                    "actions": acts if len(acts) > 1 else acts[0]}
            level = _int(raw.get("level"), where + ": Stufe", 0, 255, 0)
            if level:
                item["level"] = level
            expr = str(raw.get("acs") or "").strip()
            if expr:
                err = acs_validate(expr)
                if err:
                    raise ValueError("%s: Zugriffs-Ausdruck: %s" % (where, err))
                item["acs"] = expr
            x, y = _int(raw.get("x"), where + ": x", 1, 255), _int(raw.get("y"), where + ": y", 1, 255)
            if (x is None) != (y is None):
                raise ValueError("%s: x und y gehören zusammen." % where)
            if x is not None:
                item["x"], item["y"] = x, y
                width = _int(raw.get("width"), where + ": Breite", 1, 255)
                if width:
                    item["width"] = width
            for field in ("fg", "hl", "keyfg"):
                v = str(raw.get(field) or "").strip()
                if v:
                    if not re.fullmatch(r"(\|\d\d)+", v) or len(v) > 20:
                        raise ValueError("%s: „%s“ besteht aus Farbcodes wie |15 oder |17|15." % (where, field))
                    item[field] = v
            if raw.get("nav"):
                from .menus import parse_nav
                try:
                    item["nav"] = parse_nav(raw["nav"])
                except ValueError as exc:
                    raise ValueError("%s: Pfeiltasten: %s" % (where, exc))
            out_items.append(item)
        if not out_items and id not in ("login", "logoff"):
            raise ValueError("Ein Menü braucht mindestens einen Punkt.")
        menu["items"] = out_items
        for one in specs(on_enter or ""):
            _check_one(one, actions_known, "Beim Betreten")
        if on_enter and specs(on_enter):
            menu["on_enter"] = ";".join(specs(on_enter))
        if screen:
            menu["screen"] = str(screen)
        py = _int(prompt_y, "Eingabezeile", 1, 255)
        if py:
            menu["prompt_y"] = py
        if art_labels is None:                                     # alte Aufrufe ohne das Feld: bisherigen Wert behalten
            art_labels = bool((theme.menus().get(id) or {}).get("art_labels"))
        if art_labels is True or (isinstance(art_labels, str) and art_labels.lower() in ("1", "true")):
            menu["art_labels"] = True
        if key_look is None:                                       # alte Aufrufe ohne das Feld: bisherigen Wert behalten
            key_look = (theme.menus().get(id) or {}).get("key_look", "")
        key_look = str(key_look or "").strip()
        if key_look:
            if "%K" not in key_look or len(key_look) > 40 or any(ord(c) < 32 for c in key_look):
                raise ValueError("Aussehen der Taste: höchstens 40 Zeichen mit %K für die Taste, zum Beispiel [%K] oder |08(|12%K|08).")
            if key_look != "[%K]":
                menu["key_look"] = key_look
        if bar is None:                                            # alte Aufrufe ohne das Feld: bisherigen Wert behalten
            bar = (theme.menus().get(id) or {}).get("bar", "")
        bar = str(bar or "").strip()
        if bar:
            from .barcolor import resolve
            if resolve(bar) is None:
                raise ValueError("Balkenfarbe: ein Name (blue, cyan, green, red, magenta, brown, gray, black) oder ein Code wie |17|15.")
            menu["bar"] = bar
        if doors is None:                                          # alte Aufrufe ohne das Feld: bisherigen Wert behalten
            if (theme.menus().get(id) or {}).get("doors"):
                menu["doors"] = theme.menus()[id]["doors"]
        elif isinstance(doors, dict) and doors.get("on"):
            xs = [_int(v, "Spalten der Spiele", 1, 255) for v in str(doors.get("x") or "4").replace(";", ",").split(",") if v.strip()]
            if not xs or None in xs or len(xs) > 6:
                raise ValueError("Spalten der Spiele: ein bis sechs Zahlen von 1 bis 255, mit Komma getrennt (zum Beispiel 4,42).")
            menu["doors"] = {"x": xs, "y": _int(doors.get("y"), "Erste Zeile der Spiele", 1, 255, 5),
                             "rows": _int(doors.get("rows"), "Zeilen je Spalte", 1, 100, 5), "width": _int(doors.get("width"), "Breite der Spiele", 1, 255, 34)}
        elif doors not in (False, {}) and not (isinstance(doors, dict) and not doors.get("on")):
            raise ValueError("Ungültige Angabe zu den Spielen.")
        old = theme.menus().get(id) or {}                        # None = Feld nicht mitgeschickt: bisherigen Wert behalten
        after = old.get("after", "") if after is None else after
        for one in specs(after or ""):
            _check_one(one, actions_known, "Nach jedem Punkt")
        if specs(after or ""):
            menu["after"] = ";".join(specs(after))
        lvl = _int(old.get("level") if level is None else level, "Menü: Stufe", 0, 255, 0)
        if lvl:
            menu["level"] = lvl
        expr = str(old.get("acs", "") if acs is None else acs).strip()
        if expr:
            if acs_validate(expr):
                raise ValueError("Menü: Zugriffs-Ausdruck: %s" % acs_validate(expr))
            menu["acs"] = expr
        fb = str(old.get("fallback", "") if fallback is None else fallback).strip()
        if fb:
            menu["fallback"] = fb
        if old.get("global") if use_global is None else use_global in (True, "1", "true"):
            menu["global"] = True
        old_timer = (theme.menus().get(id) or {}).get("timer")   # nur in der Datei pflegbar: beim Speichern behalten
        if old_timer is not None:
            menu["timer"] = old_timer

        # Prüfen, ob die Änderung neue Probleme bringt, bevor etwas geschrieben wird
        lang_now = {l: dict(theme._lang.get(l, {})) for l in langs}
        before = self._problems(dict(theme.menus()), lang_now, actions_known)
        lang_new = {l: {**lang_now[l], **new_texts[l]} for l in langs}
        after = self._problems({**theme.menus(), id: menu}, lang_new, actions_known)
        fresh = [p for p in after if p not in before]
        if fresh:
            raise ValueError("Das Menü würde Probleme verursachen: " + " ".join(fresh[:3]))
        own = self._own_menus()
        own[id] = menu
        d = self._dir()
        for l in langs:
            if new_texts[l]:
                table = _json_load(d / "lang" / ("%s.json" % l))
                table.update(new_texts[l])
                _write(d / "lang" / ("%s.json" % l), (json.dumps(table, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        _write(d / "menus.json", (json.dumps(own, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        self.audit("saved menu %s (%d items)" % (id, len(out_items)))
        return {"ok": True, "message": "Menü „%s“ gespeichert. Es gilt für neue Menüaufrufe sofort." % id, "source": (
            "changed" if id in built.menus() else "custom")}

    def menu_delete(self, id: str) -> Dict[str, Any]:
        theme, built = self._effective(), self._builtin()
        own = self._own_menus()
        if id not in own:
            raise ValueError("Eingebaute Menüs lassen sich nur zurücksetzen, wenn sie geändert wurden.")
        rest = {k: v for k, v in own.items() if k != id}
        merged = {**built.menus(), **rest}
        langs = self._langs(theme)
        lang = {l: dict(theme._lang.get(l, {})) for l in langs}
        known = set(self._plugin_actions()) | self._kept(theme.menus())
        old_problems = self._problems(dict(theme.menus()), lang, known)
        fresh = [p for p in self._problems(merged, lang, known) if p not in old_problems]
        if fresh:
            raise ValueError("Das Menü wird noch gebraucht: " + " ".join(fresh[:3]))
        _write(self._dir() / "menus.json", (json.dumps(rest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        self.audit("%s menu %s" % ("reset" if id in built.menus() else "deleted", id))
        return {"ok": True, "message": "Menü „%s“ %s." % (id, "zurückgesetzt" if id in built.menus() else "gelöscht")}

    # -- ANSI-Dateien
    def screens(self) -> Dict[str, Any]:
        folder = self._dir() / "screens"
        own = []
        if folder.is_dir():
            for p in sorted(folder.glob("*.ans")):
                if SCREEN_FILE.match(p.name) and p.is_file() and not p.is_symlink():
                    own.append({"name": p.name, "size": p.stat().st_size})
        builtin = sorted({p.name for d in self._effective().dirs if d != self._dir() for p in (d / "screens").glob("*.ans")})
        plugin = [n for n in pluginpkg.screens(self.base) if SCREEN_FILE.match(n)]
        return {"screens": own, "builtin": sorted(set(builtin) | set(plugin))}

    def _screen_path(self, name: str) -> Path:
        if not isinstance(name, str) or not SCREEN_FILE.match(name):
            raise ValueError("Dateiname wie menu_main.de.ans oder willkommen.ans: Buchstaben, Ziffern, _ und -, optional .de/.en, "
                             ".w<Breite>, .v<Nr>, Endung .ans.")
        return self._dir() / "screens" / name

    def screen_get(self, name: str) -> Dict[str, Any]:
        path = self._screen_path(name)
        if not path.is_file() or path.is_symlink():
            raise ValueError("Die Datei gibt es nicht.")
        text = read_art(path.read_bytes())
        return {"name": name, "text": text, "size": path.stat().st_size}

    def art_load(self, name: str) -> Dict[str, Any]:
        """Bild für den ANSI-Editor: die eigene Datei, sonst die eingebaute gleichen Namens."""
        path = self._screen_path(name)
        source = "own"
        if not path.is_file() or path.is_symlink():
            path = next((d / "screens" / name for d in self._effective().dirs
                         if d != self._dir() and (d / "screens" / name).is_file()), None)
            path = path or pluginpkg.screens(self.base).get(name)
            source = "builtin"
        if path is None:
            raise ValueError("Die Datei gibt es nicht.")
        if path.stat().st_size > MAX_SCREEN:
            raise ValueError("Die Datei ist zu groß (höchstens %d KB)." % (MAX_SCREEN // 1024))
        m = re.search(r"\.w(\d{1,4})(?=\.)", name)
        art = ansiart.parse(read_art(path.read_bytes()), int(m.group(1)) if m else 80)
        art.update(name=name, source=source)
        return art

    def art_save(self, name: str, rows: Any, width: Any = 80, clear: Any = False, tickers: Any = None) -> Dict[str, Any]:
        return self.screen_save(name, text=ansiart.to_pipe(rows, _art_width(width), bool(clear), tickers))

    def art_export(self, rows: Any, width: Any = 80, clear: Any = False, title: str = "") -> Dict[str, Any]:
        """Klassische .ans-Datei nach <Instanz>/export/ schreiben (ein Download ginge nicht in jedem Fenster)."""
        stem = str(title)[:35] or "bild"
        if not SCREEN_NAME.match(stem):
            raise ValueError("Der Name darf nur Buchstaben, Ziffern, _ und - enthalten.")
        raw = ansiart.to_ans(rows, _art_width(width), bool(clear), stem)
        folder = Path(self.base) / "export"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (stem + ".ans")
        if path.is_symlink():
            raise ValueError("Die Datei ist ein Verweis und lässt sich nicht überschreiben.")
        _write(path, raw)
        self.audit("exported picture %s (%d bytes)" % (path.name, len(raw)))
        return {"ok": True, "path": str(path), "message": "Gespeichert: %s" % path}

    def screen_save(self, name: str, text: Optional[str] = None, data: Optional[str] = None) -> Dict[str, Any]:
        """Datei speichern: `text` (aus dem Editor, wird als UTF-8 abgelegt) oder `data` (Base64, Hochladen, bleibt unverändert)."""
        path = self._screen_path(name)
        if (text is None) == (data is None):
            raise ValueError("Ungültige Eingabe.")
        if data is not None:
            try:
                raw = base64.b64decode(str(data), validate=True)
            except (binascii.Error, ValueError):
                raise ValueError("Die Datei konnte nicht gelesen werden.")
        else:
            raw = str(text).encode("utf-8")
        if not raw:
            raise ValueError("Die Datei ist leer.")
        if len(raw) > MAX_SCREEN:
            raise ValueError("Die Datei ist zu groß (höchstens %d KB)." % (MAX_SCREEN // 1024))
        if path.is_symlink():
            raise ValueError("Die Datei ist ein Verweis und lässt sich nicht überschreiben.")
        _write(path, raw)
        self.audit("saved screen %s (%d bytes)" % (name, len(raw)))
        return {"ok": True, "message": "%s gespeichert (%d Bytes)." % (name, len(raw))}

    def screen_delete(self, name: str) -> Dict[str, Any]:
        path = self._screen_path(name)
        if not path.is_file():
            raise ValueError("Die Datei gibt es nicht.")
        path.unlink()
        self.audit("deleted screen %s" % name)
        return {"ok": True, "message": "%s gelöscht." % name}
