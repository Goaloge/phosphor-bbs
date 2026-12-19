"""Das eingebaute Handbuch: Kapitel aus `docs/*.md` und Nachschlageseiten, die aus dem Programm selbst entstehen.

Einstellungen, Menüs und Befehle werden beim Anzeigen erzeugt, damit sie nie hinter dem Programm zurückbleiben.
Kapitel, die mit `<!-- anrufer -->` beginnen, sehen auch Anrufer in der BBS.
"""
from __future__ import annotations

import argparse
import html
import itertools
import re
import textwrap
from pathlib import Path
from typing import Any, Dict, List

from . import __version__

DOCS = Path(__file__).parent / "docs"
CALLER = "<!-- anrufer -->"


def _cell(text: Any) -> str:
    return str(text).replace("|", "¦").replace("\n", " ")


LANGS = ("de", "en")


def _lang(lang: str) -> str:
    """Nur bekannte Sprachen (nie ein Pfad von außen); alles andere wird Englisch."""
    return lang if lang in LANGS else "en"


_WORDS = {
    "de": {"settings": "Einstellungen-Referenz", "menus": "Menü-Referenz", "actions": "Menübefehle-Referenz", "commands": "Befehlszeile",
           "settings_intro": "Alle Felder der Oberfläche. Sie stehen in `config/bbs.json`; eingetragen wird nur, was vom Standard abweicht.",
           "menus_intro": "Die eingebauten Menüs. In `menus.json` steht je Punkt die Aktion; was sie tut, steht unter „Menübefehle-Referenz“.",
           "actions_intro": "Jeder Befehl, der in `menus.json` als `action` stehen kann. Ein Argument folgt nach einem Doppelpunkt, mehrere Befehle trennt ein Semikolon.",
           "commands_intro": "Aufruf immer als `python3 -m phosphor <Befehl>`; `--dir` wählt die Instanz (Standard `instance`).",
           "default": "Standard", "on": "an", "off": "aus", "empty": "leer", "range": "erlaubt %d bis %d", "type": "Art",
           "menu": "Menü", "head": "| Taste | Punkt | Aktion | ab Stufe |", "syntax": "Aufruf", "used": "Im Standard-Theme in"},
    "en": {"settings": "Settings reference", "menus": "Menu reference", "actions": "Menu command reference", "commands": "Command line",
           "settings_intro": "Every field of the control panel. They live in `config/bbs.json`; only values that differ from the default are stored.",
           "menus_intro": "The built-in menus. `menus.json` holds an action per item; see the menu command reference for what it does.",
           "actions_intro": "Every command that can be used as `action` in `menus.json`. An argument follows a colon, several commands are separated by semicolons.",
           "commands_intro": "Always called as `python3 -m phosphor <command>`; `--dir` picks the instance (default `instance`).",
           "default": "Default", "on": "on", "off": "off", "empty": "empty", "range": "allowed %d to %d", "type": "Type",
           "menu": "Menu", "head": "| Key | Item | Action | from level |", "syntax": "Usage", "used": "In the default theme in"},
}


def _settings(lang: str) -> str:
    from .config import Config
    from .docs_settings_en import FIELDS, GROUP_TITLES
    from .gui import GROUPS
    w, default = _WORDS[lang], Config()
    out = ["# " + w["settings"], "", w["settings_intro"]]
    for title, fields in GROUPS:
        out += ["", "## " + (GROUP_TITLES[title] if lang == "en" else title)]
        for key, _kind, label, help_text, lo, hi in fields:
            if lang == "en":
                label, help_text = FIELDS[key]
            value = getattr(default, key)
            shown = w["on"] if value is True else w["off"] if value is False else ", ".join(map(str, value)) if isinstance(value, list) else str(value)
            out += ["", "### %s (`%s`)" % (label, key)]
            if help_text:
                out.append(help_text)
            line = w["default"] + ": " + ("`%s`" % shown if shown else w["empty"])
            if isinstance(value, int) and not isinstance(value, bool) and hi:
                line += " · " + w["range"] % (lo, hi)
            out += ["", line]
    return "\n".join(out) + "\n"


def _theme():
    from .theme import Theme
    return Theme(Path(__file__).parent / "nirgends", "default")


def _menus(lang: str) -> str:
    theme, w = _theme(), _WORDS[lang]
    out = ["# " + w["menus"], "", w["menus_intro"]]
    for name, menu in theme.menus().items():
        out += ["", "## %s `%s`: %s" % (w["menu"], name, theme.t(lang, menu["title"])), "", w["head"], "|---|---|---|---|"]
        for i in menu["items"]:
            out.append("| %s | %s | `%s` | %s |" % (i.get("key", ""), _cell(theme.t(lang, i["text"])),
                                                    _cell(i.get("action", "")), i.get("level", "")))
    return "\n".join(out) + "\n"


def _actions(lang: str) -> str:
    from .docs_commands import GROUPS
    theme, w = _theme(), _WORDS[lang]
    used: Dict[str, List[str]] = {}
    for name, menu in theme.menus().items():
        for i in menu["items"]:
            for spec in str(i.get("action", "")).split(";"):
                used.setdefault(spec.partition(":")[0].strip(), []).append("`%s` (%s)" % (name, i.get("key", "")))
    out = ["# " + w["actions"], "", w["actions_intro"]]
    for title_de, title_en, commands in GROUPS:
        out += ["", "## " + (title_en if lang == "en" else title_de)]
        for name, (arg, de, en) in commands.items():
            out += ["", "### " + name, en if lang == "en" else de, "",
                    "%s: `%s%s`" % (w["syntax"], name, ":" + arg if arg else "")]
            if name in used:
                out += ["", "%s: %s" % (w["used"], ", ".join(used[name]))]
    return "\n".join(out) + "\n"


def _commands(lang: str) -> str:
    from .__main__ import build_parser
    w = _WORDS[lang]
    out = ["# " + w["commands"], "", w["commands_intro"]]
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    helps = {a.dest: a.help for a in sub._choices_actions}
    for name, p in sub.choices.items():
        out += ["", "## " + name]
        if lang == "de":
            out.append(helps.get(name) or "")
        else:
            out.append(_COMMAND_EN.get(name, ""))
        for a in p._actions:
            if a.dest == "help":
                continue
            label = ", ".join(a.option_strings) or "<%s>" % a.dest
            out.append("- `%s`%s" % (label, ": " + a.help if lang == "de" and a.help and "%" not in a.help else ""))
    return "\n".join(out) + "\n"


_COMMAND_EN = {"plugin": "Develop extensions: new, check, test, pack.", 
    "init": "Create a new instance with settings, database and sysop account.", "run": "Start the BBS.",
    "backup": "Write a backup of the instance.", "restore": "Restore a backup (stop the BBS first).",
    "passwd": "Reset a user's password.", "import-files": "Import files from the import folder into file areas.",
    "files-relocate": "Move file areas to another folder.", "files-check": "Compare the database with the files on disk.", "files-pack": "Remove entries whose file is missing (without --yes only list them).",
    "mass-upload": "Register files copied straight into area folders.", "unpack": "Safely unpack an archive.",
    "qwk-poll": "Exchange QWK network packets.", "menucheck": "Check menus.json for mistakes.", "purge": "Remove old messages and accounts.",
    "nodediff": "Apply a FidoNet NodeDiff.", "cert": "Create a TLS certificate.", "local": "Local login in this terminal.",
    "gui": "Start the control panel in the browser.", "app": "Start the control panel as an app.", "wiki": "Read or export this manual.",
}


GENERATED = {"a0-menue-referenz": ("menus", _menus), "a1-menuebefehle": ("actions", _actions),
             "a2-einstellungen": ("settings", _settings), "a3-befehle": ("commands", _commands)}

# Erstes Zeichen der Kennung -> Rubrik
SECTIONS = {"1": ("Einstieg", "Getting started"), "2": ("Für Anrufer", "For callers"), "3": ("Nachrichten und Chat", "Messages and chat"),
            "4": ("Dateien", "Files"), "5": ("Benutzer und Rechte", "Users and rights"), "6": ("Aussehen und Menüs", "Looks and menus"),
            "7": ("Doors und Plugins", "Doors and plugins"), "8": ("Netzwerk", "Network"), "9": ("Betrieb und Hilfe", "Operation and help"),
            "a": ("Nachschlagen", "Reference"), "C": ("Versionen", "Versions")}


def pages(lang: str = "de", callers_only: bool = False) -> List[Dict[str, str]]:
    """Alle Seiten in Lesereihenfolge: [{"id", "title", "section"}]. Die Änderungsliste steht am Ende."""
    lang = _lang(lang)
    found = {}
    for path in (DOCS / lang).glob("*.md"):
        text = path.read_text(encoding="utf-8")
        if callers_only and not text.startswith(CALLER):
            continue
        m = re.search(r"^# (.+)$", text, re.M)
        found[path.stem] = m.group(1) if m else path.stem
    if not callers_only:
        found.update({k: _WORDS[lang][v[0]] for k, v in GENERATED.items()})
    return [{"id": k, "title": found[k], "section": SECTIONS[k[0]][lang == "en"]}
            for k in sorted(found, key=lambda k: (k == "CHANGELOG", k))]


def page(page_id: str, lang: str = "de") -> str:
    """Markdown einer Seite. Nur bekannte Kennungen, nie ein Pfad von außen."""
    lang = _lang(lang)
    if page_id not in {p["id"] for p in pages(lang)}:
        raise ValueError("Unbekannte Seite")
    if page_id in GENERATED:
        return GENERATED[page_id][1](lang)
    return (DOCS / lang / (page_id + ".md")).read_text(encoding="utf-8").replace(CALLER + "\n", "")


def search(query: str, lang: str = "de") -> List[Dict[str, str]]:
    """Seiten, die alle Wörter enthalten, mit der ersten passenden Zeile."""
    words = query.casefold().split()
    out = []
    for p in pages(lang) if words else []:
        text = page(p["id"], lang)
        if all(w in text.casefold() for w in words):
            line = next((l for l in text.splitlines() if words[0] in l.casefold()), "")
            line = re.sub(r"\*\*|`", "", line).strip("#-| ").replace("\\|", "¦").replace(" | ", " · ").replace("¦", "|")
            out.append({**p, "snippet": line[:160]})
    return out


def _inline(text: str) -> str:
    codes: List[str] = []

    def keep(m: "re.Match[str]") -> str:
        codes.append("<code>%s</code>" % m.group(1))
        return "\x00%d\x00" % (len(codes) - 1)
    text = re.sub(r"`([^`]+)`", keep, html.escape(text.replace("\x00", ""), quote=True))
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)          # Links zeigen nur ihren Text
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def to_html(markdown: str) -> str:
    """Die im Handbuch benutzte Teilmenge von Markdown. Alles wird maskiert, HTML aus dem Text wird nie ausgeführt."""
    out: List[str] = []
    para: List[str] = []
    lists: List[str] = []
    rows: List[str] = []
    fence = None

    def flush(keep_lists: bool = False) -> None:
        if para:
            out.append("<p>%s</p>" % _inline(" ".join(para)))
            para.clear()
        if rows:
            cells = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", r.strip()[1:-1])] for r in rows if not re.match(r"^[\s|:-]+$", r)]
            out.append("<table>" + "".join("<tr>%s</tr>" % "".join(
                "<%s>%s</%s>" % ("th" if n == 0 else "td", _inline(c), "th" if n == 0 else "td") for c in row)
                for n, row in enumerate(cells)) + "</table>")
            rows.clear()
        if not keep_lists:
            while lists:
                out.append("</%s>" % lists.pop())

    for line in markdown.splitlines():
        if fence is not None:
            if line.strip().startswith("```"):
                out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(fence)))
                fence = None
            else:
                fence.append(line)
            continue
        head = re.match(r"^(#{1,4}) (.+)$", line)
        item = re.match(r"^(\s*)(-|\d+\.) (.+)$", line)
        if line.strip().startswith("```"):
            flush()
            fence = []
        elif head:
            flush()
            out.append("<h%d>%s</h%d>" % (len(head.group(1)), _inline(head.group(2)), len(head.group(1))))
        elif item:
            flush(keep_lists=True)
            depth = 2 if item.group(1) and lists else 1
            tag = "ul" if item.group(2) == "-" else "ol"
            while len(lists) > depth or (len(lists) == depth and lists[-1] != tag):
                out.append("</%s>" % lists.pop())
            while len(lists) < depth:
                out.append("<%s>" % tag)
                lists.append(tag)
            out.append("<li>%s</li>" % _inline(item.group(3)))
        elif line.startswith("|"):
            if not rows:
                flush()
            rows.append(line)
        elif not line.strip():
            flush(keep_lists=bool(lists))
        else:
            if rows or (lists and not line.startswith(" ")):
                flush()
            para.append(line.strip())
    flush()
    return "\n".join(out)


def to_text(markdown: str, width: int = 79) -> List[str]:
    """Klartextzeilen für das Terminal."""
    out: List[str] = []
    for line in markdown.splitlines():
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line.replace("**", "").replace("`", ""))
        line = line.replace("\\|", "|")
        head = re.match(r"^#+ (.+)$", line)
        if head:
            out += ["", head.group(1).upper()]
            continue
        indent = len(line) - len(line.lstrip(" "))
        if line.lstrip().startswith("- "):
            indent += 2
        out += textwrap.wrap(line, width, subsequent_indent=" " * indent) or [""]
    return out


STYLE = ("body{font:16px/1.55 system-ui,sans-serif;max-width:52em;margin:2em auto;padding:0 1em}"
         "code,pre{font-family:ui-monospace,monospace;background:#8882;border-radius:4px}pre{padding:.8em;overflow:auto}"
         "table{border-collapse:collapse}td,th{border:1px solid #8886;padding:.25em .6em;text-align:left}"
         ":root{color-scheme:light dark}")


def export(target: Path) -> int:
    """Das Handbuch beider Sprachen als eigenständige HTML-Dateien (Unterordner de/ und en/); liefert die Zahl der Seiten."""
    target = Path(target)
    count = 0

    def write(path: Path, lang: str, title: str, body: str) -> None:
        path.write_text("<!DOCTYPE html>\n<html lang=\"%s\"><meta charset=\"utf-8\"><title>%s</title>"
                        "<style>%s</style><body>%s</body></html>\n" % (lang, html.escape(title), STYLE, body), encoding="utf-8")
    for lang in LANGS:
        folder = target / lang
        folder.mkdir(parents=True, exist_ok=True)
        listed = pages(lang)
        other = "en" if lang == "de" else "de"
        switch = '<a href="../%s/%%s">%s</a>' % (other, "English" if other == "en" else "Deutsch")
        toc = "".join("<h2>%s</h2><ul>%s</ul>" % (html.escape(section), "".join(
            '<li><a href="%s.html">%s</a></li>' % (p["id"], html.escape(p["title"])) for p in group))
            for section, group in itertools.groupby(listed, key=lambda p: p["section"]))
        write(folder / "index.html", lang, "Phosphor BBS", "<p>%s</p><h1>Phosphor BBS %s</h1>%s" % (
            switch % "index.html", __version__, toc))
        for p in listed:
            write(folder / (p["id"] + ".html"), lang, p["title"], '<p><a href="index.html">← %s</a> · %s</p>' % (
                "Inhalt" if lang == "de" else "Contents", switch % (p["id"] + ".html")) + to_html(page(p["id"], lang)))
            count += 1
    write(target / "index.html", "de", "Phosphor BBS", '<p><a href="de/index.html">Deutsch</a> · <a href="en/index.html">English</a></p>')
    return count
