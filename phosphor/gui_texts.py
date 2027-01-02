"""Texteditor der Steuer-Oberfläche: alle Sprachtexte des Themes lesen, ändern (auch mit Farbcodes), zurücksetzen und als
Terminal-Vorschau zeigen.

Geänderte Texte landen als Überschreibung in `<instanz>/themes/<theme>/lang/<sprache>.json`; das eingebaute Theme bleibt unberührt.
Ist ein Text gleich dem eingebauten, entfällt die Überschreibung. Die laufende BBS liest geänderte Dateien selbst neu (siehe
`BBSServer.check_theme`), ein Neustart ist nicht nötig.
"""
from __future__ import annotations

import json
import re
import string
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import ticker
from .gui_menus import MenuStore, _json_load, _write
from .terminal import _PIPE, render
from .theme import _Safe

KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
FIELD_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CTRL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")          # Zeilenumbruch (\n) ist erlaubt, alles andere nicht
MAX_LEN = 2000
COLUMNS = 80
MAX_LINES = 80

# Platzhalter, die die BBS aus der Sitzung füllt (Session.ctx) und die Steuercodes der Pipe-Schreibweise
MCI = {
    "UN": "Handle des Benutzers", "RN": "Echter Name", "SL": "Stufe", "LC": "Anzahl der Anrufe", "BN": "Name der BBS",
    "SY": "Name des Sysops", "ND": "Node-Nummer", "DT": "Datum", "TM": "Uhrzeit", "OL": "Gerade online",
    "UC": "Zahl der Benutzer", "TL": "Restzeit in Minuten",
}
CONTROL_CODES = {"CL": "Bildschirm löschen", "RS": "Farben zurücksetzen", "CR": "Zeilenumbruch", "PI": "senkrechter Strich |"}

# Anzeigenamen der Bereiche (Teil des Schlüssels vor dem ersten Punkt)
GROUPS = {
    "term": "Terminal-Wahl", "login": "Anmeldung", "reg": "Registrierung", "pause": "Pause & Allgemeines", "stub": "Platzhalter",
    "idle": "Leerlauf", "action": "Aktionen", "menu": "Menüs", "who": "Wer ist online", "callers": "Letzte Anrufer",
    "profile": "Profil", "pw": "Passwort", "sysop": "Sysop", "msg": "Nachrichten", "edit": "Editor", "mail": "Private Post",
    "one": "One-Liner", "files": "Dateien", "xfer": "Übertragung", "limits": "Limits", "adm": "Sysop-Menü", "plugin": "Plugins",
    "chat": "Chat", "doors": "Doors", "door": "Door", "qwk": "QWK", "ftn": "FidoNet", "email": "E-Mail", "ratio": "Ratio",
    "nodelist": "Nodelist", "spy": "Spy", "tree": "Ordner", "show": "Anzeigen", "sent": "Gesendete Post", "sig": "Signatur",
    "tb": "Time Bank", "search": "Suche", "matrix": "Matrix-Login", "invis": "Unsichtbar", "poll": "Umfragen",
    "bbs": "BBS-Liste",
    "dialout": "Anruf-Bildschirm beim Abmelden",
    "list": "Bereichsliste & Trennzeilen", "pick": "Auswahllisten", "netbox": "Netz-Adressen", "pref": "Benutzer-Vorlieben", "fse": "Vollbild-Editor", "scan": "Bereiche durchsuchen", "quick": "Quick-Scan", "theme": "Theme-Wahl", "twit": "Twit-Filter", "broadcast": "Rundruf", "top": "Bestenlisten", "help": "Hilfe", "node": "Node-Auswahl", "tag": "Dateien markieren", "draft": "Entwürfe", "pointers": "Lesezeiger", "gallery": "Gemäldesammlung", "outbound": "Andere BBS anrufen", "reset": "Passwort zurücksetzen", "stats": "Statistik", "sys": "System-Info", "levels": "Benutzerstufen", "rank": "Ruhmeshalle", "netjoin": "Netz-Anmeldung", "info": "Info-Seiten", "sysopchat": "Sysop-Ruf & Chat", "prefs": "Einstellungen (Benutzer)", "verify": "E-Mail-Bestätigung", "custom": "Eigene Menüs",
}
_VGA_NOTE = "Farbnummern der Ausgabe: 0–7 dunkel, 8–15 hell (ANSI-Reihenfolge)."


def _fields(text: str) -> Set[Tuple[str, str, str]]:
    """Alle `{platzhalter}` eines Textes als (Name, Format, Umwandlung). Wirft ValueError bei kaputten Klammern."""
    try:
        parsed = list(string.Formatter().parse(text))
    except ValueError as exc:
        raise ValueError("Die geschweiften Klammern sind nicht in Ordnung (%s). Ein Platzhalter sieht so aus: {name}; "
                         "eine einzelne Klammer schreibt man doppelt: {{ oder }}." % exc)
    out: Set[Tuple[str, str, str]] = set()
    for _lit, name, spec, conv in parsed:
        if name is None:
            continue
        out.add((name, spec or "", conv or ""))
    return out


def _names(fields: Set[Tuple[str, str, str]]) -> List[str]:
    return sorted({f[0] for f in fields})


def code_warnings(text: str) -> List[str]:
    """Pipe-Codes, die die BBS nicht kennt: sie erscheinen später als Text. Doppelte Meldungen entfallen."""
    out: List[str] = []
    for m in _PIPE.finditer(text):
        code = m.group(1)
        if code.isdigit():
            if int(code) > 23:
                msg = "|%s ist kein Farbcode (erlaubt sind |00 bis |23) und erscheint als Text." % code
            else:
                continue
        elif code in MCI or code in CONTROL_CODES:
            continue
        else:
            msg = "|%s ist unbekannt und erscheint als Text." % code
        if msg not in out:
            out.append(msg)
    return out


NUMERIC_SPEC = re.compile(r"[bcdeEfFgGnoxX%]$")          # Formatangaben, die eine Zahl verlangen


def _samples(fields: Set[Tuple[str, str, str]]) -> Dict[str, Any]:
    """Beispielwerte je Platzhalter: `<name>`, für Zahlenformate wie `{n:d}` die Zahl 1."""
    out: Dict[str, Any] = {}
    for name, spec, _conv in fields:
        if spec and NUMERIC_SPEC.search(spec):
            out[name] = 1
        else:
            out.setdefault(name, "<%s>" % name)
    return out


def _format_for_preview(text: str) -> str:
    """Setzt Beispielwerte für `{platzhalter}` ein."""
    fields = _fields(text)
    for values in (_samples(fields), {f[0]: 1 for f in fields}):
        try:
            return text.format_map(_Safe(values))
        except (ValueError, TypeError, IndexError, KeyError):
            continue
    return text


def ansi_runs(rendered: str) -> List[List[List[Any]]]:
    """Zerlegt gerenderten ANSI-Text in Zeilen aus Stücken [Text, Vordergrund 0-15, Hintergrund 0-7], umbrochen bei 80 Spalten."""
    lines: List[List[List[Any]]] = [[]]
    col = 0
    fg, bold, bg = 7, False, 0

    def put(ch: str) -> None:
        nonlocal col
        if col >= COLUMNS:
            lines.append([])
            col = 0
        color = fg + (8 if bold else 0)
        row = lines[-1]
        if row and row[-1][1] == color and row[-1][2] == bg:
            row[-1][0] += ch
        else:
            row.append([ch, color, bg])
        col += 1

    i, n = 0, len(rendered)
    while i < n:
        ch = rendered[i]
        if ch == "\x1b":
            m = re.match(r"\x1b\[([0-9;]*)([A-Za-z])", rendered[i:])
            if m:
                if m.group(2) == "m":
                    for p in (m.group(1) or "0").split(";"):
                        v = int(p or 0)
                        if v == 0:
                            fg, bold, bg = 7, False, 0
                        elif v == 1:
                            bold = True
                        elif v == 22:
                            bold = False
                        elif 30 <= v <= 37:
                            fg = v - 30
                        elif 40 <= v <= 47:
                            bg = v - 40
                i += len(m.group(0))
                continue
            i += 1
            continue
        if ch == "\n":
            lines.append([])
            col = 0
        elif ch != "\r":
            put(ch)
        i += 1
    return lines[:MAX_LINES]


class TextStore:
    def __init__(self, base: Path, audit: Callable[[str], None] = lambda _t: None):
        self.base = Path(base)
        self.audit = audit
        self._m = MenuStore(self.base, audit)

    # -- Grundlagen
    def _tables(self):
        theme, built = self._m._effective(), self._m._builtin()
        langs = self._m._langs(theme)                       # eigene Sprachen auch, solange sie noch nicht angeboten werden
        return theme, built, langs + [l for l in theme.languages if l not in langs and (self.base / "lang" / (l + ".json")).is_file()]

    def _file(self, lang: str) -> Path:
        own = self.base / "lang" / ("%s.json" % lang)          # eigene Sprachen gelten für alle Themes
        return own if own.is_file() else self._m._dir() / "lang" / ("%s.json" % lang)

    @staticmethod
    def _clean(value: Any, label: str) -> str:
        if not isinstance(value, str):
            raise ValueError("%s: Text fehlt." % label)
        text = value.replace("\r\n", "\n").replace("\r", "\n")
        if CTRL.search(text):
            raise ValueError("%s enthält Steuerzeichen. Farben schreibt man als |12, nicht als Escape-Zeichen." % label)
        if not text:
            raise ValueError("%s ist leer. Zum Verstecken genügt ein einzelnes Leerzeichen." % label)
        if len(text) > MAX_LEN:
            raise ValueError("%s ist zu lang (höchstens %d Zeichen)." % (label, MAX_LEN))
        return text

    # -- Lesen
    def texts(self) -> Dict[str, Any]:
        theme, built, langs = self._tables()
        own = {l: _json_load(self._file(l)) for l in langs}
        keys = sorted({k for l in langs for k in theme._lang.get(l, {})})
        items: List[Dict[str, Any]] = []
        counts: Dict[str, int] = {}
        for key in keys:
            values = {l: theme._lang.get(l, {}).get(key) for l in langs}
            defaults = {l: built._lang.get(l, {}).get(key) for l in langs}
            changed = [l for l in langs if key in own[l] and defaults[l] is not None and own[l][key] != defaults[l]]
            custom = all(defaults[l] is None for l in langs)
            ref = next((defaults[l] for l in langs if defaults[l] is not None), None) or next(v for v in values.values() if v is not None)
            try:
                names = _names(_fields(ref))
            except ValueError:
                names = []
            group = key.split(".")[0]
            counts[group] = counts.get(group, 0) + 1
            items.append({"key": key, "group": group,
                          "values": {l: values[l] if values[l] is not None else "" for l in langs},
                          "defaults": {l: defaults[l] for l in changed},
                          "changed": changed, "missing": [l for l in langs if values[l] is None],
                          "custom": custom, "fields": names})
        groups = [{"id": g, "label": GROUPS.get(g, g), "count": c} for g, c in sorted(counts.items(), key=lambda x: GROUPS.get(x[0], x[0]).lower())]
        return {"theme": theme.name, "languages": langs, "groups": groups, "items": items,
                "mci": [{"code": k, "text": v} for k, v in MCI.items()],
                "control": [{"code": k, "text": v} for k, v in CONTROL_CODES.items()],
                "changed": sum(1 for i in items if i["changed"])}

    # -- Ändern
    def text_save(self, key: str, values: Dict[str, Any]) -> Dict[str, Any]:
        theme, built, langs = self._tables()
        if not isinstance(key, str) or not KEY_RE.match(key) or not any(key in theme._lang.get(l, {}) for l in langs):
            raise ValueError("Diesen Text gibt es nicht.")
        if not isinstance(values, dict) or not values:
            raise ValueError("Es wurde kein Text übergeben.")
        plan: Dict[str, Dict[str, Any]] = {}
        warnings: List[str] = []
        for lang, raw in values.items():
            if lang not in langs:
                raise ValueError("Die Sprache „%s“ gibt es nicht." % str(lang)[:10])
            label = "Text (%s)" % lang
            text = self._clean(raw, label)
            default = built._lang.get(lang, {}).get(key)
            reference = default if default is not None else theme._lang.get(lang, {}).get(key)
            allowed = _fields(reference) if reference is not None else set()
            for f in _fields(text):
                if not FIELD_RE.match(f[0]) or f not in allowed:
                    have = _names(allowed)
                    raise ValueError("%s: Der Platzhalter {%s%s} gehört nicht zu diesem Text. %s" % (
                        label, f[0], (":" + f[1]) if f[1] else "",
                        ("Erlaubt: " + ", ".join("{%s}" % n for n in have) + ".") if have else "Dieser Text hat keine Platzhalter."))
            _format_for_preview(text)
            warnings += [w for w in code_warnings(text) if w not in warnings]
            table = _json_load(self._file(lang))
            if default is not None and text == default:
                table.pop(key, None)                                    # gleich dem eingebauten Text: keine Überschreibung nötig
            else:
                table[key] = text
            plan[lang] = table
        for lang, table in plan.items():
            _write(self._file(lang), (json.dumps(table, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        self.audit("saved text %s (%s)" % (key, ", ".join(sorted(plan))))
        return {"ok": True, "warnings": warnings,
                "message": "Text „%s“ gespeichert. Die laufende BBS übernimmt ihn innerhalb weniger Sekunden." % key}

    def text_reset(self, key: str, langs: Optional[List[str]] = None) -> Dict[str, Any]:
        theme, built, all_langs = self._tables()
        if not isinstance(key, str) or not KEY_RE.match(key) or not any(key in theme._lang.get(l, {}) for l in all_langs):
            raise ValueError("Diesen Text gibt es nicht.")
        if all(built._lang.get(l, {}).get(key) is None for l in all_langs):
            raise ValueError("Dieser Text gehört zu einem eigenen Menü und hat keinen eingebauten Text. Ändere ihn im Menü-Editor.")
        pick = all_langs if langs is None else langs
        if not isinstance(pick, list) or any(l not in all_langs for l in pick):
            raise ValueError("Ungültige Sprache.")
        done: List[str] = []
        for lang in pick:
            table = _json_load(self._file(lang))
            if key in table and built._lang.get(lang, {}).get(key) is not None:
                del table[key]
                _write(self._file(lang), (json.dumps(table, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
                done.append(lang)
        if done:
            self.audit("reset text %s (%s)" % (key, ", ".join(done)))
        return {"ok": True, "message": ("Text „%s“ auf den eingebauten Wert zurückgesetzt." % key) if done else "Der Text war nicht geändert."}

    # -- Vorschau
    def screen_preview(self, text: str) -> Dict[str, Any]:
        """Wie ein Info-Text oder eine Anzeigedatei im Terminal aussähe."""
        cfg = self._m._cfg()
        now = time.localtime()
        ctx = {"UN": "Alice", "RN": "Alice Beispiel", "SL": 10, "LC": 42, "BN": cfg.bbs_name, "SY": cfg.sysop_name, "ND": 1,
               "DT": time.strftime("%Y-%m-%d", now), "TM": time.strftime("%H:%M", now), "OL": 3, "UC": 128, "TL": 60}
        return {"lines": ansi_runs(render(text.replace("\r", ""), ctx, True))}

    def text_preview(self, text: Any, lang: str = "") -> Dict[str, Any]:
        """Wie der Text im Terminal aussähe: Beispielwerte für Platzhalter, Farbcodes gerendert, bei 80 Spalten umbrochen."""
        if not isinstance(text, str) or CTRL.search(text.replace("\r", "")):
            raise ValueError("Der Text enthält Steuerzeichen.")
        if len(text) > MAX_LEN:
            raise ValueError("Der Text ist zu lang (höchstens %d Zeichen)." % MAX_LEN)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        problem = ""
        try:
            fields = _names(_fields(text))
        except ValueError as exc:
            fields, problem = [], str(exc)
        cfg = self._m._cfg()
        now = time.localtime()
        ctx = {"UN": "Alice", "RN": "Alice Beispiel", "SL": 10, "LC": 42, "BN": cfg.bbs_name, "SY": cfg.sysop_name, "ND": 1,
               "DT": time.strftime("%Y-%m-%d", now), "TM": time.strftime("%H:%M", now), "OL": 3, "UC": 128, "TL": 60}
        shown = text if problem else _format_for_preview(text)
        moving = {}
        if ticker.INLINE.search(shown):                  # Lauftext, Animation, Blinken: acht Sekunden als Einzelbilder
            moving["frames"] = [ansi_runs(render(ticker.at_time(shown, n / 8), ctx, True)) for n in range(64)]
            shown = ticker.at_time(shown, 0)
        return {**moving, "lines": ansi_runs(render(shown, ctx, True)), "fields": fields, "warnings": code_warnings(text),
                "problem": problem, "note": _VGA_NOTE}
