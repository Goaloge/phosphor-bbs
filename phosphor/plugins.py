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
oneliner_added(session, text), message_received(area, message_id, subject), netmail_received(to_user, subject),
file_received(area, name, file_id), download(session, file_id, name).

Pakete (Ordner mit `plugin.json`, siehe docs „Plugins entwickeln“) bekommen statt `session` ein `Call`-Objekt.
"""
from __future__ import annotations

import asyncio
import importlib.util
import inspect
import json
import logging
import sys
import types
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import points
from . import pluginpkg
from .menus import ACTIONS, LogoutRequest
from .pluginapi import Bbs, Call, public_user
from .pluginpkg import API_VERSION, BUILTIN_DIR, NAME_RE
from .telnet import Disconnected

log = logging.getLogger("phosphor.plugins")
EVENTS = {"startup", "shutdown", "login", "logout", "user_registered", "message_posted",
          "mail_sent", "file_uploaded", "oneliner_added", "message_received", "netmail_received", "file_received", "download"}
HOOK_TIMEOUT = 30.0


class PluginError(Exception):
    pass


class PluginAPI:
    """Das Objekt, das `setup(api)` bekommt."""

    def __init__(self, manager: "PluginManager", name: str, settings: Dict[str, Any],
                 manifest: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        self._m = manager
        self.manifest, self.path, self.packaged = manifest or {}, path, bool(manifest)
        self.network_allowed = bool(settings.get("_network"))
        self.notes: List[str] = []
        self.timers: List[Tuple[float, Callable]] = []
        self.bbs = Bbs(self)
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

    @property
    def data_dir(self) -> Path:
        """Eigener Ordner für Dateien des Plugins (`data/plugins/<name>/`), Teil der Sicherung."""
        d = self._m.server.base_dir / "data" / "plugins" / self.name
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def run_blocking(self, fn: Callable, *args: Any) -> Any:
        """Langsames (Netz, große Dateien) in einem Nebenfaden ausführen, damit die BBS weiterläuft."""
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    def every(self, minutes: float = 0, seconds: float = 0):
        """Wiederkehrende Aufgabe, solange die BBS läuft."""
        wait = max(1.0, minutes * 60 + seconds)

        def deco(fn: Callable) -> Callable:
            self.timers.append((wait, fn))
            return fn
        return deco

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
                    return await fn(Call(s, self) if self.packaged else s, arg)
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
        try:
            self._m.server.theme.add_menu_item(menu_id, {"key": key, "text": text, "action": action, "level": level})
        except ValueError as exc:
            if not self.packaged:
                raise
            self.notes.append("Menüpunkt %s nicht eingefügt (%s). Die Aktion %s kann auf eine andere Taste gelegt werden."
                              % (key, exc, action))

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
        self._tasks: List["asyncio.Task"] = []
        self._pending: set = set()

    def load_all(self) -> None:
        for name in self.server.config.plugins_enabled:
            self.load(name)
        self.write_status()

    def load(self, name: str) -> bool:
        try:
            if not NAME_RE.match(name):
                raise PluginError("invalid plugin name")
            path = pluginpkg.find(self.server.base_dir, name)
            if path is None:
                raise PluginError("plugin file %s.py not found" % name)
            manifest = pluginpkg.read(path) if path.is_dir() else None
            if manifest and manifest["api"] > API_VERSION:
                raise PluginError("needs plugin API %d, this BBS provides %d" % (manifest["api"], API_VERSION))
            module = self._import(name, path)
            setup = getattr(module, "setup", None)
            if not callable(setup):
                raise PluginError("plugin has no setup(api) function")
            stored = self.server.config.plugins.get(name, {})
            api = PluginAPI(self, name, pluginpkg.settings(manifest, stored) if manifest else stored, manifest,
                            path if manifest else None)
            if manifest:
                for table in sorted((path / "lang").glob("*.json")):
                    api.strings(table.stem, json.loads(table.read_text(encoding="utf-8")))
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

    @staticmethod
    def _import(name: str, path: Path):
        modname = "phosphor_plugin_" + name
        for old in [m for m in sys.modules if m == modname or m.startswith(modname + ".")]:
            del sys.modules[old]
        if path.is_dir():                              # Paket: main.py darf `from . import …` benutzen
            package = types.ModuleType(modname)
            package.__path__ = [str(path)]
            sys.modules[modname] = package
            modname, path = modname + ".main", path / "main.py"
        spec = importlib.util.spec_from_file_location(modname, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[modname] = module
        spec.loader.exec_module(module)
        return module

    def write_status(self) -> None:
        """Für die Steuer-Oberfläche (eigener Prozess): was geladen ist und was nicht."""
        out = {n: {"ok": True, "notes": a.notes, "actions": a.actions} for n, a in self.loaded.items()}
        out.update({n: {"ok": False, "error": e} for n, e in self.errors.items()})
        try:
            path = self.server.base_dir / "data" / "plugins_status.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        except OSError:
            log.warning("plugins_status.json konnte nicht geschrieben werden")

    def start_timers(self) -> None:
        async def loop(api, wait, fn):
            while True:
                await asyncio.sleep(wait)
                try:
                    result = fn()
                    if inspect.isawaitable(result):
                        await asyncio.wait_for(result, HOOK_TIMEOUT)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    api.log.exception("Wiederkehrende Aufgabe fehlgeschlagen")

        for api in self.loaded.values():
            for wait, fn in api.timers:
                self._tasks.append(asyncio.ensure_future(loop(api, wait, fn)))

    def stop_timers(self) -> None:
        for task in self._tasks:
            task.cancel()
        self._tasks = []

    def post(self, event: str, **kw: Any) -> None:
        """Ereignis aus nicht-asynchronem Code (Einlesen der Netzpost) melden."""
        try:
            task = asyncio.get_running_loop().create_task(self.emit(event, **kw))
        except RuntimeError:
            return
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    def _arguments(self, plugin: str, kw: Dict[str, Any]) -> Dict[str, Any]:
        api = self.loaded.get(plugin)
        if api is None or not api.packaged:
            return kw
        out = dict(kw)
        out.pop("server", None)
        if "session" in out:
            s = out.pop("session")
            out["call"] = Call(s, api) if s is not None and hasattr(s, "term") else None
        if "user" in out:
            out["user"] = public_user(out["user"])
        if "area" in out:
            out["area"] = {k: out["area"].get(k) for k in ("id", "tag", "name")}
        return out

    async def emit(self, event: str, **kw: Any) -> None:
        """Ruft alle Hooks eines Ereignisses auf. Fehler einzelner Plugins werden nur protokolliert."""
        if getattr(self, "on_emit", None):
            self.on_emit(event)
        points.on_event(kw.get("session"), event, kw)
        for plugin, fn in list(self.hooks.get(event, [])):
            try:
                result = fn(**self._arguments(plugin, kw))
                if inspect.isawaitable(result):
                    await asyncio.wait_for(result, HOOK_TIMEOUT)
            except (LogoutRequest, Disconnected):
                raise
            except Exception:
                log.exception("Hook %s des Plugins %s fehlgeschlagen", event, plugin)
