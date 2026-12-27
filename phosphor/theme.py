"""Themes: Screens (.ans), Menüs (menus.json) und Sprachtabellen (lang/*.json).

Suchreihenfolge: <instanz>/themes/<name> -> eingebautes Theme <name> -> eingebautes 'default'.
Ein eigenes Theme muss daher nur das überschreiben, was es ändern will.
Eigene Sprachen liegen für alle Themes gemeinsam in <instanz>/lang/<kürzel>.json; `_name` ist der Anzeigename,
`_fallback` die Sprache, aus der fehlende Texte kommen.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

PKG_THEMES = Path(__file__).parent / "themes"


SCREEN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$")


def read_art(raw: bytes) -> str:
    """Anzeigedatei lesen: UTF-8, sonst CP437 (klassische ANSI-Grafiken). Ab Strg-Z folgt der SAUCE-Block und wird abgeschnitten."""
    cut = raw.find(b"\x1a")
    if cut >= 0:
        raw = raw[:cut]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp437")


class _Safe(dict):
    def __missing__(self, key: str) -> str:
        return "{%s}" % key


class Theme:
    def __init__(self, base_dir: Path, name: str):
        self.base_dir, self.name = Path(base_dir), name
        self._plugin_log: List[tuple] = []             # Ergänzungen durch Plugins, damit `reload` sie wieder einsetzen kann
        self._plugin_items: List[Dict[str, Any]] = []  # von Plugins eingefügte Menüpunkte
        dirs: List[Path] = []
        for d in (Path(base_dir) / "themes" / name, PKG_THEMES / name, PKG_THEMES / "default"):
            if d.is_dir() and d not in dirs:
                dirs.append(d)
        self.dirs = dirs
        self.rng: Any = random.Random()
        self._lang: Dict[str, Dict[str, str]] = {}
        self._menus: Dict[str, Any] = {}
        self.meta: Dict[str, Dict[str, str]] = {}
        for d in reversed(dirs):                      # Default zuerst, Überschreibungen danach
            for f in sorted((d / "lang").glob("*.json")):
                self._add_table(f.stem, self._load(f))
            if d == PKG_THEMES / "default":           # eigene Sprachen der Instanz: über den Vorgaben, unter den Themes
                for f in sorted((self.base_dir / "lang").glob("*.json")):
                    self._add_table(f.stem, self._load(f))
            if (d / "menus.json").exists():
                self._menus.update(self._load(d / "menus.json"))

    def _add_table(self, lang: str, table: Dict[str, Any]) -> None:
        self._lang.setdefault(lang, {}).update({k: v for k, v in table.items() if not k.startswith("_")})
        self.meta.setdefault(lang, {}).update({k: v for k, v in table.items() if k.startswith("_")})

    def lang_name(self, lang: str) -> str:
        return self.meta.get(lang, {}).get("_name") or {"de": "Deutsch", "en": "English"}.get(lang, lang.upper())

    def fallback(self, lang: str) -> str:
        return self.meta.get(lang, {}).get("_fallback") or "en"

    @staticmethod
    def _load(path: Path) -> Dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def languages(self) -> List[str]:
        return sorted(self._lang)

    def menus(self) -> Dict[str, Any]:
        return self._menus

    # --- Erweiterung durch Plugins ---------------------------------------
    def add_lang(self, lang: str, table: Dict[str, str]) -> None:
        self._lang.setdefault(lang, {}).update(table)
        self._plugin_log.append(("lang", lang, dict(table)))

    def signature(self) -> tuple:
        """Dateistempel (Pfad, Änderungszeit, Größe) aller Dateien des Themes im Instanz-Ordner: ändert er sich, hat jemand
        (zum Beispiel die Steuer-Oberfläche) Texte, Menüs oder Bilder geändert. Eingebaute Themes ändern sich zur Laufzeit nicht."""
        root = self.base_dir / "themes" / self.name
        out = []
        for p in sorted((self.base_dir / "lang").glob("*.json"))[:100]:
            try:
                st = p.stat()
                out.append(("/" + p.name, st.st_mtime_ns, st.st_size))
            except OSError:
                continue
        for folder, pattern in (("lang", "*.json"), ("screens", "*.ans"), (".", "menus.json")):
            try:
                for p in sorted((root / folder).glob(pattern))[:2000]:
                    st = p.stat()
                    out.append((str(p.relative_to(root)), st.st_mtime_ns, st.st_size))
            except OSError:
                continue
        return tuple(out)

    def reload(self) -> "Theme":
        """Das Theme neu von der Platte lesen und die Ergänzungen der Plugins wieder einsetzen. Wirft bei kaputten Dateien."""
        fresh = Theme(self.base_dir, self.name)
        fresh.adopt(self._plugin_log)
        return fresh

    def adopt(self, plugin_log: List[tuple]) -> None:
        """Ergänzungen von Plugins übernehmen."""
        for entry in list(plugin_log):
            if entry[0] == "lang":
                self.add_lang(entry[1], entry[2])
            else:
                try:
                    self.add_menu_item(entry[1], dict(entry[2]))
                except ValueError:
                    self._plugin_log.append(entry)            # Taste inzwischen vergeben: ohne den Punkt, bis sie wieder frei ist

    def _placed(self, action: str) -> bool:
        """Steht die Aktion schon in einem Punkt aus den Menü-Dateien (nicht von einem Plugin)?"""
        from .menus import spec_names
        own = {mid: {"items": [i for i in m.get("items", []) if not any(i is p for p in self._plugin_items)]}
               for mid, m in self._menus.items()}
        # nur Plugin-Aktionen (<plugin>.<name>): eingebaute wie „back“ dürfen mehrfach vorkommen
        return "." in action and action in spec_names(own)

    def add_menu_item(self, menu_id: str, item: Dict[str, Any]) -> None:
        menu = self._menus.get(menu_id)
        if menu is None:
            raise ValueError("unknown menu: %s" % menu_id)
        if any(i["key"].upper() == item["key"].upper() for i in menu["items"]):
            raise ValueError("hotkey %s already used in menu %s" % (item["key"], menu_id))
        if self._placed(item.get("action", "")):                    # der Sysop hat die Aktion selbst eingetragen
            self._plugin_log.append(("item", menu_id, dict(item)))   # nimmt er sie wieder heraus, kommt der Punkt zurück
            return
        items = menu["items"]
        if items and items[-1].get("action") in ("back", "logout"):     # Zurück/Auflegen bleibt unten
            items.insert(len(items) - 1, item)
        else:
            items.append(item)
        self._plugin_items.append(item)
        self._plugin_log.append(("item", menu_id, dict(item)))

    def t(self, lang: str, key: str, /, **kw: Any) -> str:
        text = (self._lang.get(lang, {}).get(key) or self._lang.get(self.fallback(lang), {}).get(key)
                or self._lang.get("en", {}).get(key) or key)
        if kw:
            try:
                return text.format_map(_Safe(kw))
            except (ValueError, IndexError):
                return text
        return text

    def _variants(self, folder: Path, name: str, lang: Optional[str]) -> List[tuple]:
        """Alle Dateien `name[.lang][.w<Breite>][.v<Nr>].ans` im Ordner als (Breite, Dateiname)."""
        tag = r"\." + re.escape(lang) if lang else ""
        rx = re.compile(r"^%s%s(?:\.w(\d{1,4}))?(?:\.v(\d{1,3}))?\.ans$" % (re.escape(name), tag))
        out = []
        try:
            for p in folder.iterdir():
                m = rx.match(p.name)
                if m and p.is_file():
                    out.append((int(m.group(1) or 0), p.name))
        except OSError:
            return []
        return sorted(out)[:200]

    @staticmethod
    def _choose(matches: List[tuple], width: int, rng: Any) -> str:
        """Zur Terminalbreite passende Gruppe (größtes `w<N>` mit N <= Breite, sonst ohne Angabe, sonst das kleinste),
        darin zufällig eine Variante."""
        fitting = [w for w, _ in matches if 0 < w <= width]
        plain = [w for w, _ in matches if w == 0]
        if fitting:
            best = max(fitting)
        elif plain:
            best = 0
        else:
            best = min(w for w, _ in matches)
        return rng.choice([fn for w, fn in matches if w == best])

    def screen(self, name: str, lang: str, width: int = 80) -> Optional[str]:
        """Anzeigedatei suchen. `name.<sprache>.ans` geht vor `name.ans`. Zusätze im Dateinamen: `.w<N>` nur für Terminals ab N Spalten,
        `.v<N>` Varianten, aus denen zufällig gewählt wird, z. B. `welcome.de.w132.v2.ans`."""
        if not SCREEN_NAME.match(name):                      # nie aus dem Ordner „screens“ herauslesen
            return None
        for d in self.dirs:
            folder = d / "screens"
            back = self.fallback(lang)
            for tag in ((lang, None, back) if back != lang else (lang, None)):
                matches = self._variants(folder, name, tag)
                if matches:
                    try:
                        return read_art((folder / self._choose(matches, width, self.rng)).read_bytes())
                    except OSError:
                        continue
        return None

    def levels(self) -> List[int]:
        """Stufen, für die es eine Anzeige `sl<Stufe>` gibt."""
        found = set()
        for d in self.dirs:
            try:
                for p in (d / "screens").iterdir():
                    m = re.match(r"^sl(\d{1,3})(?:\.[a-z]{2})?(?:\.w\d{1,4})?(?:\.v\d{1,3})?\.ans$", p.name)
                    if m:
                        found.add(int(m.group(1)))
            except OSError:
                continue
        return sorted(found)
