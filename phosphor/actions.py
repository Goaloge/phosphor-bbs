"""Menüaktionen (Wer ist online, Letzte Anrufer, Profil, Sysop-Werkzeuge ...)."""
from __future__ import annotations

from . import __version__

import time

from . import access, auth, barcolor, levels, profile, verify
from .files import human
from .menus import action
from .db import real_name_of
from .terminal import clean_text, esc


def _fmt(ts) -> str:
    return profile.format_time(ts) if ts else "-"


NODEMSG_PAUSE = 10          # Sekunden zwischen zwei Node-Nachrichten
NODEMSG_WAITING = 5         # so viele ungelesene Meldungen nimmt ein Node an


@action("node_msg")
async def node_msg(s, arg: str) -> None:
    """Kurze Nachricht an jemanden, der gerade online ist; erscheint dort beim nächsten Menü."""
    def reachable(sess) -> bool:
        return sess is not s and bool(sess.user) and (s.level >= 200 or not sess.user.get("invisible"))
    targets = {n: x for n, x in sorted(s.server.nodes.items()) if reachable(x)}
    if not targets:
        await s.say("node.nobody")
        return await s.pause()
    await s.say("node.title")
    for n, sess in targets.items():
        await s.term.send("|14%3d|07 %s\n" % (n, esc(sess.user["handle"])))
    raw = (await s.prompt("node.pick", 4)).strip()
    if not raw.isdigit() or int(raw) not in targets:
        return
    target = targets[int(raw)]
    text = clean_text(await s.prompt("node.text", 70))
    if not text:
        return
    if time.time() - getattr(s, "last_nodemsg", 0) < NODEMSG_PAUSE:
        await s.say("node.wait")
    elif s.server.nodes.get(int(raw)) is not target:           # inzwischen aufgelegt
        await s.say("node.gone")
    elif len(target.notices) >= NODEMSG_WAITING:
        await s.say("node.full")
    else:
        s.last_nodemsg = time.time()
        # Wer den Absender ignoriert, bekommt nichts; der Absender erfährt das nicht. Sysops kommen immer durch.
        if s.level >= 200 or s.user["handle"].casefold() not in s.server.db.twits(target.user["id"]):
            target.notices.append("%s %d, %s: %s" % (target.t("node.from"), s.node, esc(s.user["handle"]), text))
        await s.say("node.sent")
    await s.pause()


@action("who")
async def who(s, arg: str) -> None:
    await s.head("head_who", "who.title")
    await s.say("who.header")
    for node, sess in sorted(s.server.nodes.items()):
        hidden = bool(sess.user and sess.user.get("invisible"))
        if hidden and s.level < 200:                       # unsichtbare Sysops sieht nur, wer selbst Sysop ist
            continue
        name = sess.user["handle"] if sess.user else s.t("who.login")
        if hidden:
            name = (name + " " + s.t("who.hidden"))[:22]
        where = s.t("menu.%s.title" % sess.activity) if sess.activity else "-"
        since = time.strftime("%H:%M", time.localtime(sess.since))
        await s.term.send("|07%-5s|15%-22s|07%-7s%s\n" % (node, name, since, where))
    await s.pause()


@action("callers")
async def callers(s, arg: str) -> None:
    await s.head("head_callers", "callers.title")
    count = min(99, max(1, int(arg))) if arg.strip().isdigit() else 10
    for row in s.server.db.recent_calls(count):
        await s.term.send("|15%-22s|07%-20s|08%s|07\n" % (
            row["handle"], (row["location"] or "-")[:19], _fmt(row["at"])))
    await s.pause()


@action("profile_info")
async def profile_info(s, arg: str) -> None:
    u = s.user
    await s.head("head_profile", "profile.title")
    for key, value in (("profile.handle", u["handle"]), ("profile.realname", u["real_name"] or "-"),
                       ("profile.email", u["email"] or "-"), ("profile.location", u["location"] or "-"),
                       ("profile.level", u["level"]), ("profile.calls", u["call_count"]),
                       *([("profile.points", u["points"])] if s.server.config.points_enabled else []),
                       ("profile.since", _fmt(u["created"])), ("profile.lang", s.lang)):
        await s.term.send("|11%-16s|15%s|07\n" % (s.t(key), value))
    for field in profile.active_fields(s.server.config):
        if field in ("real_name", "email", "location"):
            continue                                          # stehen oben schon
        value = s.server.db.get_user(u["id"])[field]
        if value:
            await s.term.send("|11%-16s|15%s|07\n" % (s.t(profile.FIELDS[field][1]), esc(value)))
    me = s.server.db.get_user(u["id"])
    if verify.active(s.server.config):
        await s.term.send("|11%-16s|15%s|07\n" % (s.t("verify.status"), s.t("verify.status." + ("yes" if me["email_verified"] else "no"))))
    mode = me["menu_mode"] or "default"
    for key, value in (("prefs.menumode", s.t("prefs.menumode." + mode)), ("prefs.bar", _bar_name(s)), ("prefs.screen", _size_text(s)),
                       ("prefs.protocol", _protocol_names(s).get(me["protocol"], s.t("prefs.protocol.ask")))):
        await s.term.send("|11%-16s|15%s|07\n" % (s.t(key), esc(value)))
    left = s.time_left()
    await s.term.send("|11%-16s|15%s|07\n" % (
        s.t("profile.timeleft"), "-" if left is None else "%d min" % max(0, left // 60)))
    db, cfg = s.server.db, s.server.config
    me = db.get_user(u["id"])
    await s.term.send("|11%-16s|15%d |07(%s)\n" % (s.t("profile.uploads"), me["up_files"], human(me["up_bytes"])))
    await s.term.send("|11%-16s|15%d |07(%s)\n" % (s.t("profile.downloads"), me["dl_files"], human(me["dl_total"])))
    if levels.pick(cfg, me["level"], "timebank_max_minutes") > 0:
        await s.term.send("|11%-16s|15%d |07min\n" % (s.t("profile.bank"), me["bank_minutes"]))
    groups = ", ".join(g["name"] for g in db.user_groups(u["id"]))
    await s.term.send("|11%-16s|15%s|07\n" % (s.t("profile.groups"), esc(groups) if groups else "-"))
    if cfg.ratio_enabled:
        free = access.ratio_exempt(db, me)
        await s.term.send("|11%-16s|15%s|07\n" % (s.t("profile.credits"), s.t("ratio.unlimited") if free else
                          "%s (1:%d)" % (human(max(0, access.balance(cfg, db, me["id"]))), access.factor_for(cfg, db, me))))
    await s.pause()


@action("toggle_lang")
async def toggle_lang(s, arg: str) -> None:
    langs = [l for l in s.server.config.languages if l in s.theme.languages]
    if len(langs) > 1:
        s.lang = langs[(langs.index(s.lang) + 1) % len(langs)] if s.lang in langs else langs[0]
        s.server.db.update_user(s.user["id"], lang=s.lang)
        s.user["lang"] = s.lang
    await s.say("profile.lang.set", lang=s.lang)
    await s.pause()


@action("help_manual")
async def help_manual(s, arg: str) -> None:
    """Das Handbuch in der BBS. Anrufer sehen die Anrufer-Kapitel, der Sysop alles."""
    from . import manual
    pages = manual.pages(s.lang, callers_only=s.level < 200)
    sections = list(dict.fromkeys(p["section"] for p in pages))
    section = None if len(sections) > 1 else sections[0]
    while True:
        await s.head("head_help", "help.title", clear=True, keep=True, version=__version__)
        listed = sections if section is None else [p for p in pages if p["section"] == section]
        for n, entry in enumerate(listed, 1):
            await s.term.send("|14%3d|07 %s\n" % (n, esc(entry if section is None else entry["title"])))
        raw = (await s.prompt("help.pick", 3)).strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(listed):
            if section is None or len(sections) == 1:
                return
            section = None                                   # eine Ebene zurück
        elif section is None:
            section = listed[int(raw) - 1]
        else:
            await _read_page(s, manual.to_text(manual.page(listed[int(raw) - 1]["id"], s.lang), s.term.width - 1))


async def _read_page(s, lines) -> None:
    size, count = max(5, s.term.height - 3), 0
    for n, line in enumerate(lines, 1):
        await s.term.send(esc(line) + "\n")
        count += 1
        if count >= size and n < len(lines):
            count = 0
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await s.term.send("|07\n")
            if key.upper() == "Q":
                break
    await s.pause()


@action("twit_list")
async def twit_list(s, arg: str) -> None:
    """Absender ignorieren: ihre Nachrichten und Post werden nicht mehr gezeigt."""
    db, uid = s.server.db, s.user["id"]
    while True:
        names = db.twits(uid)
        await s.head("head_profile", "twit.title", keep=True)
        if not names:
            await s.say("twit.empty")
        for name in names:
            await s.term.send("|08- |15%s|07\n" % esc(name))
        name = clean_text(await s.prompt("twit.prompt", 40))
        if not name:
            return
        target = db.get_user_by_handle(name)
        if name.casefold() not in names and target and (target["id"] == uid or target["level"] >= 200):
            await s.say("twit.refused")
            continue
        await s.say("twit.added" if db.toggle_twit(uid, name) else "twit.removed", name=esc(name))


@action("set_theme")
async def set_theme(s, arg: str) -> None:
    """Theme wechseln (reihum); gespeichert im Konto."""
    names = s.server.theme_names()
    if len(names) < 2:
        await s.say("theme.only")
        return await s.pause()
    now = s.theme_name or names[0]
    new = names[(names.index(now) + 1) % len(names)] if now in names else names[0]
    s.server.db.update_user(s.user["id"], theme=new)
    s.user["theme"], s.theme_name = new, new
    await s.say("theme.set", name=new.capitalize())
    await s.pause()


@action("change_password")
async def change_password(s, arg: str) -> None:
    old = await s.prompt("pw.old", 64, mask=True)
    if not await s.check_password(old, s.user["pw_hash"]):
        await s.say("pw.wrong")
        return await s.pause()
    await s.say_password_rules()
    new = await s.prompt("pw.new", 64, mask=True)
    problem = auth.password_problem(s.server.config, new)
    if problem:
        await s.say(problem[0], **problem[1])
        return await s.pause()
    if new != await s.prompt("pw.new2", 64, mask=True):
        await s.say("reg.pw.mismatch")
        return await s.pause()
    pw_hash = await s.hash_password(new)
    s.server.db.set_password(s.user["id"], pw_hash)
    s.user["pw_hash"] = pw_hash
    await s.say("pw.changed")
    await s.pause()


@action("edit_profile")
async def edit_profile(s, arg: str) -> None:
    cfg = s.server.config
    me = s.server.db.get_user(s.user["id"])
    for field in profile.active_fields(cfg):
        prompt_key, label, width = profile.FIELDS[field]
        # Name und Geburtsdatum stehen nach dem ersten Eintragen fest; ändern kann sie nur der Sysop im Backend
        if field in ("real_name", "birthdate") and me[field] and (field == "birthdate" or real_name_of(dict(me))):
            await s.term.send("|11%s: |15%s |08%s|07\n" % (s.t(label), esc(me[field]), s.t("profile.fixed")))
            continue
        if field == "real_name":                              # leer = unverändert
            name = await s._ask_name(False)
            if name:
                s.server.db.update_user(s.user["id"], real_name=name)
                s.user["real_name"] = name
            continue
        value, err = profile.normalize(field, await s.prompt(prompt_key, max(width, 20)))
        if not err and field == "email" and value and s.server.banlists.email_banned(value):
            err = "reg.email.banned"
        if not err and field == "birthdate" and value and cfg.min_age > 0 and profile.age_years(value) < cfg.min_age:
            err = "reg.age.young"
        if err:
            await s.say(err, n=cfg.min_age)
            continue
        if value:                                             # leer = unverändert lassen
            changed = field == "email" and value.lower() != (s.user.get("email") or "").lower()
            s.server.db.update_user(s.user["id"], **{field: value})
            s.user[field] = value
            if changed and verify.active(cfg):                # neue Adresse: wieder unbestätigt
                s.server.db.update_user(s.user["id"], email_verified=0)
                s.server.db.clear_verify_code(s.user["id"])
                await s.say("verify.changed")
    for name in profile.active_prefs(cfg):
        if name in profile.PROFILE_PREFS:
            change = await s.ask_pref(name)
            if change:
                s.server.db.update_user(s.user["id"], **change)
                s.user.update(change)
                s.apply_prefs()
    await s.say("profile.saved")
    await s.pause()


@action("toggle_invisible")
async def toggle_invisible(s, arg: str) -> None:
    """Sysops: in der Online-Liste für normale Benutzer unsichtbar werden oder wieder sichtbar."""
    if s.level < 200:
        await s.say("msg.noaccess")
        return await s.pause()
    new = 0 if s.user.get("invisible") else 1
    s.server.db.update_user(s.user["id"], invisible=new)
    s.user["invisible"] = new
    await s.say("invis.on" if new else "invis.off")
    await s.pause()


def _protocol_names(s):
    """Protokoll-Kürzel -> Anzeigename; Zmodem nur, wenn `sz`/`rz` auf dem Server da sind."""
    from . import files
    sz, rz = files._zmodem(s)
    names = {"": s.t("prefs.protocol.ask")}
    if sz and rz:
        names["Z"] = "Zmodem"
    names.update({"Y": "Ymodem-Batch", "1": "Xmodem-1K", "X": "Xmodem-CRC"})
    return names


def _size_text(s) -> str:
    u = s.user
    if u.get("screen_width") or u.get("screen_height"):
        return "%dx%d" % (u.get("screen_width") or s.term.stream.width, u.get("screen_height") or s.term.stream.height)
    return s.t("prefs.screen.auto", w=s.term.stream.width, h=s.term.stream.height)


@action("set_menu_mode")
async def set_menu_mode(s, arg: str) -> None:
    """Menü-Bedienung wechseln: Lightbar + Hotkeys, nur Hotkeys, Taste + Enter."""
    modes = list(profile.MENU_MODES)
    now = s.user.get("menu_mode", "")
    new = modes[(modes.index(now) + 1) % len(modes)] if now in modes else ""
    s.server.db.update_user(s.user["id"], menu_mode=new)
    s.user["menu_mode"] = new
    await s.say("prefs.menumode.set", mode=s.t("prefs.menumode." + (new or "default")))
    await s.pause()


@action("set_bar_color")
async def set_bar_color(s, arg: str) -> None:
    """Farbe des Lightbar-Balkens wechseln: '' (Standard der BBS) und alle Voreinstellungen der Reihe nach."""
    names = [""] + list(barcolor.PRESETS)
    now = s.user.get("bar_color", "")
    new = arg if arg in names else (names[(names.index(now) + 1) % len(names)] if now in names else "")
    s.server.db.update_user(s.user["id"], bar_color=new)
    s.user["bar_color"] = new
    await s.term.send("|10%s: |07" % s.t("prefs.bar") + barcolor_sample(s) + "\n")
    await s.pause()


def _bar_name(s) -> str:
    return barcolor.name_of(barcolor.bar(s))


def barcolor_sample(s) -> str:
    code = barcolor.bar(s)
    return "%s %s |16|07 (%s)" % (code, s.t("prefs.bar.sample"), esc(barcolor.name_of(code)))


@action("set_screen_size")
async def set_screen_size(s, arg: str) -> None:
    """Eigene Bildschirmgröße festlegen (0 = automatisch vom Terminal)."""
    await s.say("prefs.screen.now", size=_size_text(s))
    vals = []
    for key, cur in (("w", s.user.get("screen_width", 0)), ("h", s.user.get("screen_height", 0))):
        raw = (await s.prompt("prefs.screen.ask." + key, 4, cur=cur)).strip()
        if not raw:
            vals.append(cur)
        elif raw.isdigit():
            vals.append(int(raw))
        else:
            await s.say("prefs.screen.bad")
            return await s.pause()
    if not profile.valid_size(vals[0], vals[1]):
        await s.say("prefs.screen.bad")
        return await s.pause()
    s.server.db.update_user(s.user["id"], screen_width=vals[0], screen_height=vals[1])
    s.user["screen_width"], s.user["screen_height"] = vals
    s.apply_prefs()
    await s.say("prefs.screen.set", size=_size_text(s))
    await s.pause()


@action("set_protocol")
async def set_protocol(s, arg: str) -> None:
    """Standard-Übertragungsprotokoll wechseln (oder bei jeder Übertragung fragen)."""
    names = _protocol_names(s)
    keys = list(names)
    now = s.user.get("protocol", "")
    new = keys[(keys.index(now) + 1) % len(keys)] if now in keys else ""
    s.server.db.update_user(s.user["id"], protocol=new)
    s.user["protocol"] = new
    await s.say("prefs.protocol.set", proto=names[new])
    await s.pause()


SIG_WIDTH = 70


@action("set_tagline")
async def set_tagline(s, arg: str) -> None:
    """Zufällige Tagline unter eigenen Nachrichten ein- oder ausschalten."""
    from .messages import load_taglines
    db = s.server.db
    on = not db.get_user(s.user["id"])["tagline"]
    if on and not load_taglines(s.server.base_dir):
        await s.say("tag.none")
    else:
        db.update_user(s.user["id"], tagline=int(on))
        await s.say("tag.on" if on else "tag.off")
    await s.pause()


@action("edit_signature")
async def edit_signature(s, arg: str) -> None:
    n = s.server.config.signature_lines
    if n <= 0:
        await s.say("sig.off")
        return await s.pause()
    db = s.server.db
    current = (db.get_user(s.user["id"])["signature"] or "").strip("\n")
    await s.head("head_profile", "sig.title", keep=True, n=n)
    if current:
        for line in current.split("\n"):
            await s.term.send("|08> |07%s\n" % esc(line))
    else:
        await s.say("sig.none")
    await s.say("sig.help")
    lines = []
    while len(lines) < n:
        line = clean_text(await s.prompt("sig.line", SIG_WIDTH, num=len(lines) + 1))[:SIG_WIDTH]
        if not line:
            break
        lines.append(line)
    if lines:
        db.update_user(s.user["id"], signature="\n".join(lines))
        await s.say("sig.saved")
    elif current and await s.confirm("sig.clear.confirm", default=False):
        db.update_user(s.user["id"], signature="")
        await s.say("sig.cleared")
    else:
        await s.say("sig.unchanged")
    await s.pause()


@action("timebank")
async def timebank(s, arg: str) -> None:
    """Nicht benötigte Tagesminuten einzahlen und an einem anderen Tag wieder abheben."""
    db, cap, uid = s.server.db, levels.pick(s.server.config, s.level, "timebank_max_minutes"), s.user["id"]
    if cap <= 0:
        await s.say("tb.off")
        return await s.pause()
    while True:
        bank = db.get_user(uid)["bank_minutes"]
        left = s.time_left()
        await s.head("head_timebank", "tb.title")
        await s.say("tb.status", bank=bank, cap=cap)
        if left is None:
            await s.say("tb.unlimited")
            return await s.pause()
        left_min = max(0, left) // 60
        await s.say("tb.left", min=left_min)
        raw = (await s.prompt("tb.prompt", 3)).strip().lower()
        if raw in ("e", "d"):                                                  # einzahlen / deposit
            room = min(cap - bank, max(0, left_min - 1))                       # mindestens eine Minute bleibt
            if room < 1:
                await s.say("tb.nodeposit")
                continue
            n = await _ask_minutes(s, "tb.deposit.ask", room)
            if n and db.bank_move(uid, n, cap):
                s.shift_time(n * 60)
                await s.say("tb.done.deposit", n=n)
        elif raw in ("a", "w"):                                                # abheben / withdraw
            if bank < 1:
                await s.say("tb.nowithdraw")
                continue
            n = await _ask_minutes(s, "tb.withdraw.ask", bank)
            if n and db.bank_move(uid, -n, cap):
                s.shift_time(-n * 60)
                await s.say("tb.done.withdraw", n=n)
        else:
            return


async def _ask_minutes(s, key: str, top: int) -> int:
    raw = (await s.prompt(key, 5, max=top)).strip()
    if raw.isdigit() and 1 <= int(raw) <= top:
        return int(raw)
    await s.say("tb.bad")
    return 0


@action("userlist")
async def userlist(s, arg: str) -> None:
    await s.head("head_userlist", "sysop.users.title")
    for u in s.server.db.list_users():
        flag = "|12L" if u["locked"] else " "
        await s.term.send("|15%-22s|07%-5s%-18s%s %s|07\n" % (
            u["handle"], u["level"], _fmt(u["last_login"]), flag, u["location"][:20]))
    await s.pause()
