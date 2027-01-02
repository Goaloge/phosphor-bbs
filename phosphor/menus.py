"""Menü-Engine: Lightbar (Pfeiltasten + Enter) und Hotkeys. Menüs stehen in menus.json."""
from __future__ import annotations

import hmac
import re
from dataclasses import replace
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from . import netbox
from . import ticker, acs, barcolor
from .terminal import render
from .theme import SCREEN_NAME

ACTIONS: Dict[str, Callable[..., Awaitable[Optional[str]]]] = {}
_ITEM_WIDTH = 40


class LogoutRequest(Exception):
    pass


def action(name: str):
    def deco(fn):
        ACTIONS[name] = fn
        return fn
    return deco


@action("goto")
async def _goto(s, arg: str) -> None:
    """Öffnet ein Menü. Ein `back`/`return` darin führt hierher zurück (Mystic: GOSUB)."""
    await run_menu(s, arg.strip())


ACTIONS["gosub"] = _goto


@action("back")
async def _back(s, arg: str) -> str:
    return "back"


@action("semaphore")
async def _semaphore(s, arg: str) -> None:
    """Signal für ein Ereignis setzen (`semaphore:name`) oder löschen (`semaphore:-name`)."""
    from .events import clear_signal, set_signal
    if arg.strip().startswith("-"):
        clear_signal(s.server.base_dir, arg.strip()[1:])
    elif set_signal(s.server.base_dir, arg.strip()):
        s.server.audit("signal %s set by %s" % (arg.strip(), s.user["handle"] if s.user else "?"))


@action("editcmd")
async def _editcmd(s, arg: str) -> None:
    """Punkt im Befehlsfenster des Editors (Menü `edit`, Esc): `editcmd:save`. Nur dort wirksam, sonst ohne Folgen."""
    return None


ACTIONS["return"] = _back


@action("logout")
async def _logout(s, arg: str) -> None:
    if not getattr(s, "logging_off", False):          # das Menü „logoff“ läuft einmal, auch wenn es selbst `logout` enthält
        s.logging_off = True
        await run_flow(s, "logoff")
        if getattr(s, "stay", False):                 # im Anruf-Bildschirm doch geblieben (`dialout`)
            s.stay = s.logging_off = False
            return
    raise LogoutRequest()


async def run_flow(s, menu_id: str) -> None:
    """Die Menüs `login` und `logoff` laufen von selbst, wenn es sie gibt: mit Punkten als Menü, sonst nur ihre Befehlskette."""
    menu = s.theme.menus().get(menu_id)
    if not menu or not allowed(s, menu):
        return
    if menu.get("items"):
        await run_menu(s, menu_id)
    elif menu.get("on_enter"):
        await run_action(s, menu["on_enter"])


async def _yes_no(s, text: str, default: bool) -> str:
    await s.term.send("%s |08(%s) |15" % (s.t(text), "J/n" if default and s.lang == "de" else "j/N" if s.lang == "de"
                                          else "Y/n" if default else "y/N"), s.ctx())
    key = await s.term.read_key()
    yes = True if key in ("y", "Y", "j", "J") else False if key in ("n", "N") else default
    await s.term.send("|07\n")
    return "yes" if yes else "no"


@action("ask")
async def _ask(s, arg: str) -> str:
    """Ja/Nein-Frage, Vorgabe Ja. Folgende Befehle mit `[y]` laufen nur bei Ja."""
    return await _yes_no(s, arg.strip(), True)


@action("askno")
async def _askno(s, arg: str) -> str:
    return await _yes_no(s, arg.strip(), False)


@action("askpw")
async def _askpw(s, arg: str) -> str:
    """`askpw:Geheim,Kennwort: ` – ein richtiges Kennwort zählt wie ein Ja."""
    secret, _, text = arg.partition(",")
    await s.term.send((s.t(text.strip()) if text.strip() else "?") + " |15", s.ctx())
    typed = await s.term.read_line(40, True)
    await s.term.send("|07\n")
    ok = bool(secret) and hmac.compare_digest(typed.encode(), secret.encode())
    return "yes" if ok else "no"


@action("break")
async def _break(s, arg: str) -> str:
    """Bricht die Befehlskette ab."""
    return "break"


@action("text")
async def _text(s, arg: str) -> None:
    await s.term.send(s.t(arg) + "|07\n", s.ctx())


@action("pause")
async def _pause(s, arg: str) -> None:
    await s.pause()


@action("stub")
async def _stub(s, arg: str) -> None:
    await s.say("stub")
    await s.pause()


@action("show")
async def _show(s, arg: str) -> None:
    """Zeigt eine Anzeigedatei aus `screens/` (Mystic: GD/GV). Aufruf `show:name` oder `show:name,nopause`."""
    name, _, flag = arg.partition(",")
    name = name.strip()
    if not await s.show(name):
        await s.say("show.missing", name=name[:41])
        return await s.pause()
    if flag.strip().lower() != "nopause":
        await s.pause()


# Mystic-Kürzel für Menübefehle, auf die nächstliegende Aktion der BBS abgebildet. So lassen sich Menüs und Wissen aus Mystic
# übernehmen: `GO:main` statt `goto:main`. Kürzel ohne Gegenstück (Skripte, Semaphore, DOSXTRN …) gibt es hier nicht.
MYSTIC: Dict[str, str] = {
    "-Y": "ask", "-N": "askno", "-B": "break", "GT": "text",
    "GO": "goto", "GS": "gosub", "GR": "back", "GH": "logout", "GI": "logout", "GD": "show", "GV": "show",
    "GL": "callers", "GU": "userlist", "GN": "oneliners", "GP": "chat", "G?": "help_manual", "GA": "gallery", "GE": "edit_profile",
    "BL": "bbslist", "BS": "bbslist", "BA": "bbslist", "IT": "telnet",
    "MA": "msg_areas", "MR": "msg_areas", "MC": "mail", "MS": "msg_search", "MN": "msg_newscan", "MQ": "msg_quickscan",
    "MD": "msg_pointers", "MZ": "msg_scan_areas", "MW": "email_send", "ML": "nodelist",
    "OD": "qwk_download", "OU": "qwk_upload", "OS": "qwk_areas",
    "NC": "chat", "NS": "node_msg", "NW": "who", "TD": "timebank", "TW": "timebank",
    "VV": "poll", "VN": "poll", "VR": "poll", "VA": "adm_polls", "VD": "adm_polls",
    "FA": "file_areas", "FL": "file_areas", "FN": "file_newscan", "FS": "file_search", "FF": "file_master",
    "FD": "file_queue", "QL": "file_queue", "F1": "file_massupload", "UF": "twit_list", "XV": "verify_email", "AE": "edit_signature",
}


def canon(name: str) -> str:
    """Name der Aktion: die eigene oder, falls es keine gibt, das Mystic-Kürzel dafür (GO, FA, MN …)."""
    name = name.strip()
    return name if name in ACTIONS else MYSTIC.get(name.upper(), name)


NAV_KEYS = ("UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PGUP", "PGDN", "TAB", "ESC")


def parse_nav(text: str) -> Dict[str, str]:
    """`"up=A down=B"` -> {"up": "A", "down": "B"}: welche Taste markiert welchen Punkt. Wirft ValueError."""
    out: Dict[str, str] = {}
    for part in str(text or "").replace(",", " ").split():
        name, eq, target = part.partition("=")
        if not eq or name.upper() not in NAV_KEYS or len(target) != 1:
            raise ValueError("„%s“: erwartet wird taste=punkt, Tasten: %s." % (part[:20], ", ".join(k.lower() for k in NAV_KEYS)))
        out[name.lower()] = target
    return out


def _nav_target(items: List[Dict[str, Any]], sel: int, key: str) -> Optional[int]:
    """Grid-Menü: der Punkt, zu dem diese Taste vom markierten Punkt führt, sonst None."""
    if not 0 <= sel < len(items) or key not in NAV_KEYS:
        return None
    nav = items[sel].get("nav")
    want = str(nav.get(key.lower(), "")).upper() if isinstance(nav, dict) else ""
    return next((n for n, i in enumerate(items) if str(i["key"]).upper() == want), None) if want else None


MAX_CHAIN = 10          # Aktionen hintereinander in einem Menüpunkt
MAX_DEPTH = 16          # geschachtelte Menüs (schützt vor Kreisen in menus.json)


def specs(value: Any) -> List[str]:
    """Aktionen eines Menüpunkts: Text `a;b:arg;c` oder Liste `["a", "b:arg"]`, leere Teile entfallen."""
    parts = value if isinstance(value, list) else str(value or "").split(";")
    return [p.strip() for p in parts if isinstance(p, str) and p.strip()][:MAX_CHAIN]


def spec_names(menus: Dict[str, Any]) -> set:
    """Namen aller Aktionen, die in den Menüs vorkommen."""
    specs_all = []
    for menu in menus.values():
        if not isinstance(menu, dict):
            continue
        specs_all += [menu.get("on_enter"), menu.get("after")]
        specs_all += [i.get("actions") or i.get("action") for i in menu.get("items") or [] if isinstance(i, dict)]
    return {split_cond(one)[1].strip() for spec in specs_all for one in specs(spec)}


_COND = re.compile(r"^\[([^\]]*)\]\s*(.*)$", re.S)


def split_cond(one: str) -> Tuple[str, str, str]:
    """`[s20 y]show:x` -> ("s20 y", "show", "x"). Ohne Klammern ist die Bedingung leer."""
    m = _COND.match(one.strip())
    cond, rest = (m.group(1).strip(), m.group(2)) if m else ("", one)
    name, _, arg = rest.partition(":")
    return cond, name, arg


def _met(s, cond: str, yes: bool) -> bool:
    """Bedingung eines Befehls. Ohne Sysop-Ausnahme: sonst liefe `[y]` beim Sysop auch nach Nein."""
    ctx = s.server.db.acs_context(s.user["id"]) if s.user else None
    if ctx is None:
        return False
    return acs.matches(cond, replace(ctx, level=s.level, yes=yes, lang=str(s.lang).lower()))


async def run_action(s, spec: Any) -> Optional[str]:
    """Führt eine oder mehrere Aktionen nacheinander aus. Liefert eine `back`/`return` weiter und bricht dann ab."""
    yes = False
    for one in specs(spec):
        cond, name, arg = split_cond(one)
        if cond and not _met(s, cond, yes):
            continue
        name = canon(name)
        fn = ACTIONS.get(name)
        if fn is None:
            await s.say("action.unknown", name=name)
            await s.pause()
            return None
        result = await fn(s, arg)
        if result == "back":
            return "back"
        if result == "break":
            return None
        if result in ("yes", "no"):
            yes = result == "yes"
    return None


def door_layout(menu: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """`"doors"` eines Menüs: `true` oder `{"x": [4, 42], "y": 5, "rows": 5, "width": 34}` (Spalten, erste Zeile, Zeilen je Spalte,
    Breite). Die Spiele des Anrufers werden dann als Menüpunkte angehängt. Ohne Bild (`screen`) sind es Zeilen in der Liste."""
    raw = menu.get("doors")
    if raw is True:
        raw = {}
    if not isinstance(raw, dict):
        return None
    xs = raw.get("x") if isinstance(raw.get("x"), list) else [raw.get("x", 4)]
    xs = [x for x in xs if type(x) is int and 1 <= x <= 255] or [4]
    def num(name: str, default: int, high: int) -> int:
        v = raw.get(name)
        return v if type(v) is int and 1 <= v <= high else default
    return {"x": xs, "y": num("y", 5, 255), "rows": num("rows", 5, 100), "width": num("width", 34, 255)}


def _door_items(s, menu: Dict[str, Any], taken: set) -> List[Dict[str, Any]]:
    """Die Spiele dieses Anrufers (Stufe, Gruppen, nicht ausgeblendet) als Menüpunkte `door:Kennung`, im Bild an den freien Plätzen."""
    layout = door_layout(menu)
    if layout is None:
        return []
    from . import doors as _doors                       # doors importiert menus: erst hier, nicht oben
    out: List[Dict[str, Any]] = []
    slots = len(layout["x"]) * layout["rows"]
    for door in _doors.listed_doors(s):
        key = str(door["key"]).upper()[:1]
        if not key or key in taken:
            continue
        taken.add(key)
        n = len(out)
        item: Dict[str, Any] = {"key": key, "text": str(door["name"])[:60], "action": "door:" + key, "width": layout["width"], "keyfg": "|12"}
        own_x, own_y = door.get("x"), door.get("y")
        if type(own_x) is int and type(own_y) is int and own_x >= 1 and own_y >= 1:         # eigene Stelle im Bild (doors.json)
            item["x"], item["y"] = own_x, own_y
            if type(door.get("width")) is int and door["width"] >= 1:
                item["width"] = door["width"]
        elif n < slots:
            column, row = divmod(n, layout["rows"])
            item["x"], item["y"] = layout["x"][column], layout["y"] + row
        out.append(item)
    return out


RETIRED = {"set_bar_color"}      # frühere Aktionen: in eigenen Menüs still ausgeblendet (die Balkenfarbe stellt nur der Sysop ein)


def _visible(s, menu: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Menüpunkte, die Stufe UND optionalen ACS-Ausdruck (`"acs"` im Menüpunkt) erfüllen; dazu die Spiele, wenn das Menü `doors` hat,
    und mit `"global": true` die Punkte des Menüs `global` (eigene Tasten gehen vor)."""
    items = [i for i in menu["items"] if allowed(s, i) and i.get("action") not in RETIRED]
    if menu.get("doors"):                              # die Spiele zuerst, die festen Punkte (Zurück …) darunter
        items = _door_items(s, menu, {str(i["key"]).upper() for i in items}) + items
    shared = s.theme.menus().get("global") if menu.get("global") else None
    if shared and shared is not menu and allowed(s, shared):
        taken = {str(i["key"]).upper() for i in items}
        items = items + [i for i in shared["items"] if allowed(s, i) and str(i["key"]).upper() not in taken]
    look = menu.get("key_look")                        # eigene Klammern und Farben der Taste, je Menü
    return [{**i, "look": look} for i in items] if look else items


def _key_mark(item: Dict[str, Any]) -> Tuple[str, str]:
    """Die Taste, wie sie vor dem Text steht: nach der Vorlage `key_look` des Menüs (`%K` ist die Taste, Pipe-Farben sind erlaubt),
    sonst `[K]`. Liefert (mit Farbcodes, nur sichtbare Zeichen)."""
    mark = str(item.get("look") or "[%K]").replace("%K", str(item["key"]))
    return mark, re.sub(r"\|\d\d", "", mark)


def _lightbar(s) -> bool:
    """Lightbar mit Pfeiltasten gibt es nur mit ANSI und wenn der Benutzer sie nicht abgewählt hat."""
    return bool(s.term.ansi and (s.user or {}).get("menu_mode", "") == "")


def _line(s, item: Dict[str, Any], selected: bool) -> str:
    label = s.t(item["text"])
    mark, shown = _key_mark(item)
    plain = "  %s %s" % (shown, label)
    pad = " " * max(0, _ITEM_WIDTH - len(plain))
    if selected and _lightbar(s):
        return "%s%s%s|16|07" % (item.get("hl") or barcolor.bar(s), plain, pad)
    # Mit Leerzeichen auffüllen: überschreibt den Rest des Balkens, wenn die Zeile eben noch markiert war
    colored = mark if "|" in mark else "|14" + mark
    return "  %s|07 %s%s" % (colored, label, pad if s.term.ansi else "")


async def _mouse(s, on: bool) -> None:
    if s.server.config.mouse and s.term.ansi:
        await s.term.send("\x1b[?1000%s\x1b[?1006%s" % (("h", "h") if on else ("l", "l")))


def _clicked(s, items, x: int, y: int, art: bool, top: int, keys: bool) -> Optional[int]:
    """Welcher Menüpunkt liegt an Spalte `x`, Zeile `y`?"""
    for n, item in enumerate(items):
        if art:
            if not _pos(item):
                continue
            left, row = _pos(item)
            label = s.t(item["text"])
            width = item.get("width") or len(label) + (len(_key_mark(item)[1]) + 1 if keys else 0)
        else:
            left, row, width = 1, top + n, _ITEM_WIDTH
        if y == row and left <= x < left + width:
            return n
    return None


def _art(s, menu: Dict[str, Any]) -> Optional[str]:
    """Eigene ANSI-Datei für das ganze Menü (`"screen"` in menus.json). Nur mit ANSI-Terminal, sonst die normale Liste."""
    name = menu.get("screen")
    if not name or not s.term.ansi:
        return None
    return s.theme.screen(str(name), s.lang, s.term.columns)


def _pos(item: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    x, y = item.get("x"), item.get("y")
    if isinstance(x, int) and isinstance(y, int) and not isinstance(x, bool) and not isinstance(y, bool) and x >= 1 and y >= 1:
        return x, y
    return None


def _first_pos(items) -> int:
    return next((n for n, i in enumerate(items) if _pos(i)), -1)


def _art_label(s, item: Dict[str, Any], selected: bool, keys: bool = False) -> str:
    """Text eines Menüpunkts an seiner Stelle in der ANSI-Datei: normal oder als Balken (`fg`/`hl` im Menüpunkt).

    Mit `keys` (`"art_labels": true` im Menü) schreibt die BBS die Texte aller Punkte selbst, mit der Taste als `[K]` davor (sie zählt
    zur Breite). Das Bild bleibt an diesen Stellen leer; ein ausgeblendeter Punkt (Stufe, Ausdruck) hinterlässt nichts im Bild."""
    label = s.t(item["text"])
    mark, shown = _key_mark(item)
    if keys:
        label = "%s %s" % (shown, label)
    width = item.get("width") if isinstance(item.get("width"), int) and item.get("width") > 0 else len(label)
    text = (label[:width]).ljust(width)
    x, y = _pos(item) or (1, 1)
    if selected and _lightbar(s):
        return s.term.goto(x, y) + str(item.get("hl") or barcolor.bar(s)) + text + "|16|07"
    if keys and text.startswith(shown):                      # Taste farbig, Rest in der Textfarbe
        colored = mark if "|" in mark else str(item.get("keyfg") or "|14") + mark    # Farben der Vorlage gehen vor
        return s.term.goto(x, y) + colored + str(item.get("fg") or "|07") + text[len(shown):] + "|07"
    return s.term.goto(x, y) + str(item.get("fg") or "|07") + text + "|07"


def _neighbour(items, sel: int, key: str) -> int:
    """Nächster Punkt in Pfeilrichtung nach Lage auf dem Bildschirm; am Rand geht es auf der Gegenseite weiter."""
    here = _pos(items[sel])
    cand = [(n, _pos(i)) for n, i in enumerate(items) if n != sel and _pos(i)]
    if not here or not cand:
        return sel
    x0, y0 = here
    if key in ("UP", "DOWN"):
        sign = -1 if key == "UP" else 1
        ahead = [(abs(y - y0), abs(x - x0), n) for n, (x, y) in cand if (y - y0) * sign > 0]
        if ahead:
            return min(ahead)[2]
        behind = [(-abs(y - y0), abs(x - x0), n) for n, (x, y) in cand if (y - y0) * sign < 0]
        same = [(0, abs(x - x0), n) for n, (x, y) in cand if y == y0]
        return min(behind)[2] if behind else (min(same)[2] if same else sel)
    sign = -1 if key == "LEFT" else 1
    ahead = [(abs(y - y0), abs(x - x0), n) for n, (x, y) in cand if (x - x0) * sign > 0]
    if ahead:
        return min(ahead)[2]
    behind = [(abs(y - y0), -abs(x - x0), n) for n, (x, y) in cand if (x - x0) * sign < 0]
    return min(behind)[2] if behind else sel


_CODES = re.compile(r"\|(?:\d\d|CL|RS|PI)|\x1b\[[0-9;?]*[A-Za-z]")


def fit_art(art: str, height: int, keep: int = 0) -> str:
    """Ein Menübild, das höher als das Terminal ist, würde oben wegrollen. Es fallen zuerst Zeilen weg, die der Zeile darüber
    gleichen (Rahmenseiten), unterhalb von `keep` (letzte Zeile mit einem Menüpunkt), sonst das Ende. In der untersten
    Bildschirmzeile bleibt der automatische Umbruch aus, damit das Zeichen in der Ecke nichts verschiebt."""
    if re.search(r"\x1b\[[0-9;]*[Hf]", art):                  # Bild mit eigener Positionierung: nicht anfassen
        return art
    found = "".join(m.group(0) for m in ticker.ALL.finditer(art))
    lines = ticker.ALL.sub("", art).replace("|CR", "\n").replace("\r", "").split("\n")
    seen = lambda line: _CODES.sub("", line).rstrip()
    while lines and not seen(lines[-1]):
        lines.pop()
    if len(lines) < height:
        return art

    def drop(i: int) -> None:
        codes = "".join(_CODES.findall(lines.pop(i)))           # Farbwechsel der Zeile gelten weiter
        if i < len(lines):
            lines[i] = codes + lines[i]

    i = len(lines) - 2
    while len(lines) > height and i > max(keep, 0):
        if seen(lines[i]) == seen(lines[i - 1]):
            drop(i)
        i -= 1
    del lines[height:]
    if len(lines) < height:
        return "\n".join(lines) + found
    return "\n".join(lines[:-1]) + "\n\x1b[?7l" + lines[-1] + "\x1b[?7h" + found


async def _draw_art(s, menu: Dict[str, Any], art: str, items, sel: int) -> None:
    art = fit_art(art, s.term.height, max([_pos(i)[1] for i in items if _pos(i)] + [0]))
    out = ["|CL", art]
    if menu.get("art_labels"):                        # Texte kommen von der BBS: alle sichtbaren Punkte mit Lage zeichnen
        for n, item in enumerate(items):
            if _pos(item):
                out.append(_art_label(s, item, n == sel and _lightbar(s), True))
    elif sel >= 0 and _lightbar(s):
        out.append(_art_label(s, items[sel], True))
    py = menu.get("prompt_y")
    py = py if isinstance(py, int) and py >= 1 else s.term.height
    if netbox.wanted(menu):                           # unten im Bild, über der Eingabezeile, nie über den Punkten
        box = netbox.lines(s, s.term.width - 4)
        top = min(py, s.term.height) - 1 - len(box)
        if box and top > max([_pos(i)[1] for i in items if _pos(i)] + [0]):
            out += [s.term.goto(3, top + n) + line for n, line in enumerate(box)]
    out.append(s.term.goto(1, py))
    await s.term.send("".join(out), s.ctx())


def art_size(art: str) -> Tuple[int, int]:
    """Breite und Höhe eines Bildes (Pipe-Text): sichtbare Zeichen der breitesten Zeile, Anzahl der Zeilen."""
    lines = art.replace("|CL", "").replace("|RS", "").replace("|CR", "\n").rstrip("\n ").split("\n")
    return max([len(re.sub(r"\|[0-9]{2}|\|[A-Z]{2}", "", l.rstrip("\r"))) for l in lines] + [1]), len(lines)


async def popup(s, menu_id: str):
    """Ein Menü als Fenster über dem laufenden Bildschirm (zum Beispiel Esc im Editor). Das Bild `screen` des Menüs wird mittig
    gezeichnet, ohne den Bildschirm zu löschen, die Punkte stehen an ihrer Stelle im Bild. Pfeile und Enter oder die Taste wählen,
    Esc schließt. Liefert den gewählten Punkt, None (mit Esc geschlossen) oder False (kein Menü, kein Bild, zu kleines Fenster:
    dann gilt der Rückfall des Aufrufers)."""
    menu = s.theme.menus().get(menu_id)
    art = _art(s, menu) if menu else None
    if not art:
        return False
    w, h = art_size(art)
    cols, rows = s.term.columns, s.term.height
    if w > cols or h > rows:
        return False
    ox, oy = (cols - w) // 2, max(0, (rows - h) // 2)
    items = [i for i in _visible(s, menu) if _pos(i)]
    if not items:
        return False
    moved = [{**i, "x": i["x"] + ox, "y": i["y"] + oy} for i in items]
    lines = art.replace("|CL", "").replace("|RS", "").replace("|CR", "\n").rstrip("\n ").split("\n")
    out = ["|16|07"]
    for n, line in enumerate(lines):
        out.append(s.term.goto(ox + 1, oy + 1 + n) + line.rstrip("\r") + "|16|07")
    sel = 0

    async def paint(selected: int) -> None:
        text = "".join(_art_label(s, it, n == selected and _lightbar(s), True) for n, it in enumerate(moved))
        await s.term.send(text + s.term.goto(1, s.term.height), s.ctx())

    await s.term.send("".join(out), s.ctx())
    await paint(sel)
    while True:
        key = await s.term.read_key()
        if key == "ESC":
            return None
        if key in ("UP", "DOWN", "LEFT", "RIGHT"):
            new = _neighbour(moved, sel, key)
            if new != sel:
                sel = new
                await paint(sel)
        elif key == "ENTER" and _lightbar(s):
            return items[sel]
        elif len(key) == 1:
            hit = [n for n, i in enumerate(items) if str(i["key"]).upper() == key.upper()]
            if hit:
                return items[hit[0]]


async def _animate(s, read):
    """Lauftexte weiterschieben, solange auf die Taste gewartet wird."""
    run = getattr(s.term, "animate", None)
    return await (run(read) if run else read)


def _stop_tickers(s) -> None:
    getattr(s.term, "stop_tickers", lambda: None)()


async def _draw(s, menu_id: str, menu: Dict[str, Any], items, sel: int) -> int:
    title = s.t(menu["title"])
    header = s.theme.screen("menu_" + menu_id, s.lang, s.term.columns)
    if header is None:
        bar = "═" * max(2, s.term.width - len(title) - 7)
        header = "|CL|09══[ |15%s|09 ]%s|07\n\n" % (title, bar)
    top = header.count("\n") + 1
    out = [header]
    for n, item in enumerate(items):
        out.append(_line(s, item, n == sel and _lightbar(s)) + "\n")
    if netbox.wanted(menu):
        box = netbox.lines(s, s.term.width - 2)
        if box and top + len(items) + len(box) + 3 <= s.term.height:
            out.append("\n" + "".join(line + "\n" for line in box))
    mode = (s.user or {}).get("menu_mode", "")
    hint = "menu.hint.line" if mode == "line" else "menu.hint" if _lightbar(s) else "menu.hint.plain"
    out.append("\n|08%s|07\n" % s.t(hint))
    await s.term.send("".join(out), s.ctx())
    return top


async def _paint(s, top: int, items, n: int, selected: bool) -> None:
    text = s.term.goto(1, top + n) + _line(s, items[n], selected)
    await s.term.send(text, s.ctx())


def allowed(s, menu: Dict[str, Any]) -> bool:
    """Darf der Anrufer dieses Menü oder diesen Punkt? Stufe (`level`) und Ausdruck (`acs`)."""
    if s.level < menu.get("level", 0):
        return False
    return not menu.get("acs") or (s.user is not None and s.server.db.acs_ok(menu["acs"], s.user["id"], s.level))


def _resolve(s, menu_id: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Das Menü, das wirklich geöffnet wird: ohne Zugriff das Ausweichmenü (`fallback`), sonst keines."""
    menus, seen = s.theme.menus(), set()
    while menu_id in menus and menu_id not in seen:
        seen.add(menu_id)
        if allowed(s, menus[menu_id]):
            return menu_id, menus[menu_id]
        menu_id = str(menus[menu_id].get("fallback") or "")
    return menu_id, None


async def run_menu(s, menu_id: str) -> None:
    menu_id, menu = _resolve(s, menu_id)
    if not menu:
        return
    depth = getattr(s, "menu_depth", 0)
    if depth >= MAX_DEPTH:
        await s.say("menu.toodeep")
        return await s.pause()
    s.menu_depth = depth + 1
    try:
        await _menu_loop(s, menu_id, menu)
    finally:
        s.menu_depth = depth


TIMER_MIN, TIMER_MAX = 5, 3600


def _timer(menu: Dict[str, Any]) -> Optional[Tuple[int, Any]]:
    """`"timer": {"seconds": 30, "action": "..."}` eines Menüs, sonst None."""
    t = menu.get("timer")
    if not isinstance(t, dict):
        return None
    seconds = t.get("seconds")
    if type(seconds) is not int or not TIMER_MIN <= seconds <= TIMER_MAX or not specs(t.get("action")):
        return None
    return seconds, t["action"]


async def _menu_loop(s, menu_id: str, menu: Dict[str, Any]) -> None:
    if menu.get("on_enter") and await run_action(s, menu["on_enter"]) == "back":
        return                                    # Auto-Ausführung beim Betreten, `back` verlässt das Menü gleich wieder
    sel, redraw, top = 0, True, 1
    timer, fired = _timer(menu), False              # der Timer läuft je Ruhepause nur einmal
    art_mode = False
    while True:
        await s.enforce_limits()
        items = _visible(s, menu)
        if not items:
            return
        own_bar = barcolor.resolve(menu.get("bar"))
        if own_bar:
            items = [{**i, "hl": i.get("hl") or own_bar} for i in items]
        art = _art(s, menu)
        if art is not None and menu.get("doors") and (s.term.height < 24 or s.term.columns < 80 or any(
                not _pos(i) for i in items if str(i.get("action", "")).startswith("door:"))):
            art = None                                # kleines Fenster oder mehr Spiele als Plätze im Bild: lieber die ganze Liste zeigen
        art_mode = art is not None
        if art_mode:                                  # eigene ANSI-Datei: Punkte mit x/y sind per Pfeiltasten wählbar
            sel = sel if 0 <= sel < len(items) and _pos(items[sel]) else _first_pos(items)
        else:
            sel = min(max(sel, 0), len(items) - 1)
        s.activity = menu_id
        if redraw:
            if art_mode:
                await _draw_art(s, menu, art, items, sel)
            else:
                top = await _draw(s, menu_id, menu, items, sel)
            redraw = False
        mode = (s.user or {}).get("menu_mode", "")
        if mode == "line":                        # Befehl tippen und Enter: schützt vor versehentlichen Tasten, gut bei Verzögerung
            await s.say("menu.prompt", nl=False)
            await s.term.send("|15")
            typed = (await s.term.read_line(8)).strip()
            key = typed[:1] if typed else ""
            if not key:
                continue
        elif timer and not fired:
            await _mouse(s, True)
            key = await _animate(s, s.term.read_key_within(timer[0]))
            if key is None:
                fired = True
                _stop_tickers(s)
                await s.term.send("|CL" if art_mode else "\n")
                if await run_action(s, timer[1]) == "back":
                    return
                redraw = True
                continue
        else:
            await _mouse(s, True)
            key = await _animate(s, s.term.read_key())
        await _mouse(s, False)                    # nur im Menü an: sonst kann man nirgends Text markieren
        if key and key.startswith("MOUSE:"):
            x, y = (int(v) for v in key.split(":")[1:])
            hit = _clicked(s, items, x, y, art_mode, top, bool(menu.get("art_labels")))
            if hit is None:
                fired = False
                continue
            key = items[hit]["key"]
        fired = False
        jump = _nav_target(items, sel, key) if _lightbar(s) else None
        if jump is not None:                          # eigene Verdrahtung des Punktes geht vor der üblichen Nachbarschaft
            if art_mode:
                keys = bool(menu.get("art_labels"))
                await s.term.send(_art_label(s, items[sel], False, keys) + _art_label(s, items[jump], True, keys)
                                  + s.term.goto(1, menu["prompt_y"] if isinstance(menu.get("prompt_y"), int)
                                                and menu["prompt_y"] >= 1 else s.term.height), s.ctx())
            else:
                await _paint(s, top, items, sel, False)
                await _paint(s, top, items, jump, True)
                await s.term.send(s.term.goto(1, top + len(items) + 3))
            sel = jump
            continue
        if key == "ESC" and s.menu_depth > 1:        # zurück ins vorherige Menü, auch ohne Punkt „Zurück“
            return
        if art_mode and key in ("UP", "DOWN", "LEFT", "RIGHT"):
            if _lightbar(s) and sel >= 0:
                new = _neighbour(items, sel, key)
                if new != sel:
                    keys = bool(menu.get("art_labels"))
                    await s.term.send(_art_label(s, items[sel], False, keys) + _art_label(s, items[new], True, keys)
                                      + s.term.goto(1, menu["prompt_y"] if isinstance(menu.get("prompt_y"), int)
                                                    and menu["prompt_y"] >= 1 else s.term.height), s.ctx())
                    sel = new
            continue
        if key in ("UP", "DOWN") and _lightbar(s):
            new = (sel + (-1 if key == "UP" else 1)) % len(items)
            await _paint(s, top, items, sel, False)
            await _paint(s, top, items, new, True)
            await s.term.send(s.term.goto(1, top + len(items) + 3))
            sel = new
            continue
        if key == "?":
            redraw = True
            continue
        if key == "ENTER":
            if mode == "hotkeys" or sel < 0:
                continue                          # „nur Hotkeys“ oder kein wählbarer Punkt: Enter löst nichts aus
            item = items[sel]
        elif len(key) == 1:
            found = [n for n, i in enumerate(items) if i["key"].upper() == key.upper()]
            if not found:
                continue
            sel = found[0]
            item = items[sel]
        else:
            continue
        _stop_tickers(s)
        if art_mode:
            await s.term.send("|CL")              # die Aktion beginnt auf leerem Bildschirm, nicht mitten in der Grafik
        elif mode != "line":                      # im Zeilenmodus hat die Eingabe die Zeile schon beendet
            await s.term.send("\n" if not _lightbar(s) else "|CR")
        if await run_action(s, item.get("actions") or item.get("action")) == "back":
            return
        if menu.get("after") and await run_action(s, menu["after"]) == "back":      # nach jedem gewählten Punkt
            return
        redraw = True


def check_menus(menus: Dict[str, Any], lang_tables: Dict[str, Dict[str, str]], extra: Any = ()) -> List[str]:
    """Prüft menus.json auf Fehler, die erst im Betrieb auffallen würden. Liefert lesbare Meldungen (leer = in Ordnung).
    `extra`: Aktionen von Plugins, die in diesem Prozess nicht geladen sind."""
    problems: List[str] = []
    if not isinstance(menus, dict) or "main" not in menus:
        return ["Das Menü „main“ fehlt."]

    def known(spec: Any, where: str) -> None:
        for one in specs(spec):
            cond, name, arg = split_cond(one)
            name = canon(name)
            if cond and acs.validate(cond):
                problems.append("%s: Bedingung „[%s]“: %s." % (where, cond, acs.validate(cond)))
            if name not in ACTIONS and name not in extra and name not in RETIRED:
                problems.append("%s: unbekannte Aktion „%s“." % (where, name))
            elif name in ("goto", "gosub") and arg.strip() not in menus:
                problems.append("%s: Menü „%s“ gibt es nicht." % (where, arg.strip()))

    for mid, menu in menus.items():
        if not isinstance(menu, dict) or not isinstance(menu.get("items"), list):
            problems.append("Menü „%s“: „items“ fehlt." % mid)
            continue
        for lang, table in lang_tables.items():
            if menu.get("title") not in table:
                problems.append("Menü „%s“: Titeltext „%s“ fehlt in %s." % (mid, menu.get("title"), lang))
        if menu.get("on_enter"):
            known(menu["on_enter"], "Menü „%s“ (on_enter)" % mid)
        if menu.get("after"):
            known(menu["after"], "Menü „%s“ (after)" % mid)
        if menu.get("acs") and acs.validate(str(menu["acs"])):
            problems.append("Menü „%s“: „acs“: %s." % (mid, acs.validate(str(menu["acs"]))))
        if mid == "main" and (menu.get("acs") or menu.get("level")):
            problems.append("Menü „main“: Das Hauptmenü darf keinen Zugriffsschutz haben, sonst sperrst du Anrufer aus.")
        if menu.get("fallback") and menu["fallback"] not in menus:
            problems.append("Menü „%s“: Ausweichmenü „%s“ gibt es nicht." % (mid, menu["fallback"]))
        if menu.get("timer") is not None:
            if _timer(menu) is None:
                problems.append("Menü „%s“: „timer“ braucht „seconds“ (%d bis %d) und „action“." % (mid, TIMER_MIN, TIMER_MAX))
            else:
                known(menu["timer"]["action"], "Menü „%s“ (timer)" % mid)
        if menu.get("screen") is not None and not (isinstance(menu["screen"], str) and SCREEN_NAME.match(menu["screen"])):
            problems.append("Menü „%s“: „screen“ ist kein gültiger Dateiname (Buchstaben, Ziffern, _ und -)." % mid)
        if menu.get("key_look") is not None and "%K" not in str(menu["key_look"]):
            problems.append("Menü „%s“: „key_look“ braucht %%K für die Taste, zum Beispiel [%%K]." % mid)
        if menu.get("art_labels") is not None and not isinstance(menu["art_labels"], bool):
            problems.append("Menü „%s“: „art_labels“ ist wahr oder falsch (true/false)." % mid)
        if menu.get("doors") is not None and not (menu["doors"] is True or isinstance(menu["doors"], dict)):
            problems.append("Menü „%s“: „doors“ ist true oder eine Angabe wie {\"x\": [4, 42], \"y\": 5, \"rows\": 5, \"width\": 34}." % mid)
        if menu.get("bar") is not None and barcolor.resolve(menu["bar"]) is None:
            problems.append("Menü „%s“: „bar“ ist ein Farbname (blue, cyan, ...) oder ein Code wie |17|15." % mid)
        if menu.get("prompt_y") is not None and not (isinstance(menu["prompt_y"], int) and 1 <= menu["prompt_y"] <= 255):
            problems.append("Menü „%s“: „prompt_y“ muss eine Zeilennummer von 1 bis 255 sein." % mid)
        keys: Dict[str, int] = {}
        for n, item in enumerate(menu["items"], 1):
            where = "Menü „%s“, Punkt %d" % (mid, n)
            if not isinstance(item, dict) or not item.get("key") or not (item.get("action") or item.get("actions")):
                problems.append("%s: „key“ und „action“ nötig." % where)
                continue
            k = str(item["key"]).upper()
            if k in keys:
                problems.append("%s: Taste „%s“ ist schon bei Punkt %d vergeben." % (where, item["key"], keys[k]))
            keys[k] = n
            known(item.get("actions") or item.get("action"), where)
            for field in ("x", "y", "width"):
                v = item.get(field)
                if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 255):
                    problems.append("%s: „%s“ muss eine Zahl von 1 bis 255 sein." % (where, field))
            if (item.get("x") is None) != (item.get("y") is None):
                problems.append("%s: „x“ und „y“ gehören zusammen." % where)
            nav = item.get("nav")
            if nav is not None:
                have = {str(i.get("key", "")).upper() for i in menu["items"] if isinstance(i, dict)}
                if not isinstance(nav, dict) or any(k.upper() not in NAV_KEYS or str(v).upper() not in have for k, v in nav.items()):
                    problems.append("%s: „nav“ ordnet Tasten (up, down …) vorhandenen Punkten dieses Menüs zu." % where)
            for field in ("fg", "hl", "keyfg"):
                if item.get(field) is not None and not (isinstance(item[field], str) and len(item[field]) <= 20
                                                        and re.fullmatch(r"(\|\d\d)+", item[field])):
                    problems.append("%s: „%s“ besteht aus Farbcodes wie |15 oder |17|15." % (where, field))
            for lang, table in lang_tables.items():
                if item.get("text") not in table:
                    problems.append("%s: Text „%s“ fehlt in %s." % (where, item.get("text"), lang))
    return problems
