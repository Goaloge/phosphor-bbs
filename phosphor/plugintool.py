"""`phosphor plugin new|check|pack|test`: Werkzeuge für Entwickler von Erweiterungen."""
from __future__ import annotations

import asyncio
import secrets
import shutil
import tempfile
from pathlib import Path

from . import pluginpkg


async def _serve(folder: Path, name: str, port: int) -> int:
    from . import auth
    from .config import Config
    from .server import BBSServer
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "bbs"
        shutil.copytree(folder, base / "plugins" / name, ignore=shutil.ignore_patterns("__pycache__", ".*", "*.zip"))
        server = BBSServer(base, Config(host="127.0.0.1", port=port, plugins_enabled=[name]))
        await server.start()
        try:
            if name in server.plugins.errors:
                print("Plugin nicht geladen: " + server.plugins.errors[name])
                return 1
            api = server.plugins.loaded[name]
            password = secrets.token_hex(4)
            server.db.create_user("tester", auth.hash_password(password), level=200)
            for note in api.notes:
                print("Hinweis: " + note)
            print("Geladen: %s. Aktionen: %s" % (name, ", ".join(api.actions) or "keine"))
            print("Wegwerf-BBS läuft:  telnet 127.0.0.1 %d" % server.port)
            print("Anmelden als:       tester / %s" % password)
            print("Beenden mit Strg-C. Nach Änderungen neu starten.")
            while True:
                await asyncio.sleep(3600)
        finally:
            await server.stop()
            server.db.close()


def run(tool: str, target: str, port: int = 0) -> int:
    try:
        if tool == "new":
            folder = pluginpkg.new(Path.cwd(), target)
            print("Angelegt: %s" % folder)
            return 0
        folder = Path(target).resolve()
        if tool == "check":
            problems = pluginpkg.check(folder)
            for p in problems:
                print("- " + p)
            print("In Ordnung." if not problems else "%d Hinweis(e)." % len(problems))
            return 1 if problems else 0
        if tool == "pack":
            print("Paket: %s" % pluginpkg.pack(folder, Path.cwd()))
            return 0
        name = pluginpkg.read(folder)["name"]
        try:
            return asyncio.run(_serve(folder, name, port or 2399))
        except KeyboardInterrupt:
            return 0
    except (pluginpkg.ManifestError, OSError) as exc:
        print("Fehler: %s" % exc)
        return 1
