"""Verwaltung der Themes und Sprachen für die Steuer-Oberfläche.

Eigene Themes sind Ordner unter `<instanz>/themes/`, eigene Sprachen Dateien unter `<instanz>/lang/`. Eingebautes wird nie
verändert oder gelöscht.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List

from .config import Config
from .theme import PKG_THEMES, Theme

THEME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
CODE_RE = re.compile(r"^[a-z]{2,3}$")
BUILTIN_LANGS = ("de", "en")


class ThemeStore:
    def __init__(self, base: Path, audit: Callable[[str], None] = lambda _t: None):
        self.base, self.audit = Path(base), audit

    def _cfg(self) -> Config:
        return Config.load(self.base / "config" / "bbs.json")

    def _save(self, cfg: Config) -> None:
        cfg.save(self.base / "config" / "bbs.json")

    def _names(self) -> List[str]:
        found = set()
        for root in (PKG_THEMES, self.base / "themes"):
            if root.is_dir():
                found |= {p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))}
        return sorted(found, key=lambda n: (n != "default", n.lower()))

    def _editing(self) -> str:
        from .gui_menus import MenuStore
        return MenuStore(self.base)._theme_name()

    def _custom_codes(self) -> List[str]:
        return sorted(p.stem for p in (self.base / "lang").glob("*.json") if CODE_RE.match(p.stem) and p.stem not in BUILTIN_LANGS)

    def overview(self) -> Dict[str, Any]:
        cfg, editing = self._cfg(), self._editing()
        themes = []
        for n in self._names():
            own = self.base / "themes" / n
            themes.append({"name": n, "builtin": (PKG_THEMES / n).is_dir(), "own": own.is_dir(),
                           "files": sum(1 for p in own.rglob("*") if p.is_file()) if own.is_dir() else 0,
                           "active": n == cfg.theme, "offered": n == cfg.theme or n in cfg.themes, "editing": n == editing})
        theme = Theme(self.base, "default")
        keys = set(theme._lang.get("en", {}))
        langs = []
        for code in list(BUILTIN_LANGS) + self._custom_codes():
            table = theme._lang.get(code, {})
            langs.append({"code": code, "name": theme.lang_name(code), "builtin": code in BUILTIN_LANGS,
                          "fallback": "" if code in BUILTIN_LANGS else theme.fallback(code),
                          "done": len(keys & set(table)), "total": len(keys),
                          "offered": code in cfg.languages, "default": code == cfg.default_lang})
        return {"themes": themes, "languages": langs, "ask_theme": cfg.ask_theme}

    # -- Themes
    def theme_create(self, name: str, copy_from: str = "") -> Dict[str, Any]:
        name = str(name).strip().lower()
        if not THEME_RE.match(name):
            raise ValueError("Der Name darf nur Kleinbuchstaben, Ziffern, - und _ enthalten (höchstens 31 Zeichen).")
        if name in self._names():
            raise ValueError("Ein Theme mit diesem Namen gibt es schon.")
        if copy_from and copy_from not in self._names():
            raise ValueError("Das Vorlage-Theme gibt es nicht.")
        target = self.base / "themes" / name
        target.mkdir(parents=True)
        for src in (PKG_THEMES / copy_from, self.base / "themes" / copy_from) if copy_from and copy_from != "default" else (
                (self.base / "themes" / "default",) if copy_from == "default" else ()):
            if src.is_dir():                                    # erst das eingebaute, dann die eigenen Änderungen darüber
                shutil.copytree(src, target, dirs_exist_ok=True, symlinks=False, ignore=shutil.ignore_patterns("*.bak", "__pycache__"))
        self.audit("created theme %s%s" % (name, (" from " + copy_from) if copy_from else ""))
        return {"ok": True, "message": "Theme „%s“ angelegt." % name}

    def theme_delete(self, name: str) -> Dict[str, Any]:
        cfg = self._cfg()
        target = self.base / "themes" / str(name)
        if name not in self._names() or not target.is_dir() or target.is_symlink():
            raise ValueError("Dieses Theme kann nicht gelöscht werden.")
        if name == cfg.theme:
            raise ValueError("Das aktive Theme kann nicht gelöscht werden. Zuerst ein anderes aktivieren.")
        trash = self.base / "data" / "trash"
        trash.mkdir(parents=True, exist_ok=True)
        dest, n = trash / ("theme-%s" % name), 1
        while dest.exists():
            n += 1
            dest = trash / ("theme-%s-%d" % (name, n))
        shutil.move(str(target), str(dest))
        if name in cfg.themes and not (PKG_THEMES / name).is_dir():
            cfg.themes.remove(name)
            self._save(cfg)
        self.audit("deleted theme %s (moved to %s)" % (name, dest.name))
        return {"ok": True, "message": "Theme „%s“ gelöscht. Eine Kopie liegt in data/trash/%s." % (name, dest.name)}

    def theme_set(self, name: str, what: str, on: bool = True) -> Dict[str, Any]:
        if name not in self._names():
            raise ValueError("Dieses Theme gibt es nicht.")
        cfg = self._cfg()
        if what == "edit":
            (self.base / "themes" / name).mkdir(parents=True, exist_ok=True)
            (self.base / "data").mkdir(parents=True, exist_ok=True)
            (self.base / "data" / "gui_theme").write_text(name, encoding="utf-8")
            return {"ok": True, "message": "Menüs, ANSI-Editor und Texte bearbeiten jetzt „%s“." % name}
        if what == "active":
            cfg.theme = name
            message = "„%s“ ist jetzt das aktive Theme. Nach einem Neustart der BBS gilt es." % name
        elif what == "offer":
            cfg.themes = [t for t in cfg.themes if t != name] + ([name] if on else [])
            message = "Auswahl gespeichert. Nach einem Neustart der BBS gilt sie."
        else:
            raise ValueError("Unbekannte Aktion")
        self._save(cfg)
        self.audit("theme %s: %s %s" % (name, what, on))
        return {"ok": True, "message": message}

    # -- Sprachen
    def language_create(self, code: str, title: str, fallback: str = "en") -> Dict[str, Any]:
        code, title = str(code).strip().lower(), str(title).strip()
        if not CODE_RE.match(code):
            raise ValueError("Das Kürzel sind zwei oder drei Kleinbuchstaben, zum Beispiel fr oder nl.")
        if code in BUILTIN_LANGS or code in self._custom_codes():
            raise ValueError("Diese Sprache gibt es schon.")
        if not 1 <= len(title) <= 30 or any(ord(c) < 32 or c == "|" for c in title):
            raise ValueError("Bitte einen Namen mit höchstens 30 Zeichen angeben.")
        if fallback not in BUILTIN_LANGS:
            raise ValueError("Fehlende Texte können nur aus Deutsch oder Englisch kommen.")
        (self.base / "lang").mkdir(parents=True, exist_ok=True)
        (self.base / "lang" / (code + ".json")).write_text(
            json.dumps({"_name": title, "_fallback": fallback}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.audit("created language %s" % code)
        return {"ok": True, "message": "Sprache „%s“ angelegt. Übersetze sie unter Texte und biete sie dann an." % title}

    def language_delete(self, code: str) -> Dict[str, Any]:
        if code not in self._custom_codes():
            raise ValueError("Nur eigene Sprachen können gelöscht werden.")
        cfg = self._cfg()
        if code == cfg.default_lang:
            raise ValueError("Die Standardsprache kann nicht gelöscht werden.")
        trash = self.base / "data" / "trash"
        trash.mkdir(parents=True, exist_ok=True)
        dest, n = trash / ("lang-%s.json" % code), 1
        while dest.exists():
            n += 1
            dest = trash / ("lang-%s-%d.json" % (code, n))
        shutil.move(str(self.base / "lang" / (code + ".json")), str(dest))
        if code in cfg.languages:
            cfg.languages.remove(code)
            self._save(cfg)
        self.audit("deleted language %s" % code)
        return {"ok": True, "message": "Sprache gelöscht. Eine Kopie liegt in data/trash/%s." % dest.name}

    def language_set(self, code: str, what: str, on: bool = True) -> Dict[str, Any]:
        if code not in BUILTIN_LANGS and code not in self._custom_codes():
            raise ValueError("Diese Sprache gibt es nicht.")
        cfg = self._cfg()
        if what == "offer":
            cfg.languages = [l for l in cfg.languages if l != code] + ([code] if on else [])
            if not cfg.languages:
                raise ValueError("Mindestens eine Sprache muss angeboten werden.")
            if cfg.default_lang not in cfg.languages:
                raise ValueError("Die Standardsprache muss angeboten bleiben.")
        elif what == "default":
            cfg.default_lang = code
            if code not in cfg.languages:
                cfg.languages.append(code)
        else:
            raise ValueError("Unbekannte Aktion")
        self._save(cfg)
        self.audit("language %s: %s %s" % (code, what, on))
        return {"ok": True, "message": "Gespeichert. Nach einem Neustart der BBS gilt es."}
