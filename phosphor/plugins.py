"""Plugin-System: eigene Menüaktionen, Menüpunkte, Texte, Ereignis-Hooks und Speicher in Python.

Ein Plugin ist eine Datei `<name>.py` in `<instanz>/plugins/` (oder eines der mitgelieferten in
`phosphor/plugins/`) mit einer Funktion `setup(api)`. Geladen wird nur, was in der Konfiguration unter
`plugins_enabled` steht. Plugins sind normaler Python-Code mit allen Rechten des BBS-Prozesses -
nur Plugins aus vertrauenswürdiger Quelle aktivieren!

    def setup(api):
        api.strings("en", {"hello.title": "Hello"})

        @api.action("greet")                       # Menüaktion "<plugin>.greet"
        async def greet(s, arg):
            await s.say("hello.title")
            await s.pause()

        api.menu_item("main", "H", "hello.title", "hello.greet")

        @api.on("login")                           # Hook; sync oder async
        async def on_login(session):
            ...

Ereignisse: startup(server), shutdown(server), login(session), logout(session),
user_registered(session, user), message_posted(session, area, message_id, subject; session ist None bei Posts über das NNTP-Gateway),
mail_sent(session, to_user, subject), file_uploaded(session, file_id, name, status),
oneliner_added(session, text).
"""
from __future__ import annotations

import asyncio
import importlib.util
import inspect
import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .menus import ACTIONS, LogoutRequest
from .telnet import Disconnected

log = logging.getLogger("phosphor.plugins")
EVENTS = {"startup", "shutdown", "login", "logout", "user_registered", "message_posted",
          "mail_sent", "file_uploaded", "oneliner_added"}
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,30}$")
BUILTIN_DIR = Path(__file__).parent / "builtin_plugins"
HOOK_TIMEOUT = 30.0


class PluginError(Exception):
    pass


class PluginAPI:
    """Das Objekt, das `setup(api)` bekommt."""

    def __init__(self, manager: "PluginManager", name: str, settings: Dict[str, Any]):
        self._m = manager
        self.name = name
        self.settings = settings                  # config["plugins"][name]
        self.log = logging.getLogger("phosphor.plugin.%s" % name)
        self.actions: List[str] = []
        self.events: List[str] = []

    @property
    def server(self):
        return self._m.server

    @property
    def db(self):
        return self._m.server.db

    def on(self, event: str, fn: Optional[Callable] = None):
        if event not in EVENTS:
            raise PluginError("unknown event %r (known: %s)" % (event, ", ".join(sorted(EVENTS))))

        def register(f: Callable) -> Callable:
            self._m.hooks.setdefault(event, []).append((self.name, f))
            self.events.append(event)
            return f
        return register(fn) if fn else register

    def action(self, name: str):
        """Registriert die Menüaktion '<plugin>.<name>'; Fehler im Plugin beenden den Anruf nicht."""
        if not NAME_RE.match(name):
            raise PluginError("invalid action name %r" % name)
        full = "%s.%s" % (self.name, name)

        def deco(fn: Callable) -> Callable:
            async def wrapper(s, arg: str):
                try:
                    return await fn(s, arg)
                except (LogoutRequest, Disconnected):
                    raise
                except Exception:
                    self.log.exception("Aktion %s fehlgeschlagen", full)
                    await s.say("plugin.error", name=self.name)
            ACTIONS[full] = wrapper
            self.actions.append(full)
            return fn
        return deco

    def menu_item(self, menu_id: str, key: str, text: str, action: str, level: int = 0) -> None:
        """Fügt einen Menüpunkt hinzu. `text` ist ein Sprachschlüssel (oder Klartext als Rückfall)."""
        self._m.server.theme.add_menu_item(
            menu_id, {"key": key, "text": text, "action": action, "level": level})

    def strings(self, lang: str, table: Dict[str, str]) -> None:
        self._m.server.theme.add_lang(lang, table)

    # Einfacher Schlüssel-Wert-Speicher (JSON), pro Plugin getrennt
    def get(self, key: str, default: Any = None) -> Any:
        raw = self.db.kv_get(self.name, key)
        return default if raw is None else json.loads(raw)

    def set(self, key: str, value: Any) -> None:
        self.db.kv_set(self.name, key, json.dumps(value))

    def delete(self, key: str) -> None:
        self.db.kv_delete(self.name, key)


class PluginManager:
    def __init__(self, server):
        self.server = server
        self.hooks: Dict[str, List[Tuple[str, Callable]]] = {}
        self.loaded: Dict[str, PluginAPI] = {}
        self.errors: Dict[str, str] = {}

    def _find(self, name: str) -> Optional[Path]:
        for d in (self.server.base_dir / "plugins", BUILTIN_DIR):
            p = d / (name + ".py")
            if p.is_file():
                return p
        return None

    def load_all(self) -> None:
        for name in self.server.config.plugins_enabled:
            self.load(name)

    def load(self, name: str) -> bool:
        try:
            if not NAME_RE.match(name):
                raise PluginError("invalid plugin name")
            path = self._find(name)
            if path is None:
                raise PluginError("plugin file %s.py not found" % name)
            spec = importlib.util.spec_from_file_location("phosphor_plugin_" + name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            setup = getattr(module, "setup", None)
            if not callable(setup):
                raise PluginError("plugin has no setup(api) function")
            api = PluginAPI(self, name, self.server.config.plugins.get(name, {}))
            snapshot = {k: list(v) for k, v in self.hooks.items()}
            try:
                setup(api)
            except Exception:
                self.hooks = snapshot                 # halb registrierte Hooks wieder entfernen
                for action in api.actions:
                    ACTIONS.pop(action, None)
                raise
            self.loaded[name] = api
            self.errors.pop(name, None)
            log.info("Plugin geladen: %s (%d Aktionen, %d Hooks)", name, len(api.actions), len(api.events))
            return True
        except Exception as exc:
            self.errors[name] = "%s: %s" % (type(exc).__name__, exc)
            log.exception("Plugin %s konnte nicht geladen werden", name)
            return False

    async def emit(self, event: str, **kw: Any) -> None:
        """Ruft alle Hooks eines Ereignisses auf. Fehler einzelner Plugins werden nur protokolliert."""
        if getattr(self, "on_emit", None):
            self.on_emit(event)
        for plugin, fn in list(self.hooks.get(event, [])):
            try:
                result = fn(**kw)
                if inspect.isawaitable(result):
                    await asyncio.wait_for(result, HOOK_TIMEOUT)
            except (LogoutRequest, Disconnected):
                raise
            except Exception:
                log.exception("Hook %s des Plugins %s fehlgeschlagen", event, plugin)
