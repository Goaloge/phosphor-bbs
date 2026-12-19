"""Seite „Erweiterungen“: Plugins auflisten, ein- und ausschalten, einstellen, installieren, entfernen. Führt keinen Plugin-Code aus."""
from __future__ import annotations

import base64
import binascii
import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict

from . import pluginpkg
from .config import Config


class PluginStore:
    def __init__(self, base: Path, audit: Callable[[str], None] = lambda _t: None):
        self.base, self.audit = Path(base), audit

    def _cfg(self) -> Config:
        return Config.load(self.base / "config" / "bbs.json")

    def _save(self, cfg: Config) -> None:
        cfg.save(self.base / "config" / "bbs.json")

    def _manifest(self, name: str):
        path = pluginpkg.find(self.base, name)
        if path is None:
            raise ValueError("Dieses Plugin gibt es nicht.")
        return path, pluginpkg.read(path)

    def overview(self) -> Dict[str, Any]:
        cfg = self._cfg()
        try:
            status = json.loads((self.base / "data" / "plugins_status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            status = {}
        out = []
        for name in pluginpkg.names(self.base):
            path = pluginpkg.find(self.base, name)
            try:
                m, broken = pluginpkg.read(path), ""
            except pluginpkg.ManifestError as exc:
                m, broken = {"name": name, "api": 0}, str(exc)
            stored = cfg.plugins.get(name) or {}
            values = pluginpkg.settings(m, stored)
            fields = [{"key": s["key"], "type": s.get("type", "text"), "label": pluginpkg.text(s.get("label") or s["key"]),
                       "choices": [str(c) for c in s.get("choices", [])],
                       "value": "" if s.get("type") == "secret" else values.get(s["key"]),
                       "stored": bool(values.get(s["key"])) if s.get("type") == "secret" else False}
                      for s in m.get("settings", [])]
            state = status.get(name, {})
            out.append({"name": name, "title": pluginpkg.text(m.get("title") or name), "version": str(m.get("version", "")),
                        "author": pluginpkg.text(m.get("author")), "license": pluginpkg.text(m.get("license")),
                        "description": pluginpkg.text(m.get("description")), "uses": [str(u) for u in m.get("uses", [])][:10],
                        "requires": [str(r) for r in m.get("requires", [])][:20], "api": m.get("api", 0),
                        "builtin": pluginpkg.BUILTIN_DIR in path.parents, "enabled": name in cfg.plugins_enabled,
                        "settings": fields, "network": bool(stored.get("_network")),
                        "error": broken or state.get("error", ""), "notes": state.get("notes", [])})
        return {"plugins": out}

    def enable(self, name: str, on: bool) -> Dict[str, Any]:
        self._manifest(name)
        cfg = self._cfg()
        cfg.plugins_enabled = [p for p in cfg.plugins_enabled if p != name] + ([name] if on else [])
        self._save(cfg)
        self.audit("plugin %s %s" % (name, "enabled" if on else "disabled"))
        return {"ok": True, "message": "Gespeichert. Nach einem Neustart der BBS gilt es."}

    def settings(self, name: str, values: Dict[str, Any], network: bool) -> Dict[str, Any]:
        _path, m = self._manifest(name)
        cfg = self._cfg()
        stored = dict(cfg.plugins.get(name) or {})
        for spec in m.get("settings", []):
            key = spec["key"]
            if key not in values or (spec.get("type") == "secret" and values[key] == ""):
                continue                                                # leeres Geheimnis: das gespeicherte bleibt
            stored[key] = pluginpkg.coerce(spec, values[key])
        stored["_network"] = bool(network)
        cfg.plugins[name] = stored
        self._save(cfg)
        self.audit("plugin %s settings saved (network posting: %s)" % (name, bool(network)))
        return {"ok": True, "message": "Einstellungen gespeichert. Nach einem Neustart der BBS gelten sie."}

    def install(self, data: str) -> Dict[str, Any]:
        try:
            blob = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Die Datei kam nicht vollständig an.")
        m = pluginpkg.install(self.base, blob)
        cfg = self._cfg()
        if m["name"] in cfg.plugins_enabled:                            # neu Installiertes ist immer aus
            cfg.plugins_enabled.remove(m["name"])
            self._save(cfg)
        self.audit("plugin %s installed" % m["name"])
        return {"ok": True, "message": "„%s“ installiert. Es ist noch ausgeschaltet." % pluginpkg.text(m.get("title") or m["name"])}

    def remove(self, name: str) -> Dict[str, Any]:
        path, _m = self._manifest(name)
        if pluginpkg.BUILTIN_DIR in path.parents:
            raise ValueError("Mitgelieferte Plugins lassen sich nicht entfernen, nur ausschalten.")
        trash = self.base / "data" / "trash"
        trash.mkdir(parents=True, exist_ok=True)
        dest, n = trash / ("plugin-" + path.name), 1
        while dest.exists():
            n += 1
            dest = trash / ("plugin-%d-%s" % (n, path.name))
        shutil.move(str(path), str(dest))
        cfg = self._cfg()
        if name in cfg.plugins_enabled:
            cfg.plugins_enabled.remove(name)
            self._save(cfg)
        self.audit("plugin %s removed" % name)
        return {"ok": True, "message": "Entfernt. Eine Kopie liegt in data/trash/."}
