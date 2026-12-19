"""Ordner-Navigation für Nachrichten- und Dateibereiche.

Ordner enthalten Unterordner und Bereiche und lassen sich beliebig tief verschachteln. Ein Ordner mit Stufe,
Gruppen oder Zugriffs-Ausdruck verbirgt alles darin (siehe `Database.hidden_folders`). Normale Benutzer sehen nur
Ordner, in denen mindestens ein für sie sichtbarer Bereich liegt; Sysops sehen alle.
"""
from __future__ import annotations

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


async def browse(s, kind: str, open_area: OpenArea, title_key: str, header_key: str, prompt_key: str,
                 none_key: str, pre_header=None) -> None:
    """Zeigt den Ordnerbaum als nummerierte Liste. Zahl = Ordner öffnen bzw. Bereich lesen, Enter = eine Ebene höher
    (auf der obersten Ebene: zurück ins Menü)."""
    db = s.server.db
    cur: Optional[int] = None
    last: Dict[Optional[int], int] = {}                                 # zuletzt gewählte Zeile je Ordner (Lightbar)
    while True:
        folders, areas, by_id = entries(db, kind, s.level, s.user["id"])
        if cur is not None and cur not in {f["id"] for f in folders}:
            cur = None                                                  # Ordner wurde inzwischen gelöscht oder gesperrt
        subs = [f for f in folders if (f["parent_id"] if f["parent_id"] in by_id else None) == cur]
        here = [a for a in areas if a["folder_id"] == cur]
        if not subs and not here and cur is None:
            await s.say(none_key)
            return await s.pause()
        rows: List[Tuple[str, Dict[str, Any]]] = [("f", f) for f in subs] + [("a", a) for a in here]
        key_new = "unread" if kind == "m" else "new"
        under = db.area_headings(kind)
        above: Dict[int, str] = {}                                      # Zeile -> Trennzeile direkt darüber
        previous = ""
        for n, (what, item) in enumerate(rows):
            if what == "a":
                title = under.get(item["id"], "")
                if title and title != previous:
                    above[n] = heading_line(title, s.term.width, s.t("list.heading"), s.t("list.heading.char"))
                previous = title

        def lines(n: int) -> List[str]:
            return ([listview.HEADING + above[n]] if n in above else []) + [line(n)]

        def line(n: int) -> str:
            what, item = rows[n]
            new = item[key_new if what == "a" else "new"]
            label = "[+] " + item["name"] if what == "f" else item["name"]
            return s.t("list.row.area" if what == "a" else "list.row.folder", nr="%2d" % (n + 1), name=esc(label[:22].ljust(22)),
                       total="%5d" % item["total"], new="%4d" % new, newcolor=s.t("list.new" if new else "list.zero"),
                       desc=esc(item["description"][:30]))

        extra = await pre_header() if pre_header else ""
        path = s.t("tree.path", path=esc(" / ".join(breadcrumb(by_id, cur)))) + "\n" if cur is not None else ""
        head = s.t(title_key) + "\n" + (extra or "") + path + s.t(header_key) + "\n"
        if rows and listview.enabled(s):                                  # Lightbar: Pfeile, Bild auf/ab, Enter öffnet
            info = [x for x in (extra or "").split("\n") + path.split("\n") if x]
            layout = listview.Layout("head_messages" if kind == "m" else "head_files", listview.plain_title(s.t(title_key)),
                                     s.t(header_key), tuple(info))
            ev, at = await listview.pick(s, len(rows), lines, header=head, hint=s.t("tree.hint"),
                                         start=last.get(cur, 0), layout=layout)
            if ev == "enter":
                last[cur] = at
                what, item = rows[at]
                if what == "f":
                    cur = item["id"]
                else:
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
            await s.term.send(line(n) + "\n")
        raw = (await s.prompt(prompt_key, 4)).strip()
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
