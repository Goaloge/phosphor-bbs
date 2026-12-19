#!/usr/bin/env python3
"""Erzeugt Notizen für den Obsidian-Vault aus dem Code (Module, Tests, Schema, Konfiguration, Menüs ...).

Aufruf (im Projektordner):  python3 tools/vault_doku.py [Vault-Ordner]
Standard: ~/Documents/Brain/Phosphor BBS. Liest nur Quelltext per ast, führt keinen Projektcode außer dem Anlegen
einer leeren Datenbank im Temp-Ordner aus. Handgeschriebene Notizen im Vault werden nicht angefasst.
"""
import os, sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parent.parent
_VAULT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Documents" / "Brain" / "Phosphor BBS"
import ast, sys, re, json, os
from pathlib import Path
ROOT = _ROOT
VAULT = _VAULT
PKG = ROOT / "phosphor"

def first_line(doc):
    if not doc: return ""
    return doc.strip().splitlines()[0].strip()

def sig(fn):
    a = fn.args
    parts = []
    pos = a.posonlyargs + a.args
    defaults = [None]*(len(pos)-len(a.defaults)) + list(a.defaults)
    for arg, d in zip(pos, defaults):
        s = arg.arg
        if arg.annotation is not None: s += ": " + ast.unparse(arg.annotation)
        if d is not None: s += "=" + ast.unparse(d)
        parts.append(s)
    if a.vararg: parts.append("*" + a.vararg.arg)
    for arg, d in zip(a.kwonlyargs, a.kw_defaults):
        s = arg.arg
        if arg.annotation is not None: s += ": " + ast.unparse(arg.annotation)
        if d is not None: s += "=" + ast.unparse(d)
        parts.append(s)
    if a.kwarg: parts.append("**" + a.kwarg.arg)
    r = ""
    if fn.returns is not None: r = " -> " + ast.unparse(fn.returns)
    return "(" + ", ".join(parts) + ")" + r

def decos(fn):
    out = []
    for d in fn.decorator_list:
        try: out.append(ast.unparse(d))
        except Exception: pass
    return out

def esc(s): return s.replace("|", "\\|")

def module_note(path, kind):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    name = path.stem
    mdoc = ast.get_docstring(tree) or ""
    lines = src.count("\n") + 1
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level >= 1:
            if n.module: imports.add(n.module.split(".")[0])
            else:
                for a in n.names: imports.add(a.name)
    out = ["---", "tags: [projekt, phosphor-bbs, modul]", "datei: %s" % path.relative_to(ROOT), "zeilen: %d" % lines, "---", "# %s" % name, "",
           "Zurück zu [[Module]] · [[Phosphor BBS]]", ""]
    out.append("**Datei:** `%s` (%d Zeilen)" % (path.relative_to(ROOT), lines))
    if mdoc: out += ["", "**Zweck:** " + mdoc.strip().replace("\n", " ")]
    if imports:
        out += ["", "**Nutzt:** " + ", ".join("[[%s]]" % i for i in sorted(imports) if (PKG / (i + ".py")).exists())]
    consts = []
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id.isupper():
            try: v = ast.unparse(n.value)
            except Exception: v = "…"
            consts.append((n.targets[0].id, v[:90].replace("\n", " "), n.lineno))
    if consts:
        out += ["", "## Konstanten", ""]
        for c, v, ln in consts: out.append("- `%s` = `%s` (Zeile %d)" % (c, esc(v), ln))
    funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if funcs:
        out += ["", "## Funktionen", ""]
        for f in funcs:
            ds = decos(f)
            tag = ""
            for d in ds:
                if d.startswith(("action", "admin")): tag = "  ⟵ Menüaktion `%s`" % re.sub(r"^(action|admin)\((.*)\)$", r"\2", d).strip("'\"")
            out.append("- `%s%s%s` (Zeile %d)%s%s" % ("async " if isinstance(f, ast.AsyncFunctionDef) else "", f.name, esc(sig(f)), f.lineno, tag,
                       (" – " + first_line(ast.get_docstring(f))) if ast.get_docstring(f) else ""))
    for c in classes:
        bases = ", ".join(ast.unparse(b) for b in c.bases)
        out += ["", "## Klasse `%s`%s (Zeile %d)" % (c.name, "(%s)" % bases if bases else "", c.lineno)]
        if ast.get_docstring(c): out += ["", ast.get_docstring(c).strip().replace("\n", " ")]
        fields = [n for n in c.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]
        if fields and "dataclass" in " ".join(decos(c)):
            out += ["", "Felder: " + ", ".join("`%s`" % n.target.id for n in fields)]
        methods = [n for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        if methods: out.append("")
        for m in methods:
            out.append("- `%s%s%s` (Zeile %d)%s" % ("async " if isinstance(m, ast.AsyncFunctionDef) else "", m.name, esc(sig(m)), m.lineno,
                       (" – " + first_line(ast.get_docstring(m))) if ast.get_docstring(m) else ""))
    return name, "\n".join(out) + "\n", imports, mdoc, lines, [f.name for f in funcs], [c.name for c in classes]

def test_note(path):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    name = path.stem
    out = ["---", "tags: [projekt, phosphor-bbs, tests]", "datei: %s" % path.relative_to(ROOT), "---", "# %s" % name, "", "Zurück zu [[Tests]]", "",
           "**Datei:** `%s` (%d Zeilen)" % (path.relative_to(ROOT), src.count("\n") + 1)]
    mdoc = ast.get_docstring(tree)
    if mdoc: out += ["", mdoc.strip().replace("\n", " ")]
    n_tests = 0
    for c in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        ms = [m for m in c.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test")]
        out += ["", "## `%s`" % c.name]
        if ast.get_docstring(c): out += ["", ast.get_docstring(c).strip().replace("\n", " ")]
        out.append("")
        for m in ms:
            n_tests += 1
            out.append("- `%s`%s" % (m.name, (" – " + first_line(ast.get_docstring(m))) if ast.get_docstring(m) else ""))
    return name, "\n".join(out) + "\n", n_tests

(VAULT / "Module").mkdir(exist_ok=True)
(VAULT / "Tests").mkdir(exist_ok=True)
mods = {}
for p in sorted(PKG.glob("*.py")):
    if p.name == "__init__.py": continue
    name, text, imports, mdoc, lines, funcs, classes = module_note(p, "m")
    (VAULT / "Module" / (name + ".md")).write_text(text, encoding="utf-8")
    mods[name] = dict(imports=imports, doc=mdoc, lines=lines, funcs=funcs, classes=classes)
# Rückwärtsverweise anhängen
for name, info in mods.items():
    users = sorted(n for n, i in mods.items() if name in i["imports"])
    if users:
        f = VAULT / "Module" / (name + ".md")
        f.write_text(f.read_text(encoding="utf-8") + "\n## Wird genutzt von\n\n" + ", ".join("[[%s]]" % u for u in users) + "\n", encoding="utf-8")
tests = {}
for p in sorted((ROOT / "tests").glob("test_*.py")):
    name, text, n = test_note(p)
    (VAULT / "Tests" / (name + ".md")).write_text(text, encoding="utf-8")
    tests[name] = n
IDX = {"mods": {k: dict(v, imports=sorted(v["imports"])) for k, v in mods.items()}, "tests": tests}
print(len(mods), "Module,", len(tests), "Testdateien,", sum(tests.values()), "Tests")

import tempfile
ROOT = _ROOT
VAULT = _VAULT
PKG = ROOT / "phosphor"
sys.path.insert(0, str(ROOT))
FM = lambda tags: "---\ntags: [projekt, phosphor-bbs, %s]\n---\n" % tags
def w(name, text): (VAULT / name).write_text(text, encoding="utf-8")
def esc(s): return str(s).replace("|", "\\|")

# ---------- Datenbank ----------
from phosphor.db import Database, MIGRATIONS
d = Path(tempfile.mkdtemp()) / "x.db"
db = Database(d)
out = [FM("datenbank"), "# Datenbank-Schema", "", "Zurück zu [[Phosphor BBS]] · Code: [[db]]", "",
       "SQLite (WAL). Version über `PRAGMA user_version`, aktuell **%d** (Migrationen in `MIGRATIONS`, `Database._migrate` läuft unter `BEGIN IMMEDIATE`). "
       "Neue Spalten oder Tabellen nur als neue Migration am Ende anfügen, nie alte ändern." % len(MIGRATIONS), "",
       "Gelöschte Konten bleiben als Zeile mit `pw_hash = '!'` (Name/E-Mail/Ort entfernt), das interne Netzwerk-Konto ist ebenfalls versteckt.", ""]
tables = db.conn.execute("select name,sql from sqlite_master where type='table' and name not like 'sqlite_%' order by name").fetchall()
for t in tables:
    cols = db.conn.execute("PRAGMA table_info(%s)" % t["name"]).fetchall()
    n = len(cols)
    out += ["## `%s`" % t["name"], "", "Spalten: " + ", ".join("`%s` %s%s%s" % (c["name"], c["type"] or "", " PK" if c["pk"] else "", (" =" + str(c["dflt_value"])) if c["dflt_value"] is not None else "") for c in cols), ""]
idx = db.conn.execute("select name,tbl_name from sqlite_master where type='index' and name not like 'sqlite_%' order by name").fetchall()
if idx: out += ["## Indizes", ""] + ["- `%s` auf `%s`" % (i["name"], i["tbl_name"]) for i in idx] + [""]
out += ["## Bedeutung wichtiger Tabellen", "",
        "- `users`: Konten (Stufe `level`, Sprache, Limits, Guthaben, Sperre `locked`)", "- `msg_areas`/`file_areas`: Bereiche, je mit `folder_id` (NULL = oberste Ebene)",
        "- `folders`: Ordnerbaum für beide Arten (`kind` 'm' oder 'f', `parent_id`, `sort`, `read_level`, `acs`)",
        "- `area_groups`: Gruppenbeschränkung; `kind` 'm'/'f' = Bereich, 'dm'/'df' = Ordner", "- `bbs_groups`/`user_groups`: Gruppen und Mitgliedschaft",
        "- `usage`: Tagesverbrauch (Minuten, Download, Nachrichten)", "- `seen_msgid`, `netmail_out`, `file_scan`: FidoNet/TIC-Buchführung", "- `plugin_kv`: Speicher der Plugins", ""]
w("Datenbank.md", "\n".join(out))

# ---------- Config ----------
CFG_DESC = {"bbs_name":"Name der BBS (Banner, Titel)","sysop_name":"Anzeigename des Sysops","host":"Adresse, an die Telnet gebunden wird","port":"Telnet-Port (0 = aus)","max_nodes":"Höchstzahl gleichzeitiger Verbindungen","max_per_ip":"Verbindungen pro IP-Adresse gleichzeitig","default_lang":"Standardsprache (en oder de)","languages":"angebotene Sprachen","theme":"Theme-Name (Ordner in themes/)","allow_new_users":"Selbstregistrierung erlaubt","new_user_level":"Stufe neuer Benutzer","min_password":"Mindestlänge des Passworts","login_attempts":"Anmeldeversuche pro Verbindung","ban_minutes":"Dauer der IP-Sperre","tls_cert":"Pfad zum TLS-Zertifikat (relativ zur Instanz)","tls_key":"Pfad zum TLS-Schlüssel","web_terminal":"Web-Terminal im Browser anbieten","web_admin":"Web-Dashboard (/admin) anbieten","nntp_host":"Bindeadresse des NNTP-Servers","smtp_host":"Bindeadresse des SMTP-Empfangs","smtp_max_kb":"größte erlaubte Mail in KB","relay_port":"Port des SMTP-Relays für ausgehende Mail","relay_user":"Benutzer des Relays","relay_password":"Passwort des Relays (Klartext in der Datei!)","relay_starttls":"STARTTLS beim Relay verwenden"}
src = (PKG / "config.py").read_text(encoding="utf-8")
tree = ast.parse(src)
lines = src.splitlines()
out = [FM("konfiguration"), "# Konfigurationsfelder (`bbs.json`)", "", "Zurück zu [[Konfiguration]] · Code: [[config]]", "",
       "Die Datei enthält nur Abweichungen vom Standard. Unbekannte Felder werden ignoriert. Änderungen gelten nach Neustart (Sysop-Menü `S`→`C` und GUI wirken sofort bzw. starten neu).", "",
       "| Feld | Typ | Standard | Bedeutung |", "|---|---|---|---|"]
for c in tree.body:
    if isinstance(c, ast.ClassDef) and c.name == "Config":
        for n in c.body:
            if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                line = lines[n.lineno - 1]
                cm = line.split("#", 1)[1].strip() if "#" in line else ""
                prev = lines[n.lineno - 2].strip() if n.lineno >= 2 and lines[n.lineno - 2].strip().startswith("#") else ""
                if prev and not cm: cm = prev.lstrip("# ").strip()
                cm = cm or CFG_DESC.get(n.target.id, "")
                out.append("| `%s` | %s | `%s` | %s |" % (n.target.id, esc(ast.unparse(n.annotation)), esc(ast.unparse(n.value)) if n.value is not None else "", esc(cm)))
w("Konfigurationsfelder.md", "\n".join(out) + "\n")

# ---------- Menüs ----------
menus = json.load(open(PKG / "themes/default/menus.json", encoding="utf-8"))
lang_en = json.load(open(PKG / "themes/default/lang/en.json", encoding="utf-8"))
lang_de = json.load(open(PKG / "themes/default/lang/de.json", encoding="utf-8"))
out = [FM("menues"), "# Menüs und Menüaktionen", "", "Zurück zu [[Phosphor BBS]] · Code: [[menus]], [[actions]], [[admin]]", "",
       "Menüs stehen in `phosphor/themes/default/menus.json` und lassen sich in `instance/themes/<name>/menus.json` überschreiben. Ein Eintrag hat `key`, `text` (Sprachschlüssel), `action`, `level` (Mindeststufe) und optional `acs`. "
       "Aktion `goto:<menü>` wechselt das Menü, `<name>:<arg>` ruft eine registrierte Aktion mit Argument auf.", ""]
for mid, m in menus.items():
    out += ["## Menü `%s`" % mid, ""]
    for it in m.get("items", []):
        out.append("- `%s` – %s → `%s`%s%s" % (it["key"], lang_en.get(it["text"], it["text"]).replace("|", "").strip()[:60], it["action"],
                   " (ab Stufe %s)" % it["level"] if it.get("level") else "", " ACS `%s`" % it["acs"] if it.get("acs") else ""))
    out.append("")
reg = []
for p in sorted(PKG.glob("*.py")):
    t = ast.parse(p.read_text(encoding="utf-8"))
    for f in ast.walk(t):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dd in f.decorator_list:
                if isinstance(dd, ast.Call) and getattr(dd.func, "id", "") in ("action", "admin") and dd.args and isinstance(dd.args[0], ast.Constant):
                    ds = ast.get_docstring(f) or ""
                    reg.append((dd.args[0].value, getattr(dd.func, "id"), p.stem, f.name, f.lineno, ds.strip().splitlines()[0] if ds else ""))
out += ["## Alle registrierten Aktionen", "", "`@action` = für alle, `@admin` = nur Stufe 200+.", ""]
for name, kind, mod, fn, ln, ds in sorted(reg):
    out.append("- `%s` (%s) → [[%s]] `%s` Zeile %d%s" % (name, kind, mod, fn, ln, " – " + ds if ds else ""))
w("Menüs und Aktionen.md", "\n".join(out) + "\n")

# ---------- Texte ----------
groups = {}
for k in lang_en: groups.setdefault(k.split(".")[0], []).append(k)
out = [FM("texte"), "# Sprachtexte", "", "Zurück zu [[Phosphor BBS]] · Code: [[theme]]", "",
       "`phosphor/themes/default/lang/en.json` und `de.json`, **%d** Schlüssel (EN) / %d (DE). Beide Dateien müssen dieselben Schlüssel haben. Platzhalter wie `{name}`, Farben als Pipe-Codes (`|00`–`|23`). "
       "Benutzertext wird nie als Farbcode gelesen. Lange Eingabezeilen: Test-Prompts erwarten teils feste Anfänge (z. B. „Number to edit“, „Area number“), Wortlaut nicht ohne Testprüfung ändern." % (len(lang_en), len(lang_de)), "",
       "Fehlen Schlüssel in einer Sprache: ", ", ".join(sorted(set(lang_en) ^ set(lang_de))) or "keine Unterschiede.", "", "## Schlüssel nach Präfix", ""]
for g, ks in sorted(groups.items()): out.append("- `%s.*` (%d)" % (g, len(ks)))
w("Sprachtexte.md", "\n".join(out) + "\n")

# ---------- CLI ----------
m = (PKG / "__main__.py").read_text(encoding="utf-8")
out = [FM("cli"), "# Kommandozeile", "", "Zurück zu [[Phosphor BBS]] · Code: [[__main__]]", "", "Aufruf: `python3 -m phosphor <befehl> [--dir ORDNER]` (Standardordner `instance`).", ""]
for mm in re.finditer(r'sub\.add_parser\("([\w-]+)", help="([^"]+)"\)', m): out.append("- `%s` – %s" % mm.groups())
out += ["", "Optionen: `run --port N --host H`, `gui --port N --no-browser`, `restore <archiv>`, `passwd <name>`, `nodediff <datei>`, `cert --host NAME`."]
w("Kommandozeile.md", "\n".join(out) + "\n")

# ---------- Plugins ----------
p = (PKG / "plugins.py").read_text(encoding="utf-8")
ev = re.search(r"EVENTS = \{(.*?)\}", p, re.S).group(1)
w("Plugin-API.md", FM("plugins") + "# Plugin-API\n\nZurück zu [[Phosphor BBS]] · Code: [[plugins]]\n\n"
  "Ein Plugin ist eine Python-Datei in `instance/plugins/` oder `phosphor/builtin_plugins/` (Namen `[a-z][a-z0-9_]{0,30}`) mit `setup(api)`. Aktiviert über `plugins_enabled` in `bbs.json`, Einstellungen unter `plugins.<name>`.\n\n"
  "**Ereignisse (Hooks, 30 s Zeitlimit, Fehler werden geloggt):** " + ", ".join("`%s`" % x.strip().strip('"') for x in ev.replace("\n", " ").split(",") if x.strip()) + "\n\n"
  "**Menü-Editor (0.71.3):** Die BBS schreibt die registrierten Aktionen nach `data/plugins_status.json`; Oberfläche und `menucheck` lesen sie über `pluginpkg.actions` (kein Plugin-Code). Steht eine Aktion in einem Menü aus den Dateien, lässt `Theme.add_menu_item` den automatischen Punkt weg.\n\n"
  "**API-Objekt:** `api.server`, `api.db`, `api.settings`, `api.log`, `api.on(event)`, `api.action(name)`, `api.menu_item(menu_id, key, text, action, level)`, `api.strings(lang, tabelle)`, `api.get/set/delete(key)` (Speicher in Tabelle `plugin_kv`).\n\n"
  "**Hinweise:** `message_posted` bekommt bei Posts über NNTP `session=None`. Plugins laufen mit allen Rechten des BBS-Prozesses. Mitgeliefert: `hello`, `quote` in `phosphor/builtin_plugins/`.\n")

# ---------- GUI-API ----------
g = (PKG / "gui_admin.py").read_text(encoding="utf-8")
reads = re.search(r"READS = \{(.*?)\}", g, re.S).group(1)
writes = re.search(r"WRITES = \{(.*?)\}", g, re.S).group(1)
cl = lambda s: ", ".join("`%s`" % x.strip().strip('"') for x in re.sub(r"\s+", " ", s).split(",") if x.strip())
w("GUI-Schnittstelle.md", FM("gui") + "# Steuer-GUI: Schnittstelle\n\nZurück zu [[Phosphor BBS]] · Code: [[gui]], [[gui_admin]], `phosphor/gui_static/index.html`\n\n"
  "Start: `python3 -m phosphor gui` (nur 127.0.0.1, Token `?t=` bzw. Header `X-Token`, Host-/Origin-Prüfung, nur JSON-POST, CSP). Die BBS läuft als eigener Prozess (`data/gui.pid`, SIGINT = sauber beenden).\n\n"
  "**GET:** `/` (Seite), `/api/state`, `/api/file?name=`, `/api/log?name=`, `/api/q/<name>` mit Lesenamen: " + cl(reads) + "\n\n"
  "**POST:** `/api/start`, `/api/stop`, `/api/restart`, `/api/config`, `/api/file`, `/api/init`, `/api/backup`, `/api/passwd`, `/api/cert`, `/api/op/<name>` mit Schreibnamen: " + cl(writes) + "\n\n"
  "Reiter der Seite: Start, Benutzer, Gruppen, Bereiche (Ordnerbaum), Einstellungen, FidoNet, Doors, Protokoll, Werkzeuge. Schreibende Aktionen laufen nur aus einer festen Liste, Fehler kommen als `{error, fields}` (HTTP 422 bei Feldfehlern). Audit-Zeilen: `[GUI] ...` in `data/logs/audit.log`.\n")

# ---------- Index: Module und Tests ----------
GROUPS = [("Kern und Sitzung", ["server", "session", "telnet", "terminal", "theme", "menus", "actions", "config", "auth", "__main__"]),
          ("Daten und Zugriff", ["db", "access", "acs", "tree"]), ("Inhalte", ["messages", "files", "chat", "doors", "plugins"]),
          ("Übertragung", ["xfer", "qwk"]), ("Zugänge und Gateways", ["sshd", "web", "nntpd", "mailgw"]),
          ("FidoNet", ["ftn", "binkp", "nodelist", "nodediff", "tic"]), ("Verwaltung und Betrieb", ["admin", "backup", "maintenance", "gui", "gui_admin"])]
seen = set()
out = ["---\ntags: [projekt, phosphor-bbs, index]\n---\n# Module\n\nZurück zu [[Phosphor BBS]]. Jede Notiz listet Funktionen/Klassen mit Zeilennummer, Nutzer und Nutzungen. Erzeugt aus dem Code (siehe [[Werkzeuge]]).\n"]
for gname, ms in GROUPS:
    out.append("## " + gname + "\n")
    for m in ms:
        if m not in IDX["mods"]: continue
        i = IDX["mods"][m]; seen.add(m)
        out.append("- [[%s]] (%d Z.) – %s" % (m, i["lines"], i["doc"].strip().splitlines()[0] if i["doc"] else ""))
    out.append("")
rest = [m for m in IDX["mods"] if m not in seen]
if rest: out += ["## Sonstige\n"] + ["- [[%s]]" % m for m in rest]
(VAULT / "Module.md").write_text("\n".join(out) + "\n", encoding="utf-8")
tl = ["---\ntags: [projekt, phosphor-bbs, index, tests]\n---\n# Tests\n\nZurück zu [[Phosphor BBS]].\n\n**Ausführen** (im Projektordner):\n\n```bash\npython3 -m unittest discover -s tests\npython3 -m unittest discover -s tests -p \"test_folders.py\" -k Migration\n```\n\n"
      "- Einzelne Datei immer mit `discover -s tests -p <datei>`, nicht als `tests.test_x` (Importfehler).\n- Mit dem venv-Python (asyncssh installiert) laufen auch die 5 SSH-Tests, sonst `skipped=5`.\n"
      "- Zmodem-Tests brauchen `LRZSZ_DIR=<Ordner mit lsz/lrz>`, sonst werden sie übersprungen.\n- Ein voller Lauf dauert etwa 3 Minuten.\n"
      "- Testhilfen: `test_phosphor.Client` (`expect`, `send`, `buf`), `test_phase2.Phase2Tests` (`login`, `to_main`), `test_gui_admin.make_instance`, `test_folders.until`.\n"
      "- Sprachtexte: Tests erwarten teils feste Anfänge („Area number“, „Number to edit“).\n\n## Testdateien\n"]
for n, c in IDX["tests"].items(): tl.append("- [[%s]] (%d Tests)" % (n, c))
(VAULT / "Tests.md").write_text("\n".join(tl) + "\n", encoding="utf-8")
print("Vault aktualisiert:", VAULT, "|", len(IDX["mods"]), "Module,", len(IDX["tests"]), "Testdateien")
