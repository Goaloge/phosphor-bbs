"""Plugin-Pakete: `plugin.json` lesen und prüfen, ZIP sicher installieren, Gerüst, Prüfung und Paketbau.

Alles hier liest nur Dateien; kein Plugin-Code wird ausgeführt.
"""
from __future__ import annotations

import ast
import io
import json
import re
import shutil
import stat
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

API_VERSION = 1
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,30}$")
BUILTIN_DIR = Path(__file__).parent / "builtin_plugins"
SETTING_TYPES = ("text", "number", "bool", "choice", "secret")
MAX_ZIP = 2 * 1024 * 1024
MAX_UNPACKED = 10 * 1024 * 1024
MAX_MEMBERS = 300


class ManifestError(ValueError):
    pass


def find(base_dir: Path, name: str) -> Optional[Path]:
    """Ordner-Paket oder einzelne Datei; die Instanz geht vor den mitgelieferten."""
    if not NAME_RE.match(name):
        return None
    for root in (Path(base_dir) / "plugins", BUILTIN_DIR):
        if (root / name / "plugin.json").is_file():
            return root / name
        if (root / (name + ".py")).is_file():
            return root / (name + ".py")
    return None


def names(base_dir: Path) -> List[str]:
    found = set()
    for root in (Path(base_dir) / "plugins", BUILTIN_DIR):
        if root.is_dir():
            for p in root.iterdir():
                name = p.stem if p.suffix == ".py" else p.name
                if NAME_RE.match(name) and ((p.is_dir() and (p / "plugin.json").is_file()) or p.suffix == ".py"):
                    found.add(name)
    return sorted(found)


def screens(base_dir: Path) -> Dict[str, Path]:
    """Bilder der installierten Plugins unter dem Namen, unter dem ein Theme sie ersetzt: `<plugin>-<datei>.ans`."""
    out: Dict[str, Path] = {}
    for name in names(base_dir):
        folder = find(base_dir, name)
        if folder is not None and folder.is_dir():
            for path in sorted((folder / "screens").glob("*.ans")):
                if path.is_file() and not path.is_symlink():
                    out["%s-%s" % (name, path.name)] = path
    return out


def actions(base_dir: Path, enabled: List[str]) -> Dict[str, str]:
    """Menüaktionen der eingeschalteten Plugins (Aktion -> Plugin), so wie die BBS sie beim letzten Start in
    `data/plugins_status.json` gemeldet hat. Für Prüfer außerhalb der BBS: es wird kein Plugin-Code ausgeführt."""
    try:
        status = json.loads((Path(base_dir) / "data" / "plugins_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: Dict[str, str] = {}
    for name, state in (status.items() if isinstance(status, dict) else []):
        listed = state.get("actions") if isinstance(state, dict) else None
        if name not in enabled or not isinstance(listed, list) or find(base_dir, name) is None:
            continue
        for full in listed:
            head, _, tail = str(full).partition(".")
            if head == name and NAME_RE.match(tail):
                out[str(full)] = name
    return out


def parse(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ManifestError("plugin.json muss ein Objekt sein")
    name, api = data.get("name"), data.get("api")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ManifestError("name: Kleinbuchstaben, Ziffern und _, beginnend mit einem Buchstaben")
    if not isinstance(api, int) or isinstance(api, bool) or api < 1:
        raise ManifestError("api: die Schnittstellen-Version als Zahl, zurzeit %d" % API_VERSION)
    seen = set()
    for s in data.get("settings", []):
        if not isinstance(s, dict) or not re.match(r"^[a-z][a-z0-9_]{0,30}$", str(s.get("key", ""))) or s["key"] in seen:
            raise ManifestError("settings: jeder Eintrag braucht einen eigenen key aus Kleinbuchstaben")
        seen.add(s["key"])
        if s.get("type", "text") not in SETTING_TYPES:
            raise ManifestError("settings.%s: unbekannter Typ (erlaubt: %s)" % (s["key"], ", ".join(SETTING_TYPES)))
        if s.get("type") == "choice" and not s.get("choices"):
            raise ManifestError("settings.%s: choices fehlt" % s["key"])
    return data


def read(path: Path) -> Dict[str, Any]:
    """Angaben eines Plugins; einzelne Dateien bekommen Name und erste Zeile ihrer Beschreibung."""
    path = Path(path)
    if path.is_dir():
        try:
            data = parse(json.loads((path / "plugin.json").read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise ManifestError(str(exc))
        if data["name"] != path.name:
            raise ManifestError("name „%s“ passt nicht zum Ordner „%s“" % (data["name"], path.name))
        return data
    try:
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    except (OSError, SyntaxError, ValueError):
        doc = ""
    return {"name": path.stem, "api": 0, "description": doc.strip().split("\n")[0]}


def text(value: Any, lang: str = "de") -> str:
    """Ein Feld, das Text oder {"de": …, "en": …} sein darf."""
    if isinstance(value, dict):
        value = value.get(lang) or value.get("en") or next(iter(value.values()), "")
    return str(value or "")[:500]


def coerce(spec: Dict[str, Any], value: Any) -> Any:
    kind = spec.get("type", "text")
    if kind == "bool":
        return value in (True, "true", "1", 1)
    if kind == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ManifestError("%s: eine Zahl erwartet" % spec["key"])
        return int(number) if number == int(number) else number
    value = str(value)[:500]
    if kind == "choice" and value not in [str(c) for c in spec.get("choices", [])]:
        raise ManifestError("%s: nicht unter den Möglichkeiten" % spec["key"])
    return value


def settings(manifest: Dict[str, Any], stored: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(stored or {})
    for s in manifest.get("settings", []):
        out.setdefault(s["key"], s.get("default", False if s.get("type") == "bool" else ""))
    return out


def install(base_dir: Path, blob: bytes) -> Dict[str, Any]:
    """ZIP nach `plugins/<name>/` entpacken. Pfade außerhalb, Verknüpfungen und übergroße Archive werden abgelehnt."""
    if len(blob) > MAX_ZIP:
        raise ManifestError("Die Datei ist größer als 2 MB.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        raise ManifestError("Das ist keine ZIP-Datei.")
    members = [i for i in archive.infolist() if not i.is_dir()]
    if len(members) > MAX_MEMBERS or sum(i.file_size for i in members) > MAX_UNPACKED:
        raise ManifestError("Das Archiv ist zu groß.")
    paths = []
    for info in members:
        parts = info.filename.split("/")
        if ("\\" in info.filename or info.filename.startswith("/") or any(p in ("", ".", "..") or ":" in p for p in parts)
                or stat.S_ISLNK(info.external_attr >> 16)):
            raise ManifestError("Unzulässiger Pfad im Archiv: %s" % info.filename[:80])
        paths.append(parts)
    top = {p[0] for p in paths}
    strip = 1 if len(top) == 1 and all(len(p) > 1 for p in paths) else 0
    files = {"/".join(p[strip:]): i for p, i in zip(paths, members)}
    if "plugin.json" not in files or "main.py" not in files:
        raise ManifestError("plugin.json oder main.py fehlt.")
    try:
        manifest = parse(json.loads(archive.read(files["plugin.json"]).decode("utf-8")))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ManifestError(str(exc))
    if manifest["api"] > API_VERSION:
        raise ManifestError("Braucht Schnittstelle %d, diese BBS hat %d." % (manifest["api"], API_VERSION))
    target = Path(base_dir) / "plugins" / manifest["name"]
    if target.exists() or (Path(base_dir) / "plugins" / (manifest["name"] + ".py")).exists():
        raise ManifestError("Ein Plugin „%s“ gibt es schon. Zuerst entfernen." % manifest["name"])
    tmp = target.with_name("_install_" + manifest["name"])
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        for rel, info in files.items():
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(info))
        tmp.rename(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return manifest


# --- Werkzeuge für Entwickler ------------------------------------------------
TEMPLATE_MAIN = '''def setup(api):
    @api.action("show")
    async def show(call, arg):
        await call.say("{name}.hello", who=call.user.handle)
        await call.pause()

    api.menu_item("main", "Z", "{name}.title", "{name}.show")
'''


def new(folder: Path, name: str) -> Path:
    if not NAME_RE.match(name):
        raise ManifestError("Name: Kleinbuchstaben, Ziffern und _, beginnend mit einem Buchstaben.")
    target = Path(folder) / name
    if target.exists():
        raise ManifestError("%s gibt es schon." % target)
    (target / "lang").mkdir(parents=True)
    (target / "screens").mkdir()
    manifest = {"name": name, "title": {"de": name.capitalize(), "en": name.capitalize()}, "version": "0.1.0", "api": API_VERSION,
                "author": "", "license": "MIT", "description": {"de": "Neue Erweiterung.", "en": "New extension."},
                "uses": [], "requires": [], "settings": []}
    (target / "plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (target / "main.py").write_text(TEMPLATE_MAIN.format(name=name), encoding="utf-8")
    for lang, hello in (("de", "|10Hallo |15{who}|10!"), ("en", "|10Hello |15{who}|10!")):
        (target / "lang" / (lang + ".json")).write_text(json.dumps(
            {name + ".title": name.capitalize(), name + ".hello": hello}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (target / "README.md").write_text("# %s\n\nPrüfen: `phosphor plugin check .`\n" % name.capitalize(), encoding="utf-8")
    return target


def check(path: Path) -> List[str]:
    """Liste der Probleme; leer = in Ordnung."""
    path = Path(path).resolve()
    if not (path / "plugin.json").is_file():
        return ["plugin.json fehlt"]
    try:
        manifest = read(path)
    except ManifestError as exc:
        return [str(exc)]
    problems = []
    name = manifest["name"]
    if manifest["api"] > API_VERSION:
        problems.append("Braucht Schnittstelle %d, hier ist %d." % (manifest["api"], API_VERSION))
    for field in ("version", "author", "license", "description"):
        if not manifest.get(field):
            problems.append("plugin.json: %s fehlt" % field)
    for source in path.rglob("*.py"):
        try:
            compile(source.read_text(encoding="utf-8"), str(source), "exec")
        except (SyntaxError, ValueError, UnicodeDecodeError) as exc:
            problems.append("%s: %s" % (source.name, exc))
    if not (path / "main.py").is_file():
        problems.append("main.py fehlt")
    tables = {}
    for lang in ("de", "en"):
        try:
            tables[lang] = json.loads((path / "lang" / (lang + ".json")).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append("lang/%s.json fehlt oder ist kaputt" % lang)
            tables[lang] = {}
    for key in sorted(set(tables["de"]) ^ set(tables["en"])):
        problems.append("Text „%s“ gibt es nur in einer Sprache" % key)
    for key in sorted(set(tables["de"]) | set(tables["en"])):
        if not key.startswith(name + "."):
            problems.append("Textschlüssel „%s“ muss mit „%s.“ beginnen" % (key, name))
    return problems


def pack(path: Path, out: Path) -> Path:
    path = Path(path).resolve()
    problems = [p for p in check(path) if "fehlt" not in p or p.startswith(("main.py", "plugin.json fehlt"))]
    if problems:
        raise ManifestError("; ".join(problems))
    manifest = read(path)
    dest = Path(out) / ("%s-%s.zip" % (manifest["name"], re.sub(r"[^0-9A-Za-z_.-]", "", str(manifest.get("version", "0")))))
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        for p in sorted(path.rglob("*")):
            rel = p.relative_to(path)
            if p.is_file() and not p.is_symlink() and "__pycache__" not in rel.parts and not rel.name.startswith(".") and p.suffix != ".zip":
                archive.write(p, "%s/%s" % (manifest["name"], rel.as_posix()))
    return dest
