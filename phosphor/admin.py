"""Admin-Konsole (nur Stufe 200+): Benutzer, Bereiche, Einstellungen, Nodes, Statistik, Logs, Wartung."""
from __future__ import annotations

from . import choice

import asyncio
import re
import time
from dataclasses import fields
from pathlib import Path
from typing import Any, List, Optional, Tuple

from .storage import StorageError
from . import access, acs, backup, iplists, maintenance, tree
from .files import filearea_add, human
from .menus import action
from .messages import _paged_raw, area_add
from .terminal import esc, render

ADMIN_LEVEL = 200
GROUP_NAME = re.compile(r"^[A-Za-z0-9_\-]{1,30}$")


def admin(name: str):
    """Registriert eine Menüaktion, die nur Sysops (Stufe 200+) ausführen dürfen."""
    def deco(fn):
        @action(name)
        async def wrapper(s, arg: str):
            if s.level < ADMIN_LEVEL:
                return await s.say("msg.noaccess")
            return await fn(s, arg)
        return fn
    return deco


def _ts(t: Optional[int]) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "-"


async def _ask_int(s, key: str, lo: int, hi: int, **kw: Any) -> Optional[int]:
    raw = (await s.prompt(key, 8, lo=lo, hi=hi, **kw)).strip()
    if raw.isdigit() and lo <= int(raw) <= hi:
        return int(raw)
    if raw:
        await s.say("adm.badnumber", lo=lo, hi=hi)
    return None


async def _ask_pick(s, key: str, count: int) -> Optional[str]:
    """Liest eine Zahl 1..count; gibt sonst den (kleingeschriebenen) Text zurück, leer = None."""
    raw = (await s.prompt(key, 8)).strip().lower()
    return raw or None


def parse_expiry(raw: str):
    """Ablaufdatum eingeben: `JJJJ-MM-TT`, `+30` (Tage ab heute) oder `-` (nie). Liefert Zeitstempel, None (nie),
    "" (nichts eingegeben) oder False (ungültig)."""
    if raw == "":
        return ""
    if raw == "-":
        return None
    try:
        if raw.startswith("+") and raw[1:].isdigit() and 0 < int(raw[1:]) <= 36500:
            return int(time.time()) + int(raw[1:]) * 86400
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            when = int(time.mktime(time.strptime(raw, "%Y-%m-%d")))
            return when if when > 0 else False
    except (ValueError, OverflowError):
        pass
    return False


# --- Benutzer ------------------------------------------------------------
@admin("adm_users")
async def adm_users(s, arg: str) -> None:
    db = s.server.db
    while True:
        users = db.list_users()
        await s.head("head_sysop", "adm.users.title", keep=True)
        await s.say("adm.users.header")
        rows = []
        for n, u in enumerate(users, 1):
            mark = "|12L" if u["locked"] else " "
            rows.append("|14%3d |15%s|07%4d %s|08%s|07 %4d %s" % (
                n, esc(u["handle"][:20].ljust(20)), u["level"], mark, _ts(u["last_login"]).ljust(17),
                u["call_count"], esc(u["location"][:14])))
        await _paged_raw(s, rows, max(5, s.term.height - 6))
        pick = await _ask_pick(s, "adm.users.prompt", len(users))
        if pick is None:
            return
        if pick.isdigit() and 1 <= int(pick) <= len(users):
            await _edit_user(s, users[int(pick) - 1]["id"])


async def _edit_user(s, uid: int) -> None:
    db = s.server.db
    while True:
        u = db.get_user(uid)
        is_self = uid == s.user["id"]
        tl = "default" if u["time_limit"] is None else ("unlimited" if u["time_limit"] == 0 else "%d min" % u["time_limit"])
        dl = "default" if u["dl_limit_mb"] is None else ("unlimited" if u["dl_limit_mb"] == 0 else "%d MB" % u["dl_limit_mb"])
        await s.say("adm.user.show", handle=esc(u["handle"]), level=u["level"],
                    locked=s.t("adm.yes") if u["locked"] else s.t("adm.no"),
                    email=esc(u["email"] or "-"), loc=esc(u["location"] or "-"),
                    last=_ts(u["last_login"]), calls=u["call_count"], tl=tl, dl=dl)
        groups = ", ".join(g["name"] for g in db.user_groups(uid)) or "-"
        factor = "default" if u["ratio_factor"] is None else "1:%d" % u["ratio_factor"]
        await s.say("adm.user.show2", groups=esc(groups), credits=human(max(0, access.balance(s.server.config, db, uid))),
                    factor=factor, free=s.t("adm.yes") if u["ratio_free"] else s.t("adm.no"),
                    up="%d (%s)" % (u["up_files"], human(u["up_bytes"])), dn="%d (%s)" % (u["dl_files"], human(u["dl_total"])))
        for line in (u.get("answers") or "").splitlines():
            await s.term.send("  |11%s |15%s|07\n" % tuple(esc(x) for x in line.split("\t", 1)))
        await s.say("adm.user.show3", exp=_ts(u["expires"]) if u["expires"] else "-", to=u["expire_to"])
        if u["no_idle"]:
            await s.say("adm.user.noidle")
        key = await choice.prompt(s, "adm.user.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k == "V":
            when = parse_expiry((await s.prompt("adm.user.expires", 12)).strip())
            if when is False:
                await s.say("adm.user.expires.bad")
            elif when != "":
                if when is None:
                    db.update_user(uid, expires=None)
                else:
                    lvl = await _ask_int(s, "adm.user.expireto", 0, 199)
                    if lvl is None:
                        continue
                    db.update_user(uid, expires=when, expire_to=lvl)
                s.server.audit("%s set expiry of %s to %s" % (s.user["handle"], u["handle"], "never" if when is None else _ts(when)))
        elif k in ("L", "K", "X") and is_self:
            await s.say("adm.user.self")
        elif k == "L":
            lvl = await _ask_int(s, "adm.user.level", 0, 255)
            if lvl is not None:
                db.update_user(uid, level=lvl)
                s.server.audit("%s set level of %s to %d" % (s.user["handle"], u["handle"], lvl))
        elif k == "K":
            db.update_user(uid, locked=0 if u["locked"] else 1)
            s.server.audit("%s %s %s" % (s.user["handle"], "unlocked" if u["locked"] else "locked", u["handle"]))
            if not u["locked"]:
                for sess in list(s.server.nodes.values()):
                    if sess.user and sess.user["id"] == uid:
                        sess.stream.writer.close()          # gesperrte Benutzer sofort trennen
        elif k == "P":
            pw = await s.prompt("pw.new", 64, mask=True)
            if len(pw) < s.server.config.min_password:
                await s.say("reg.pw.short", n=s.server.config.min_password)
            else:
                db.set_password(uid, await s.hash_password(pw), forced=True)
                s.server.audit("%s reset password of %s" % (s.user["handle"], u["handle"]))
                await s.say("pw.changed")
        elif k == "T":
            raw = (await s.prompt("adm.user.timelimit", 6)).strip()
            if raw == "" or raw.isdigit():
                db.update_user(uid, time_limit=int(raw) if raw else None)
        elif k == "D":
            raw = (await s.prompt("adm.user.dllimit", 8)).strip()
            if raw == "" or raw.isdigit():
                db.update_user(uid, dl_limit_mb=int(raw) if raw else None)
        elif k == "G":
            raw = (await s.prompt("adm.user.groups", 40)).strip()
            sign, name = raw[:1], raw[1:].strip()
            group = db.group_by_name(name) if sign in ("+", "-") else None
            if group is None:
                if raw:
                    await s.say("adm.groups.unknown", name=esc(raw[:30]))
            else:
                (db.add_to_group if sign == "+" else db.remove_from_group)(uid, group["id"])
                s.server.audit("%s %s %s %s group %s" % (s.user["handle"], "added" if sign == "+" else "removed",
                                                         u["handle"], "to" if sign == "+" else "from", group["name"]))
        elif k == "C":
            raw = (await s.prompt("adm.user.credits", 8)).strip()
            if re.fullmatch(r"-?\d{1,6}", raw) and int(raw):
                db.add_credits(uid, int(raw) * access.MB)
                s.server.audit("%s changed credits of %s by %s MB" % (s.user["handle"], u["handle"], raw))
            elif raw:
                await s.say("adm.badnumber", lo=-999999, hi=999999)
        elif k == "R":
            raw = (await s.prompt("adm.user.ratio", 4)).strip()
            if raw == "" or (raw.isdigit() and int(raw) <= 100):
                db.update_user(uid, ratio_factor=int(raw) if raw else None)
                s.server.audit("%s set ratio of %s to %s" % (s.user["handle"], u["handle"], raw or "default"))
        elif k == "N":
            db.update_user(uid, no_idle=0 if u["no_idle"] else 1)
            s.server.audit("%s set idle exemption of %s to %d" % (s.user["handle"], u["handle"], 0 if u["no_idle"] else 1))
        elif k == "E":
            db.update_user(uid, ratio_free=0 if u["ratio_free"] else 1)
            s.server.audit("%s set ratio exemption of %s to %d" % (s.user["handle"], u["handle"], 0 if u["ratio_free"] else 1))
        elif k == "X":
            if await s.confirm("adm.user.delete", default=False):
                s.server.audit("%s deleted (anonymized) %s" % (s.user["handle"], u["handle"]))
                db.anonymize_user(uid)
                for sess in list(s.server.nodes.values()):
                    if sess.user and sess.user["id"] == uid:
                        sess.stream.writer.close()


# --- Zugriffs-Ausdrücke ----------------------------------------------------
async def _acs_error(s, text: str, exc: "acs.AcsError") -> None:
    await s.term.send("|12%s|07\n    %s\n    %s^\n" % (esc(s.t("adm.acs.bad", why=str(exc))), esc(text), " " * exc.pos))


async def _edit_acs(s, kind: str, area_id: int, column: str, tag: str) -> None:
    db = s.server.db
    raw = (await s.prompt("adm.acs.ask", 200)).strip()
    if not raw:
        return
    if raw == "-":
        db.update_area(kind, area_id, **{column: ""})
        s.server.audit("%s cleared %s of %s area %s" % (s.user["handle"], column, kind, tag))
        return await s.say("adm.acs.cleared")
    err = acs.validate(raw)
    if err is not None:
        return await _acs_error(s, raw, err)
    db.update_area(kind, area_id, **{column: raw})
    s.server.audit("%s set %s of %s area %s to %r" % (s.user["handle"], column, kind, tag, raw))
    await s.say("adm.acs.saved", text=esc(acs.describe(raw)))


@admin("adm_acs")
async def adm_acs(s, arg: str) -> None:
    """Prüfwerkzeug: Ausdruck eingeben, sehen was er bedeutet und wer ihn heute erfüllt."""
    db = s.server.db
    await s.say("adm.acs.help")
    while True:
        raw = (await s.prompt("adm.acs.test", 200)).strip()
        if not raw:
            return
        err = acs.validate(raw)
        if err is not None:
            await _acs_error(s, raw, err)
            continue
        await s.say("adm.acs.means", text=esc(acs.describe(raw)))
        names = []
        for u in db.list_users():
            ctx = db.acs_context(u["id"])
            if ctx is not None and not u["locked"] and acs.matches(raw, ctx):
                names.append(u["handle"])
        await s.say("adm.acs.who", n=len(names), names=esc(", ".join(names[:25]) + (" ..." if len(names) > 25 else "") or "-"))


# --- Gruppen -------------------------------------------------------------
@admin("adm_groups")
async def adm_groups(s, arg: str) -> None:
    db = s.server.db
    while True:
        groups = db.list_groups()
        await s.head("head_sysop", "adm.groups.title", keep=True)
        if not groups:
            await s.say("adm.groups.none")
        for n, g in enumerate(groups, 1):
            extras = []
            if g["ratio_free"]:
                extras.append(s.t("adm.groups.free"))
            elif g["ratio_factor"] is not None:
                extras.append("1:%d" % g["ratio_factor"])
            if g["extra_minutes"]:
                extras.append("+%d min" % g["extra_minutes"])
            if g["extra_dl_mb"]:
                extras.append("+%d MB" % g["extra_dl_mb"])
            await s.term.send("|14%2d |15%s|11%4d |08%s|07\n" % (
                n, esc(g["name"][:20].ljust(20)), g["members"], esc(", ".join(extras))))
        pick = await _ask_pick(s, "adm.groups.prompt", len(groups))
        if pick is None:
            return
        if pick == "n":
            name = (await s.prompt("adm.groups.name", 30)).strip()
            if name and GROUP_NAME.match(name) and db.group_by_name(name) is None:
                db.create_group(name)
                s.server.audit("%s created group %s" % (s.user["handle"], name))
            elif name:
                await s.say("adm.groups.badname")
        elif pick.isdigit() and 1 <= int(pick) <= len(groups):
            await _edit_group(s, groups[int(pick) - 1]["id"])


async def _edit_group(s, gid: int) -> None:
    db = s.server.db
    while True:
        g = db.get_group(gid)
        members = db.group_members(gid)
        factor = "default" if g["ratio_factor"] is None else "1:%d" % g["ratio_factor"]
        await s.say("adm.group.show", name=esc(g["name"]), desc=esc(g["description"] or "-"), factor=factor,
                    free=s.t("adm.yes") if g["ratio_free"] else s.t("adm.no"), mins=g["extra_minutes"],
                    mb=g["extra_dl_mb"], members=len(members))
        key = await choice.prompt(s, "adm.group.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k == "R":
            name = (await s.prompt("adm.groups.name", 30)).strip()
            if name and GROUP_NAME.match(name) and (db.group_by_name(name) in (None, g) or name.lower() == g["name"].lower()):
                db.update_group(gid, name=name)
                s.server.audit("%s renamed group %s to %s" % (s.user["handle"], g["name"], name))
            elif name:
                await s.say("adm.groups.badname")
        elif k == "D":
            db.update_group(gid, description=(await s.prompt("adm.area.text", 60)).strip()[:100])
        elif k == "F":
            raw = (await s.prompt("adm.user.ratio", 4)).strip()
            if raw == "" or (raw.isdigit() and int(raw) <= 100):
                db.update_group(gid, ratio_factor=int(raw) if raw else None)
                s.server.audit("%s set ratio of group %s to %s" % (s.user["handle"], g["name"], raw or "default"))
        elif k == "E":
            db.update_group(gid, ratio_free=0 if g["ratio_free"] else 1)
            s.server.audit("%s set ratio exemption of group %s" % (s.user["handle"], g["name"]))
        elif k == "M":
            v = await _ask_int(s, "adm.group.minutes", 0, 1440)
            if v is not None:
                db.update_group(gid, extra_minutes=v)
        elif k == "B":
            v = await _ask_int(s, "adm.group.mb", 0, 100000)
            if v is not None:
                db.update_group(gid, extra_dl_mb=v)
        elif k in ("A", "V"):
            handle = (await s.prompt("adm.group.member", 30)).strip()
            user = db.get_user_by_handle(handle) if handle else None
            if user is None or user["system"]:
                if handle:
                    await s.say("adm.group.nouser", name=esc(handle[:30]))
            else:
                (db.add_to_group if k == "A" else db.remove_from_group)(user["id"], gid)
                s.server.audit("%s %s %s %s group %s" % (s.user["handle"], "added" if k == "A" else "removed",
                                                         user["handle"], "to" if k == "A" else "from", g["name"]))
        elif k == "L":
            await s.term.send("|15%s|07\n" % esc(", ".join(m["handle"] for m in members) or "-"))
            await s.pause()
        elif k == "X":
            if await s.confirm("adm.group.delete", default=False):
                db.delete_group(gid)
                s.server.audit("%s deleted group %s" % (s.user["handle"], g["name"]))
                return


# --- Bereiche ------------------------------------------------------------
@admin("adm_areas")
async def adm_areas(s, arg: str) -> None:
    """Bereiche und Ordner: durch den Baum navigieren, anlegen, bearbeiten, sortieren und verschieben."""
    kind = "f" if arg == "f" else "m"
    db = s.server.db
    cur: Optional[int] = None
    while True:
        folders = db.list_folders(kind)
        by_id = {f["id"]: f for f in folders}
        if cur is not None and cur not in by_id:
            cur = None
        up = lambda f: f["parent_id"] if f["parent_id"] in by_id else None
        subs = [f for f in folders if up(f) == cur]
        here = [a for a in db.all_areas(kind) if (a["folder_id"] if a["folder_id"] in by_id else None) == cur]
        await s.head("head_sysop", "adm.areas.title" + kind, keep=True)
        if cur is not None:
            await s.say("adm.tree.path", path=esc(" / ".join(tree.breadcrumb(by_id, cur))))
        rows = [("folder", f) for f in subs] + [("area", a) for a in here]
        if not rows:
            await s.say("tree.empty")
        for n, (what, item) in enumerate(rows, 1):
            if what == "folder":
                await s.term.send("|14%2d |11%s|07%-9d%4d |08%s|07\n" % (
                    n, esc(("[+] " + item["name"])[:22].ljust(22)), item["read_level"], item["areas"] + item["subfolders"],
                    s.t("adm.tree.foldertag")))
            else:
                lv = ("%d/%d/%d" % (item["read_level"], item["download_level"], item["upload_level"]) if kind == "f"
                      else "%d/%d" % (item["read_level"], item["write_level"]))
                await s.term.send("|14%2d |15%s|11%-9s|07%4d |08%s|07\n" % (
                    n, esc(item["name"][:22].ljust(22)), lv, item["items"], esc(item["tag"])))
        raw = (await s.prompt("adm.tree.prompt", 8)).strip().lower()
        if not raw:
            if cur is None:
                return
            cur = up(by_id[cur])
        elif raw == "n":
            before = {a["id"] for a in db.all_areas(kind)}
            await (area_add if kind == "m" else filearea_add)(s, "")
            for a in db.all_areas(kind):
                if a["id"] not in before and cur is not None:
                    db.move_area(kind, a["id"], cur)
        elif raw == "o":
            await _new_folder(s, kind, cur)
        elif raw == "e" and cur is not None:
            parent = up(by_id[cur])
            if await _edit_folder(s, kind, cur):
                cur = parent
        else:
            m = re.fullmatch(r"([udm]?)(\d{1,4})", raw)
            if not m or not 1 <= int(m.group(2)) <= len(rows):
                continue
            what, item = rows[int(m.group(2)) - 1]
            if m.group(1) in ("u", "d"):
                if db.reorder(kind, what, item["id"], -1 if m.group(1) == "u" else 1):
                    s.server.audit("%s moved %s %s %s" % (s.user["handle"], kind, what, "up" if m.group(1) == "u" else "down"))
            elif m.group(1) == "m":
                exclude = ({item["id"]} | db.folder_descendants(kind, item["id"])) if what == "folder" else set()
                target = await _pick_folder(s, kind, exclude)
                if target is not None:
                    dest = target[0]
                    (db.move_folder if what == "folder" else db.move_area)(kind, item["id"], dest)
                    s.server.audit("%s moved %s %s to folder %s" % (s.user["handle"], kind, what, dest))
            elif what == "folder":
                cur = item["id"]
            else:
                await _edit_area(s, kind, item["id"])


async def _pick_folder(s, kind: str, exclude: set) -> Optional[Tuple[Optional[int]]]:
    """Zielordner wählen. Liefert (id,) – id None = oberste Ebene – oder None bei Abbruch."""
    db = s.server.db
    folders = [f for f in db.list_folders(kind) if f["id"] not in exclude]
    by_id = {f["id"]: f for f in db.list_folders(kind)}
    await s.say("adm.folder.move.title")
    await s.term.send("|14 0 |15%s|07\n" % esc(s.t("adm.folder.top")))
    for n, f in enumerate(folders, 1):
        await s.term.send("|14%2d |15%s|07\n" % (n, esc(" / ".join(tree.breadcrumb(by_id, f["id"])))))
    raw = (await s.prompt("adm.folder.move.prompt", 4)).strip()
    if raw == "0":
        return (None,)
    if raw.isdigit() and 1 <= int(raw) <= len(folders):
        return (folders[int(raw) - 1]["id"],)
    return None


async def _new_folder(s, kind: str, parent: Optional[int]) -> None:
    name = (await s.prompt("adm.folder.new.name", 30)).strip()
    if not name:
        return await s.say("msg.cancelled")
    desc = (await s.prompt("sysop.area.desc", 60)).strip()
    s.server.db.create_folder(kind, parent, name, desc)
    s.server.audit("%s created %s folder %s" % (s.user["handle"], kind, name))
    await s.say("adm.folder.created")


async def _edit_folder(s, kind: str, folder_id: int) -> bool:
    """Ordner bearbeiten. True = Ordner wurde gelöscht."""
    db = s.server.db
    while True:
        f = next((x for x in db.list_folders(kind) if x["id"] == folder_id), None)
        if f is None:
            return True
        groups = ", ".join(g["name"] for g in db.folder_groups(folder_id, kind)) or "-"
        await s.say("adm.folder.show", name=esc(f["name"]), desc=esc(f["description"] or "-"), r=f["read_level"],
                    subs=f["subfolders"], areas=f["areas"])
        await s.say("adm.area.groups", groups=esc(groups))
        await s.say("adm.folder.acs", acs=esc(f["acs"] or "-"))
        key = await choice.prompt(s, "adm.folder.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return False
        if k == "R":
            v = (await s.prompt("adm.area.text", 30)).strip()
            if v:
                db.update_folder(folder_id, name=v)
        elif k == "D":
            db.update_folder(folder_id, description=(await s.prompt("adm.area.text", 60)).strip())
        elif k == "1":
            v = await _ask_int(s, "adm.area.level", 0, 255)
            if v is not None:
                db.update_folder(folder_id, read_level=v)
        elif k == "G":
            raw = (await s.prompt("adm.area.groupsask", 80)).strip()
            names = [n.strip() for n in raw.split(",") if n.strip()] if raw != "-" else []
            found = [db.group_by_name(n) for n in names]
            unknown = [n for n, g in zip(names, found) if g is None]
            if unknown:
                await s.say("adm.groups.unknown", name=esc(", ".join(unknown)[:60]))
            elif raw:
                db.set_folder_groups(folder_id, kind, [g["id"] for g in found])
        elif k == "A":
            raw = (await s.prompt("adm.acs.ask", 200)).strip()
            if raw == "-":
                db.update_folder(folder_id, acs="")
                await s.say("adm.acs.cleared")
            elif raw:
                err = acs.validate(raw)
                if err is not None:
                    await _acs_error(s, raw, err)
                    continue
                db.update_folder(folder_id, acs=raw)
                await s.say("adm.acs.saved", text=esc(acs.describe(raw)))
        elif k == "M":
            target = await _pick_folder(s, kind, {folder_id} | db.folder_descendants(kind, folder_id))
            if target is not None:
                db.move_folder(kind, folder_id, target[0])
        elif k == "X":
            if await s.confirm("adm.folder.delete", default=False):
                if db.delete_folder(kind, folder_id):
                    s.server.audit("%s deleted %s folder %s" % (s.user["handle"], kind, f["name"]))
                    return True
                await s.say("adm.folder.notempty")
        s.server.audit("%s edited %s folder %s" % (s.user["handle"], kind, f["name"]))


async def _edit_area(s, kind: str, area_id: int) -> None:
    db = s.server.db
    fields_for = {"R": ("name", "str"), "D": ("description", "str"), "1": ("read_level", "int")}
    if kind == "m":
        fields_for["2"] = ("write_level", "int")
    else:
        fields_for["2"] = ("download_level", "int")
        fields_for["3"] = ("upload_level", "int")
    while True:
        a = next(x for x in db.all_areas(kind) if x["id"] == area_id)
        await s.say("adm.area.show" + kind, name=esc(a["name"]), desc=esc(a["description"] or "-"),
                    r=a["read_level"], w=a["write_level"] if kind == "m" else a["download_level"],
                    u=a.get("upload_level", 0), items=a["items"])
        await s.say("adm.area.groups", groups=esc(", ".join(g["name"] for g in db.area_groups(kind, area_id)) or "-"))
        if kind == "f":
            await s.say("adm.area.freedl", free=s.t("adm.yes") if a["free_dl"] else s.t("adm.no"))
            await s.say("adm.area.dir", dir=esc(str(s.server.storage.area_dir(a))))
            await s.say("adm.area.acsf", r=esc(a["acs"] or "-"), d=esc(a["download_acs"] or "-"), u=esc(a["upload_acs"] or "-"))
        else:
            await s.say("adm.area.acsm", r=esc(a["acs"] or "-"), w=esc(a["post_acs"] or "-"))
        if kind == "m":
            await s.say("adm.area.keep", mm=a["max_messages"] or "-", md=a["max_age_days"] or "-")
        key = await choice.prompt(s, "adm.area.cmds" + kind)
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        acs_fields = {"A": "acs", "P": "post_acs"} if kind == "m" else {"A": "acs", "W": "download_acs", "U": "upload_acs"}
        if k in acs_fields:
            await _edit_acs(s, kind, area_id, acs_fields[k], a["tag"])
        elif k == "G":
            raw = (await s.prompt("adm.area.groupsask", 80)).strip()
            names = [n.strip() for n in raw.split(",") if n.strip()] if raw != "-" else []
            found = [db.group_by_name(n) for n in names]
            unknown = [n for n, g in zip(names, found) if g is None]
            if unknown:
                await s.say("adm.groups.unknown", name=esc(", ".join(unknown)[:60]))
            elif raw:
                db.set_area_groups(kind, area_id, [g["id"] for g in found])
                s.server.audit("%s set groups of %s area %s to %s" % (s.user["handle"], kind, a["tag"], ",".join(names) or "(open)"))
        elif k in ("M", "E") and kind == "m":
            col = "max_messages" if k == "M" else "max_age_days"
            hi = 1_000_000 if k == "M" else 36500
            v = await _ask_int(s, "adm.area.keepask", 0, hi, what=s.t("adm.area.keep." + col))
            if v is not None:
                db.update_area("m", area_id, **{col: v})
                s.server.audit("%s set %s of m area %s to %d" % (s.user["handle"], col, a["tag"], v))
        elif k == "P" and kind == "f":
            raw = (await s.prompt("adm.area.dirask", 200)).strip()
            if raw:
                try:
                    stored = s.server.storage.check_area_path("" if raw == "-" else raw, area_id)
                except StorageError as exc:
                    await s.say("adm.area.dirbad", reason=esc(str(exc)[:200]))
                else:
                    db.update_area("f", area_id, path=stored)
                    s.server.audit("%s set folder of file area %s to %s" % (s.user["handle"], a["tag"], stored or "(default)"))
        elif k == "F" and kind == "f":
            db.update_area("f", area_id, free_dl=0 if a["free_dl"] else 1)
            s.server.audit("%s toggled free downloads of area %s" % (s.user["handle"], a["tag"]))
        elif k == "X":
            if await s.confirm("adm.area.delete", default=False):
                if db.delete_area(kind, area_id):
                    s.server.audit("%s deleted %s area %s" % (s.user["handle"], kind, a["tag"]))
                    return
                await s.say("adm.area.notempty")
        elif k in fields_for:
            column, typ = fields_for[k]
            if typ == "int":
                v = await _ask_int(s, "adm.area.level", 0, 255)
                if v is not None:
                    db.update_area(kind, area_id, **{column: v})
            else:
                v = (await s.prompt("adm.area.text", 60)).strip()
                if v or column == "description":
                    db.update_area(kind, area_id, **{column: v})
            s.server.audit("%s edited %s area %s" % (s.user["handle"], kind, a["tag"]))


# --- Einstellungen -------------------------------------------------------
# Absichtlich NICHT hier editierbar (nur in der Datei): host, port, scan_command, sz_path, rz_path.
EDITABLE = [("bbs_name", "str", 0, 0), ("allow_new_users", "bool", 0, 0), ("new_user_level", "int", 0, 199),
            ("min_password", "int", 4, 64), ("upload_approval", "bool", 0, 0), ("file_max_mb", "int", 1, 2000),
            ("daily_minutes", "int", 0, 1440), ("daily_download_mb", "int", 0, 100000),
            ("daily_messages", "int", 0, 10000), ("idle_timeout", "int", 30, 86400),
            ("max_per_ip", "int", 1, 100), ("login_attempts", "int", 1, 20),
            ("backup_time", "time", 0, 0), ("cleanup_time", "time", 0, 0), ("backup_keep", "int", 1, 365),
            ("backup_files", "bool", 0, 0), ("keep_calls_days", "int", 0, 3650),
            ("ratio_enabled", "bool", 0, 0), ("ratio_factor", "int", 1, 100), ("ratio_start_mb", "int", 0, 100000), ("spy_enabled", "bool", 0, 0), ("spy_takeover", "bool", 0, 0)]


@admin("adm_config")
async def adm_config(s, arg: str) -> None:
    cfg = s.server.config
    while True:
        await s.head("head_sysop", "adm.config.title", keep=True)
        for n, (key, typ, lo, hi) in enumerate(EDITABLE, 1):
            val = getattr(cfg, key)
            shown = ("on" if val else "off") if typ == "bool" else (str(val) if str(val) else "-")
            await s.term.send("|14%2d |11%-20s|15%s|07\n" % (n, key, esc(shown)))
        pick = await _ask_pick(s, "adm.config.prompt", len(EDITABLE))
        if pick is None:
            return
        if not (pick.isdigit() and 1 <= int(pick) <= len(EDITABLE)):
            continue
        key, typ, lo, hi = EDITABLE[int(pick) - 1]
        if typ == "bool":
            setattr(cfg, key, not getattr(cfg, key))
        elif typ == "int":
            v = await _ask_int(s, "adm.config.int", lo, hi, name=key)
            if v is None:
                continue
            setattr(cfg, key, v)
        elif typ == "time":
            raw = (await s.prompt("adm.config.time", 5, name=key)).strip()
            if raw and not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", raw):
                await s.say("adm.badtime")
                continue
            setattr(cfg, key, raw)
        else:
            raw = (await s.prompt("adm.config.str", 60, name=key)).strip()
            if not raw:
                continue
            setattr(cfg, key, raw)
        cfg.save(s.server.config_path)
        s.server.audit("%s changed config %s = %r" % (s.user["handle"], key, getattr(cfg, key)))
        await s.say("adm.config.saved")


# --- Spy-Modus ------------------------------------------------------------
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
MAX_SPIES = 2


async def _spy(s, node: int, target) -> None:
    """Zeigt dem Sysop live, was der Anrufer an `target` sieht. Eingaben des Sysops gehen nie an den Anrufer."""
    server = s.server
    who = target.user["handle"] if target.user else s.t("who.login")
    q: "asyncio.Queue[str]" = asyncio.Queue(maxsize=2000)

    def mirror(text: str) -> None:
        try:
            q.put_nowait(text)
        except asyncio.QueueFull:
            pass                                     # lieber Zeichen verlieren als den Anrufer bremsen

    await s.say("adm.spy.intro", node=node, user=esc(who))
    await s.term.read_key()
    takeover, keys_sent = False, 0

    def bar(text: str) -> None:
        """Statuszeile ganz unten auf dem Bildschirm des Sysops (nur mit ANSI)."""
        if s.term.ansi:
            s.stream.write("\x1b7\x1b[%d;1H\x1b[7m %s \x1b[0m\x1b[K\x1b8" % (s.stream.height, text[:s.term.width - 2]))
        else:
            s.stream.write("\r\n*** %s ***\r\n" % text)

    def set_takeover(on: bool) -> str:
        """Gibt "" zurück oder den Grund, warum es nicht geht."""
        nonlocal takeover
        if on:
            if not server.config.spy_takeover:
                return s.t("adm.spy.to.off")
            if target.user is None:
                return s.t("adm.spy.to.nologin")
            if target.user["level"] >= 200:
                return s.t("adm.spy.to.sysop")
            if target.stream.transfer:
                return s.t("adm.spy.to.busy")
            target.stream.write("\r\n\x07" + render(target.t("spy.taken", sysop=s.user["handle"]), None, target.term.ansi) + "\r\n")
            server.audit("%s took over node %d (%s)" % (s.user["handle"], node, target.user["handle"]))
        else:
            target.stream.write("\r\n" + render(target.t("spy.released"), None, target.term.ansi) + "\r\n")
            server.audit("%s gave node %d back after %d key(s)" % (s.user["handle"], node, keys_sent))
        takeover = on
        return ""
    target.stream.mirrors.append(mirror)
    started = time.time()
    server.audit("%s started watching node %d (%s)" % (s.user["handle"], node, target.user["handle"] if target.user else "login"))
    await s.term.send("|CL")
    keytask = asyncio.ensure_future(s.stream.read_key())
    qtask = None
    try:
        while True:
            if server.nodes.get(node) is not target:
                break
            qtask = qtask or asyncio.ensure_future(q.get())
            done, _ = await asyncio.wait({keytask, qtask}, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            if qtask in done:
                parts = [qtask.result()]
                qtask = None
                while len(parts) < 200 and not q.empty():
                    parts.append(q.get_nowait())
                text = "".join(parts)
                s.stream.write(text if s.term.ansi else ANSI_RE.sub("", text))
                if takeover and s.term.ansi:
                    bar(s.t("adm.spy.bar.on"))                  # die Statuszeile bleibt stehen, auch wenn der Bildschirm sich ändert
                await s.stream.drain()
            if keytask in done:
                key = keytask.result()
                keytask = asyncio.ensure_future(s.stream.read_key())
                if takeover:
                    if key == "CTRL_C":
                        set_takeover(False)
                        bar(s.t("adm.spy.bar.off"))
                    elif target.stream.inject_key(key):
                        keys_sent += 1
                    else:
                        bar(s.t("adm.spy.to.busy"))
                elif isinstance(key, str) and key.upper() in ("Q", "ESC"):
                    break
                elif isinstance(key, str) and key.upper() == "T":
                    why = set_takeover(True)
                    bar(s.t("adm.spy.bar.on") if not why else why)
                await s.stream.drain()
    finally:
        if takeover:
            takeover = False
            try:
                target.stream.write("\r\n" + render(target.t("spy.released"), None, target.term.ansi) + "\r\n")
            except Exception:
                pass
            server.audit("%s gave node %d back after %d key(s)" % (s.user["handle"], node, keys_sent))
        for t in (keytask, qtask):
            if t is not None and not t.done():
                t.cancel()
        await asyncio.gather(keytask, *( [qtask] if qtask else []), return_exceptions=True)
        if mirror in target.stream.mirrors:
            target.stream.mirrors.remove(mirror)
        server.audit("%s stopped watching node %d after %d s" % (s.user["handle"], node, int(time.time() - started)))
    try:
        await s.term.send("|07|CL")
        await s.say("adm.spy.end", node=node)
    except Exception:
        pass


# --- Nodes ---------------------------------------------------------------
@admin("adm_nodes")
async def adm_nodes(s, arg: str) -> None:
    server = s.server
    while True:
        await s.head("head_sysop", "adm.nodes.title", keep=True)
        await s.say("adm.nodes.header")
        for node, sess in sorted(server.nodes.items()):
            who = sess.user["handle"] if sess.user else s.t("who.login")
            await s.term.send("|14%3d |15%s|07%-16s%s |08%s|07\n" % (
                node, esc(who[:20].ljust(20)), sess.ip[:15], time.strftime("%H:%M", time.localtime(sess.since)),
                esc("%s [%s]" % (sess.activity or "-", sess.via))))
        key = await choice.prompt(s, "adm.nodes.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k == "K":
            n = await _ask_int(s, "adm.nodes.which", 1, 999)
            sess = server.nodes.get(n) if n else None
            if sess is None or sess is s:
                await s.say("adm.nodes.nokick")
            elif await s.confirm("adm.nodes.kick", default=False):
                server.audit("%s kicked node %d (%s)" % (s.user["handle"], n, sess.user["handle"] if sess.user else "?"))
                sess.stream.writer.close()
        elif k == "S":
            if not server.config.spy_enabled:
                await s.say("adm.spy.disabled")
                continue
            n = await _ask_int(s, "adm.nodes.which", 1, 999)
            sess = server.nodes.get(n) if n else None
            if sess is None or sess is s:
                await s.say("adm.spy.nonode")
            elif len(sess.stream.mirrors) >= MAX_SPIES:
                await s.say("adm.spy.busy")
            else:
                await _spy(s, n, sess)
        elif k == "B":
            text = (await s.prompt("adm.nodes.text", 70)).strip()
            if text:
                sent = 0
                for sess in server.nodes.values():
                    if sess is not s:
                        sess.notices.append("%s: %s" % (s.user["handle"], text))
                        sent += 1
                server.audit("%s broadcast: %s" % (s.user["handle"], text))
                await s.say("adm.nodes.sent", n=sent)


# --- Statistik und Logs -------------------------------------------------
def _uptime(seconds: float) -> str:
    d, rem = divmod(int(seconds), 86400)
    h, rem = divmod(rem, 3600)
    return "%dd %dh %dm" % (d, h, rem // 60)


@admin("adm_stats")
async def adm_stats(s, arg: str) -> None:
    db = s.server.db
    st = db.stats()
    db_file = s.server.base_dir / "data" / "bbs.db"
    rows = [("adm.stats.uptime", _uptime(time.time() - s.server.started)),
            ("adm.stats.online", len(s.server.nodes)),
            ("adm.stats.users", "%d (%d %s)" % (st["users"], st["locked"], s.t("adm.stats.locked"))),
            ("adm.stats.newusers", st["new_users_7d"]),
            ("adm.stats.calls", "%d  (%s %d)" % (st["calls_total"], s.t("adm.stats.today"), st["calls_today"])),
            ("adm.stats.messages", st["messages"]), ("adm.stats.mail", st["mail"]),
            ("adm.stats.files", "%d  (%s, %d %s)" % (st["files"], human(st["file_bytes"]),
                                                      st["pending"], s.t("adm.stats.pending"))),
            ("adm.stats.downloads", st["downloads"]),
            ("adm.stats.dbsize", human(db_file.stat().st_size if db_file.exists() else 0))]
    await s.head("head_sysop", "adm.stats.title", keep=True)
    for key, value in rows:
        await s.term.send("|11%-22s|15%s|07\n" % (s.t(key), esc(str(value))))
    days = db.calls_per_day(7)
    if days:
        await s.say("adm.stats.perday")
        top = max(d["n"] for d in days)
        for d in days:
            await s.term.send("|08%s |10%s|07 %d\n" % (d["day"], "#" * max(1, round(30 * d["n"] / top)), d["n"]))
    await s.pause()


def _tail(path: Path, n: int = 40) -> List[str]:
    if not path.exists():
        return []
    size = path.stat().st_size
    with open(path, "rb") as f:
        f.seek(max(0, size - 65536))
        data = f.read().decode("utf-8", "replace")
    return data.splitlines()[-n:]


@admin("adm_log")
async def adm_log(s, arg: str) -> None:
    logs = s.server.base_dir / "data" / "logs"
    while True:
        key = await choice.prompt(s, "adm.log.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k not in ("B", "A"):
            return
        lines = _tail(logs / ("bbs.log" if k == "B" else "audit.log"))
        if not lines:
            await s.say("adm.log.empty")
            continue
        rows = ["|08%s|07" % esc("".join(c for c in l if c.isprintable())[:s.term.width - 1]) for l in lines]
        await _paged_raw(s, rows, max(5, s.term.height - 3))


# --- Wartung und Sicherung ----------------------------------------------
@admin("adm_system")
async def adm_system(s, arg: str) -> None:
    server = s.server
    while True:
        await s.head("head_sysop", "adm.sys.title", keep=True)
        files = backup.list_backups(server.base_dir)
        if not files:
            await s.say("adm.sys.nobackups")
        for p in files[-8:]:
            await s.term.send("|07  %s |08%s|07\n" % (esc(p.name), human(p.stat().st_size)))
        key = await choice.prompt(s, "adm.sys.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k in ("B", "C", "P"):
            await s.say("adm.sys.running")
            try:
                result = await maintenance.run_job(server, {"B": "backup", "C": "cleanup", "P": "purge"}[k])
                await s.say("adm.sys.done", result=esc(result))
            except Exception as exc:                      # Fehler anzeigen, BBS läuft weiter
                server.audit("job failed: %r" % exc)
                await s.say("adm.sys.failed", why=esc(str(exc)))


@admin("adm_iplists")
async def adm_iplists(s, arg: str) -> None:
    """IP-Blacklist und -Whitelist verwalten (Dateien config/ip_blacklist.txt und config/ip_whitelist.txt)."""
    lists = s.server.iplists
    names = {"B": "black", "W": "white"}
    while True:
        counts = lists.summary()
        await s.head("head_sysop", "adm.ip.title", keep=True, b=counts["blacklist"], w=counts["whitelist"])
        for label, which in (("adm.ip.black", "black"), ("adm.ip.white", "white")):
            entries = lists.entries(which)
            await s.say(label, n=len(entries), items=esc(", ".join(entries[:6]) + (" ..." if len(entries) > 6 else "") or "-"))
        key = await choice.prompt(s, "adm.ip.cmds")
        await s.term.send("|07\n")
        k = key.upper() if len(key) == 1 else key
        if k in ("Q", "ESC", "ENTER"):
            return
        if k in ("B", "W", "R", "U"):
            which = names.get(k) or ("black" if k == "R" else "white")
            if k in ("R", "U"):                       # R = aus Blacklist entfernen, U = aus Whitelist entfernen
                raw = (await s.prompt("adm.ip.remove", 64)).strip()
                try:
                    done = lists.remove(which, raw) if raw else None
                except ValueError:
                    await s.say("adm.ip.bad")
                    continue
                if done is not None:
                    await s.say("adm.ip.removed" if done else "adm.ip.missing")
                    if done:
                        s.server.audit("%s removed %s from %slist" % (s.user["handle"], raw, which))
                continue
            raw = (await s.prompt("adm.ip.add", 64)).strip()
            if not raw:
                continue
            try:
                entry = lists.add(which, raw, "added by %s" % s.user["handle"])
            except ValueError as exc:
                await s.say("adm.ip.bad" if "Steht" not in str(exc) else "adm.ip.exists")
                continue
            s.server.audit("%s added %s to %slist" % (s.user["handle"], entry, which))
            await s.say("adm.ip.added", entry=esc(entry))
            if which == "black":                      # Wer gerade verbunden ist, wird sofort getrennt
                for sess in list(s.server.nodes.values()):
                    if sess is not s and lists.blacklisted(sess.ip):
                        s.server.audit("blacklist: disconnected node %d (%s)" % (sess.node, sess.ip))
                        sess.stream.writer.close()


@admin("adm_plugins")
async def adm_plugins(s, arg: str) -> None:
    pm = s.server.plugins
    await s.head("head_sysop", "adm.plugins.title", keep=True)
    if not pm.loaded and not pm.errors:
        await s.say("adm.plugins.none")
    for name, api in sorted(pm.loaded.items()):
        await s.term.send("|10OK  |15%-14s|07 %d action(s), hooks: %s\n" % (
            esc(name), len(api.actions), esc(", ".join(sorted(set(api.events))) or "-")))
    for name, err in sorted(pm.errors.items()):
        await s.term.send("|12ERR |15%-14s|07 %s\n" % (esc(name), esc(err[:60])))
    await s.pause()
