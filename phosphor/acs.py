"""Zugriffs-Ausdrücke (ACS): kleine, sichere Sprache für "wer darf das?".

Beispiele:  `s20`   `s10 g:vips`   `g:vips | s100`   `!g:banned s10`   `(h8-18 w1-5) | s200`

Begriffe (durch Leerzeichen, `&`, `|` oder Klammern getrennt):
  s<n>      Zugriffsstufe mindestens n          g:<name>   Mitglied der Gruppe
  u:<name>  genau dieser Benutzer               l:<code>   Sprache (de, en)
  c<n>      mindestens n Anrufe                 a<n>       Konto mindestens n Tage alt
  p<n>      mindestens n freigegebene Uploads   h<a>-<b>   Uhrzeit (Stunde) von a bis b, auch über Mitternacht
  w<a>-<b>  Wochentag 1=Mo ... 7=So (auch w6 allein)
  y                  die letzte Ja/Nein- oder Passwortfrage wurde bejaht (nur in Menü-Befehlsketten)
Verknüpfung: Leerzeichen oder `&` = UND, `|` = ODER, `!` = NICHT, Klammern gruppieren. UND bindet stärker als ODER.
Ein leerer Ausdruck erlaubt alle. Ein ungültiger gespeicherter Ausdruck erlaubt niemanden (aber Sysops ab Stufe 200
umgehen ACS in Bereichen und Menüs, damit sie sich nicht aussperren). Es wird nie Code ausgeführt.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List, Optional, Set, Tuple

MAX_LEN = 200
MAX_DEPTH = 12
NAME = r"[A-Za-z0-9_.\-]{1,40}"
TERM_RE = re.compile(r"([A-Za-z])(?::(%s)|(\d{1,6})(?:-(\d{1,6}))?)?" % NAME)
PREDICATES = {"s": "num", "c": "num", "a": "num", "p": "num", "g": "name", "u": "name", "l": "name",
              "h": "range", "w": "range", "y": "flag"}


class AcsError(ValueError):
    def __init__(self, message: str, pos: int = 0):
        super().__init__(message)
        self.pos = pos


@dataclass
class Ctx:
    """Alles, was ein Ausdruck über den Benutzer wissen darf."""
    level: int = 0
    handle: str = ""
    groups: Set[str] = field(default_factory=set)      # kleingeschrieben
    calls: int = 0
    age_days: int = 0
    up_files: int = 0
    lang: str = ""
    yes: bool = False                                 # Antwort auf die letzte Frage in einer Menükette
    now: Optional[time.struct_time] = None

    @classmethod
    def for_user(cls, user: Dict[str, Any], groups: List[str], now: Optional[float] = None) -> "Ctx":
        t = time.time() if now is None else now
        return cls(level=user["level"], handle=user["handle"].lower(), groups={g.lower() for g in groups},
                   calls=user["call_count"], age_days=max(0, int((t - user["created"]) // 86400)),
                   up_files=user["up_files"], lang=(user.get("lang") or "").lower(), now=time.localtime(t))


# Syntaxbaum: ("pred", letter, args) | ("not", x) | ("and", [x..]) | ("or", [x..])
def _tokens(text: str) -> List[Tuple[str, str, int]]:
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()!&|":
            out.append((c, c, i))
            i += 1
        else:
            m = TERM_RE.match(text, i)
            if not m:
                raise AcsError("unexpected character %r" % c, i)
            end = m.end()
            if end < len(text) and text[end] == ":":
                raise AcsError("a name is needed after ':' (letters, digits, - _ .)", end)
            if end < len(text) and not text[end].isspace() and text[end] not in "()!&|":
                raise AcsError("terms must be separated by space, & or |", end)
            out.append(("term", m.group(0), i))
            i = end
    return out


def _predicate(raw: str, pos: int):
    m = TERM_RE.fullmatch(raw)
    letter = m.group(1).lower()
    kind = PREDICATES.get(letter)
    if kind is None:
        raise AcsError("unknown term %r" % raw, pos)
    name, a, b = m.group(2), m.group(3), m.group(4)
    if kind == "flag":
        if name is not None or a is not None:
            raise AcsError("%s takes no value" % letter, pos)
        return ("pred", letter, None)
    if kind == "name":
        if name is None:
            raise AcsError("%s needs a name, e.g. %s:value" % (letter, letter), pos)
        return ("pred", letter, name.lower())
    if name is not None or a is None:
        raise AcsError("%s needs a number" % letter, pos)
    lo, hi = int(a), int(b) if b is not None else None
    if kind == "num":
        if hi is not None or lo > (255 if letter == "s" else 999999):
            raise AcsError("bad number in %r" % raw, pos)
        return ("pred", letter, lo)
    top = 23 if letter == "h" else 7
    low = 0 if letter == "h" else 1
    hi = lo if hi is None else hi
    if not (low <= lo <= top and low <= hi <= top):
        raise AcsError("%s must be %d-%d" % (letter, low, top), pos)
    return ("pred", letter, (lo, hi))


@lru_cache(maxsize=512)
def parse(text: str):
    """Text -> Syntaxbaum. Leer = None (alle). Wirft AcsError mit Position."""
    if len(text) > MAX_LEN:
        raise AcsError("expression too long (max %d characters)" % MAX_LEN)
    toks = _tokens(text)
    if not toks:
        return None
    pos = 0

    def peek():
        return toks[pos][0] if pos < len(toks) else None

    def or_(depth):
        nonlocal pos
        items = [and_(depth)]
        while peek() == "|":
            pos += 1
            items.append(and_(depth))
        return items[0] if len(items) == 1 else ("or", items)

    def and_(depth):
        nonlocal pos
        items = [not_(depth)]
        while True:
            if peek() == "&":
                pos += 1
                items.append(not_(depth))
            elif peek() in ("term", "(", "!"):
                items.append(not_(depth))
            else:
                break
        return items[0] if len(items) == 1 else ("and", items)

    def not_(depth):
        nonlocal pos
        if depth > MAX_DEPTH:
            raise AcsError("expression nested too deeply", toks[min(pos, len(toks) - 1)][2])
        kind = peek()
        if kind == "!":
            pos += 1
            return ("not", not_(depth + 1))
        if kind == "(":
            open_at = toks[pos][2]
            pos += 1
            inner = or_(depth + 1)
            if peek() != ")":
                raise AcsError("missing )", open_at)
            pos += 1
            return inner
        if kind == "term":
            node = _predicate(toks[pos][1], toks[pos][2])
            pos += 1
            return node
        where = toks[pos][2] if pos < len(toks) else len(text)
        raise AcsError("term expected" if kind is None else "unexpected %r" % kind, where)

    tree = or_(0)
    if pos != len(toks):
        raise AcsError("unexpected %r" % toks[pos][1], toks[pos][2])
    return tree


def _in_range(value: int, lo: int, hi: int) -> bool:
    return lo <= value <= hi if lo <= hi else value >= lo or value <= hi        # 22-6 geht über Mitternacht


def _eval(node, ctx: Ctx) -> bool:
    kind = node[0]
    if kind == "and":
        return all(_eval(n, ctx) for n in node[1])
    if kind == "or":
        return any(_eval(n, ctx) for n in node[1])
    if kind == "not":
        return not _eval(node[1], ctx)
    _, letter, arg = node
    now = ctx.now or time.localtime()
    if letter == "y":
        return ctx.yes
    if letter == "s":
        return ctx.level >= arg
    if letter == "g":
        return arg in ctx.groups
    if letter == "u":
        return ctx.handle == arg
    if letter == "l":
        return ctx.lang == arg
    if letter == "c":
        return ctx.calls >= arg
    if letter == "a":
        return ctx.age_days >= arg
    if letter == "p":
        return ctx.up_files >= arg
    if letter == "h":
        return _in_range(now.tm_hour, *arg)
    if letter == "w":
        return _in_range(now.tm_wday + 1, *arg)
    return False


def check(text: str, ctx: Ctx) -> bool:
    """Darf dieser Benutzer? Leer = ja, ungültig = nein, Sysops (Stufe 200+) immer ja."""
    if not text or not text.strip():
        return True
    if ctx.level >= 200:
        return True
    try:
        tree = parse(text.strip())
    except AcsError:
        return False
    return True if tree is None else _eval(tree, ctx)


def matches(text: str, ctx: Ctx) -> bool:
    """Wie `check`, aber ohne Sysop-Ausnahme (für das Prüfwerkzeug)."""
    try:
        tree = parse(text.strip())
    except AcsError:
        return False
    return True if tree is None else _eval(tree, ctx)


def validate(text: str) -> Optional[AcsError]:
    try:
        parse(text.strip())
    except AcsError as exc:
        return exc
    return None


_WORDS = {"s": "level >= %s", "c": "calls >= %s", "a": "account age >= %s days", "p": "uploads >= %s",
          "g": "in group %s", "u": "is user %s", "l": "language is %s"}


def describe(text: str) -> str:
    """Ausdruck in lesbarer Form (Englisch, wird auch in der deutschen Oberfläche als Kurzinfo gezeigt)."""
    tree = parse(text.strip())
    if tree is None:
        return "everybody"

    def d(n, top=False):
        if n[0] == "and":
            s = " AND ".join(d(x) for x in n[1])
            return s if top else "(" + s + ")"
        if n[0] == "or":
            s = " OR ".join(d(x) for x in n[1])
            return s if top else "(" + s + ")"
        if n[0] == "not":
            return "NOT " + d(n[1])
        _, letter, arg = n
        if letter == "y":
            return "answered yes"
        if letter in _WORDS:
            return _WORDS[letter] % arg
        lo, hi = arg
        return ("hour %d-%d" if letter == "h" else "weekday %d-%d (1=Mon)") % (lo, hi) if lo != hi else \
            ("hour %d" if letter == "h" else "weekday %d") % lo
    return d(tree, True)
