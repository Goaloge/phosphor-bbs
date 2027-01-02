"""Ordner-Navigation für Nachrichten- und Dateibereiche.

Ordner enthalten Unterordner und Bereiche und lassen sich beliebig tief verschachteln. Ein Ordner mit Stufe,
Gruppen oder Zugriffs-Ausdruck verbirgt alles darin (siehe `Database.hidden_folders`). Normale Benutzer sehen nur
Ordner, in denen mindestens ein für sie sichtbarer Bereich liegt; Sysops sehen alle.
"""
from __future__ import annotations

import re

from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from . import listview
from .terminal import esc

OpenArea = Callable[[Dict[str, Any]], Awaitable[None]]
MAX_DEPTH = 32


def entries(db, kind: str, level: int, user_id: int):
    """Liefert (Ordner, Bereiche, Ordner-nach-Nummer) für diesen Benutzer, mit rekursiv summierten Zahlen je Ordner."""
    areas = db.areas(level, user_id) if kind == "m" else db.file_areas(level, user_id)
    folders = db.list_folders(kind)
    hidden = db.hidden_folders(kind, user_id, level)
    by_id = {f["id"]: f for f in folders}
    key_new = "unread" if kind == "m" else "new"
    for f in folders:
        f.update(areas_inside=0, total=0, new=0)
    for a in areas:
        if a.get("folder_id") not in by_id:
            a["folder_id"] = None                                       # verwaister Verweis: Wurzel
        fid, depth = a["folder_id"], 0
        while fid is not None and depth < MAX_DEPTH:
            f = by_id[fid]
            f["areas_inside"] += 1
            f["total"] += a["total"]
            f["new"] += a[key_new]
            fid, depth = f["parent_id"] if f["parent_id"] in by_id else None, depth + 1
    shown = [f for f in folders if f["id"] not in hidden and (f["areas_inside"] or level >= 200)]
    return shown, areas, by_id


def name_width(labels: List[str], columns: int) -> int:
    """Breite der Namensspalte: so breit wie der längste Name (mindestens 22), solange die Zahlen noch daneben passen."""
    return min(max([22] + [len(x) for x in labels]), max(22, columns - 41))


def widen(header: str, extra: int) -> str:
    """Die Spaltenüberschrift mitwachsen lassen: die erste große Lücke (hinter „Bereich“) wird länger."""
    return re.sub(r" {3,}", lambda m: m.group(0) + " " * extra, header, count=1)


def heading_line(title: str, columns: int, template: str = "", char: str = "") -> str:
    """Trennzeile aus der Vorlage `list.heading`: `{title}` ist der Text, `{line}` füllt den Rest der Breite mit `char`."""
    width = max(20, min(columns - 6, 72))
    template = template if "{title}" in template else "|09─ |14{title} |09{line}|07"
    used = listview.visible_len(template.replace("{title}", "").replace("{line}", ""))
    title = title[:max(1, width - used - 2)]
    fill = (char.strip() or "─")[:1] * max(2, width - used - len(title))
    return template.replace("{title}", esc(title)).replace("{line}", fill)


def breadcrumb(by_id: Dict[int, Dict[str, Any]], cur: Optional[int]) -> List[str]:
    names: List[str] = []
    while cur is not None and cur in by_id and len(names) < MAX_DEPTH:
        names.append(by_id[cur]["name"])
        cur = by_id[cur]["parent_id"]
    return list(reversed(names))


def _inside(by_id: Dict[int, Dict[str, Any]], area: Dict[str, Any], root: Optional[int]) -> bool:
    """Liegt der Bereich in Ordner `root` (oder tiefer)? Ohne `root`: überall."""
    if root is None:
        return True
    fid, depth = area.get("folder_id"), 0
    while fid is not None and depth < MAX_DEPTH:
        if fid == root:
            return True
        fid, depth = (by_id[fid]["parent_id"] if fid in by_id else None), depth + 1
    return False


def _matches(a: Dict[str, Any], word: str) -> bool:
    return word in ("%s %s %s" % (a["name"], a["tag"], a.get("description", ""))).lower()


async def _subscribe_keys(s, ev: str, rows, at: int, areas, by_id, cur, off, only, word) -> None:
    """Abonnieren in der Brettliste (S: das Brett unter dem Balken oder alles im Ordner, A/N: alle sichtbaren an/aus)."""
    db, uid = s.server.db, s.user["id"]
    if ev == "S":
        what, item = rows[at]
        targets = [a for a in areas if _inside(by_id, a, item["id"])] if what == "f" else [item]
        on = any(a["id"] in off for a in targets)                    # irgendwo noch aus: alle an, sonst alle aus
        db.set_newscan_many(uid, [a["id"] for a in targets], on)
        return
    targets = [a for a in areas if _inside(by_id, a, cur) and (not word or _matches(a, word))]
    targets = [a for a in targets if (a["id"] in off) == (ev == "A")]          # nur, was sich ändern würde
    if targets and listview.enabled(s):
        await s.term.send("\r\x1b[K")                                  # die Frage ersetzt die Tastenzeile
    if targets and await s.confirm("tree.sub.all.ask" if ev == "A" else "tree.sub.none.ask", ev == "A", n=len(targets)):
        db.set_newscan_many(uid, [a["id"] for a in targets], ev == "A")


async def browse(s, kind: str, open_area: OpenArea, title_key: str, header_key: str, prompt_key: str,
                 none_key: str, pre_header=None) -> None:
    """Zeigt den Ordnerbaum als nummerierte Liste. Zahl = Ordner öffnen bzw. Bereich lesen, Enter = eine Ebene höher
    (auf der obersten Ebene: zurück ins Menü)."""
    db = s.server.db
    cur: Optional[int] = None
    last: Dict[Optional[int], int] = {}                                 # zuletzt gewählte Zeile je Ordner (Lightbar)
    only, word = False, ""                                              # Nachrichtenbereiche: nur Abos zeigen, Suchwort
    while True:
        folders, areas, by_id = entries(db, kind, s.level, s.user["id"])
        off = db.newscan_off(s.user["id"]) if kind == "m" else set()
        if cur is not None and cur not in {f["id"] for f in folders}:
            cur = None                                                  # Ordner wurde inzwischen gelöscht oder gesperrt
        subs = [f for f in folders if (f["parent_id"] if f["parent_id"] in by_id else None) == cur]
        here = [a for a in areas if a["folder_id"] == cur]
        if not subs and not here and cur is None:
            await s.say(none_key)
            return await s.pause()
        if kind == "m" and word:                                        # Suche: Treffer aus allen Ordnern, ohne Ordnerzeilen
            subs, here = [], [a for a in areas if _matches(a, word) and not (only and a["id"] in off)]
        elif kind == "m" and only:
            here = [a for a in here if a["id"] not in off]
            subs = [f for f in subs if any(a["id"] not in off and _inside(by_id, a, f["id"]) for a in areas)]
        rows: List[Tuple[str, Dict[str, Any]]] = [("f", f) for f in subs] + [("a", a) for a in here]
        key_new = "unread" if kind == "m" else "new"
        under = db.area_headings(kind)
        above: Dict[int, str] = {}                                      # Zeile -> Trennzeile direkt darüber
        over = db.folder_headings(kind)
        previous = ""
        for n, (what, item) in enumerate(rows):
            title = under.get(item["id"], "") if what == "a" else over.get(item["id"], "")
            if title and title != previous:
                above[n] = heading_line(title, s.term.width, s.t("list.heading"), s.t("list.heading.char"))
            previous = title

        def label_of(what: str, item: Dict[str, Any]) -> str:
            label = "[+] " + item["name"] if what == "f" else item["name"]
            if kind == "m" and what == "a":
                label = ("  " if item["id"] in off else "* ") + label       # * = abonniert
            return label

        wide = name_width([label_of(what, item) for what, item in rows], s.term.width)
        gap = 1 if wide > 22 else 0                                      # lange Namen: Abstand zur Zahl
        # fünfstellige Zähler (CD-Bereiche): die Spalte „Neu“ für alle Zeilen breiter machen statt einzelne zu verschieben
        digits = max([4] + [len(str(item[key_new if what == "a" else "new"])) for what, item in rows])
        room = max(0, s.term.width - 20 - wide - gap - (digits - 4))         # bis an den Rahmen
        columns = widen(s.t(header_key), wide + gap - 22)

        def lines(n: int) -> List[str]:
            return ([listview.HEADING + above[n]] if n in above else []) + [line(n)]

        def line(n: int) -> str:
            what, item = rows[n]
            new = item[key_new if what == "a" else "new"]
            label = label_of(what, item)
            return s.t("list.row.area" if what == "a" else "list.row.folder", nr="%2d" % (n + 1), name=listview.field(label, wide) + " " * gap,
                       total="%5d" % item["total"], new="%*d" % (digits, new), newcolor=s.t("list.new" if new else "list.zero"),
                       desc=listview.field(item["description"], room, pad=False))

        extra = await pre_header() if pre_header else ""
        if kind == "m" and (only or word):
            shown = [s.t("tree.sub.filter.subs")] if only else []
            shown += [s.t("tree.sub.filter.find", word=esc(word))] if word else []
            extra = (extra or "") + s.t("tree.sub.filter", what=" · ".join(shown)) + "\n"
        path = s.t("tree.path", path=esc(" / ".join(breadcrumb(by_id, cur)))) + "\n" if cur is not None else ""
        head = s.t(title_key) + "\n" + (extra or "") + path + columns + "\n"
        if rows and listview.enabled(s):                                  # Lightbar: Pfeile, Bild auf/ab, Enter öffnet
            info = [x for x in (extra or "").split("\n") + path.split("\n") if x]
            layout = listview.Layout("head_messages" if kind == "m" else "head_files", listview.plain_title(s.t(title_key)),
                                     columns, tuple(info))
            ev, at = await listview.pick(s, len(rows), lines, header=head, hint=s.t("tree.hint.sub" if kind == "m" else "tree.hint"),
                                         keys="SFANW/" if kind == "m" else "", start=last.get(cur, 0), layout=layout)
            if ev in ("S", "A", "N"):
                last[cur] = at
                await _subscribe_keys(s, ev, rows, at, areas, by_id, cur, off, only, word)
                continue
            if ev == "W":                                                 # im markierten Brett schreiben
                from . import messages
                last[cur] = at
                what, item = rows[at]
                if what == "a":
                    await s.term.send("|CL")
                    await messages.post_in(s, item)
                continue
            if ev == "F":
                only, last[cur] = not only, 0
                continue
            if ev == "/":
                await s.term.send("\r\x1b[K")
                word, last[cur] = (await s.prompt("tree.sub.search", 30)).strip().lower(), 0
                continue
            if ev == "enter":
                last[cur] = at
                what, item = rows[at]
                if what == "f":
                    cur = item["id"]
                else:
                    await s.term.send("|CL")                              # sonst klebt eine Meldung an der Hinweiszeile
                    await open_area(item)
                continue
            if cur is None:
                return
            last.pop(cur, None)
            parent = by_id[cur]["parent_id"] if cur in by_id else None
            cur = parent if parent in by_id else None
            continue
        await s.term.send(head)
        if not rows:
            await s.say("tree.empty")
        for n in range(len(rows)):
            if n in above:
                await s.term.send(above[n] + "|07\n")
            await s.term.send(listview.expand(line(n), mark="") + "\n")
        raw = (await s.prompt(prompt_key, 30 if kind == "m" else 4)).strip()
        if kind == "m" and raw:                                           # ohne Lightbar: s3, f, a, n und /wort
            up = raw.upper()
            if up[0] == "S" and up[1:].isdigit() and 1 <= int(up[1:]) <= len(rows):
                await _subscribe_keys(s, "S", rows, int(up[1:]) - 1, areas, by_id, cur, off, only, word)
                continue
            if up in ("A", "N"):
                await _subscribe_keys(s, up, rows, 0, areas, by_id, cur, off, only, word)
                continue
            if up == "F":
                only = not only
                continue
            if raw[0] == "/":
                word = raw[1:].strip().lower()
                continue
        if not raw:
            if cur is None:
                return
            parent = by_id[cur]["parent_id"] if cur in by_id else None
            cur = parent if parent in by_id else None
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(rows):
            what, item = rows[int(raw) - 1]
            if what == "f":
                cur = item["id"]
            else:
                await open_area(item)
