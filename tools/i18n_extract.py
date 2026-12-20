#!/usr/bin/env python3
"""Sammelt alle deutschen Texte der Steuer-Oberfläche als Vorlagen ({} = eingesetzter Wert).

Aufruf ohne Argument: Vorlagen ohne englische Übersetzung als JSON ausgeben."""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "phosphor" / "gui_static"

TOKEN = re.compile(r"""(?P<ws>\s+)|(?P<com>//[^\n]*|/\*.*?\*/)|(?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|(?P<tpl>`(?:[^`\\]|\\.)*`)
|(?P<name>[A-Za-z_$][\w$]*)|(?P<num>\d[\w.]*)|(?P<op>===|!==|==|!=|<=|>=|=>|&&|\|\||\?\?|\?\.|\+\+|--|\+=|.)""", re.S | re.X)
REGEX = re.compile(r"/(?![/*])(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")


def tokens(js):
    out, pos = [], 0
    while pos < len(js):
        if js[pos] == "/" and js[pos:pos + 2] not in ("//", "/*"):
            prev = out[-1][1] if out else "("
            if prev in ("(", ",", "=", ":", "[", "!", "&&", "||", "?", "{", "}", ";", "=>", "return", "+"):
                m = REGEX.match(js, pos)
                if m:
                    out.append(("re", m.group()))
                    pos = m.end()
                    continue
        m = TOKEN.match(js, pos)
        pos = m.end()
        if m.lastgroup not in ("ws", "com"):
            out.append((m.lastgroup, m.group()))
    return out


def unquote(text):
    body = text[1:-1]
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m.group(1)[1:], 16)) if m.group(1)[0] == "u" and len(m.group(1)) > 1
                  else {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)


def js_templates(js):
    """Ketten `"a" + x + "b"` werden zu `a{}b`."""
    toks = tokens(js)
    opening, closing = "([{", ")]}"
    used = set()
    out = []

    def operand(i):                      # Ende eines Operanden ab i
        depth = 0
        while i < len(toks):
            v = toks[i][1]
            if v in opening:
                depth += 1
            elif v in closing:
                if not depth:
                    return i
                depth -= 1
            elif not depth and v in ("+", ",", ";", ":", "?", "==", "===", "!=", "!==", "<", ">", "<=", ">=", "&&", "||", "??", "=", "+="):
                return i
            i += 1
        return i

    for i, (kind, value) in enumerate(toks):
        if kind == "tpl" and i not in used:
            out.append(re.sub(r"\$\{[^}]*\}", "{}", unquote(value)))
        if kind != "str" or i in used:
            continue
        parts = [unquote(value)]
        used.add(i)
        if i >= 2 and toks[i - 1][1] == "+":
            parts.insert(0, "{}")
        j = i + 1
        while j + 1 < len(toks) and toks[j][1] == "+":
            k = j + 1
            if toks[k][0] == "str":
                used.add(k)
                parts.append(unquote(toks[k][1]))
                j = k + 1
            else:
                parts.append("{}")
                j = operand(k)
        out.append("".join(parts))
    return out


def py_templates(path):
    """Zeichenketten der Datei ohne Erklärtexte (Docstrings) und Protokollmeldungen: die sieht niemand im Browser."""
    tree, skip, out = ast.parse(path.read_text(encoding="utf-8")), set(), []
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            skip.add(id(body[0].value))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", "") == "log":
            skip.update(id(a) for a in node.args)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            out.append(node.value)
    return out


GERMAN = re.compile(r"[äöüÄÖÜß„“]|\b(der|die|das|den|dem|ist|nicht|und|oder|ein|eine|zu|für|mit|ohne|von|auf|im|am|je|bei|alle|kein|keine|wird|werden|nur|noch|schon|du|dein|deine)\b")
WORD = re.compile(r"^\W*[A-ZÄÖÜ][a-zäöüß]{2,}")
CODE = re.compile(r"^[a-z0-9_./\-:#?=&%{}]*$|^[A-Z0-9_./\-:#?=&%{}]*$|^(SELECT|INSERT|UPDATE|DELETE) |^\s*<|var\(--|;\s*[a-z\-]+:|^[a-z\-]+:\s*[^ ]+;?$")


def templates():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    found = js_templates("\n".join(re.findall(r"<script>(.*?)</script>", html, re.S)))
    found += re.findall(r">([^<>{}]+)<", re.sub(r"<script>.*?</script>|<style>.*?</style>", "", html, flags=re.S))
    for path in sorted((ROOT / "phosphor").glob("gui*.py")) + [ROOT / "phosphor" / n for n in ("events.py", "door_install.py", "plugins.py", "promote.py", "netadmin.py", "infotexts.py", "levels.py", "menu_catalog.py", "archives.py", "syscheck.py")]:
        for text in py_templates(path):
            if GERMAN.search(text) and len(text) < 700 and "\n\n" not in text:
                found.append(re.sub(r"%(\(\w+\))?[-0-9.]*[sdrf]", "{}", text).replace("%%", "%"))
    for meta in sorted((ROOT / "phosphor" / "builtin_plugins").glob("*/plugin.json")):
        data = json.loads(meta.read_text(encoding="utf-8"))
        found += [v for v in data.values() if isinstance(v, str) and " " in v]
    result = []
    for text in found:
        text = " ".join(text.split())
        bare = text.replace("{}", "")
        if not re.search(r"[A-Za-zÄÖÜäöü]{2}", bare) or CODE.search(text) or not (GERMAN.search(text) or WORD.search(text) or " " in bare.strip()):
            continue
        result.append(text)
    return list(dict.fromkeys(result))


def missing():
    table = {}
    for path in sorted(STATIC.glob("i18n/en*.json")):
        table.update(json.loads(path.read_text(encoding="utf-8")))
    return [t for t in templates() if t not in table]


if __name__ == "__main__":
    json.dump(missing(), sys.stdout, ensure_ascii=False, indent=0)
