"""Eine Verbindung = eine Session: Sprachwahl, Terminal, Login/Registrierung, Menüs."""
from __future__ import annotations

from . import choice
from . import push, report
from . import holidays

import asyncio
import datetime
import calendar
import hmac
import logging
import re
import time
from typing import Any, Dict, List, Optional

from . import actions, admin, chat, doors, extras, files, ftn, gallery, mailgw, messages, outbound, promote, qwk, sysopchat, userstats, verify  # noqa: F401  (registrieren die Menüaktionen)
from . import access, auth, infotexts, levels, localtickets, netadmin, points, profile
from .menus import LogoutRequest, run_menu, run_flow, allowed
from .telnet import IdleTimeout, TelnetStream
from .terminal import Terminal, clean_text, esc

log = logging.getLogger("phosphor.session")

HANDLE_RE = re.compile(r"^[A-Za-z0-9_\- ]{3,20}$")
RESERVED = {"new", "neu", "guest", "gast", "all", "alle", "everyone"}


class Session:
    def __init__(self, server, reader, writer, node: int, ip: str, via: str = "telnet",
                 secure: bool = False, telnet: bool = True, preauth_id: Optional[int] = None,
                 register_first: bool = False, size=(0, 0),
                 term_mode: Optional[str] = None, local: bool = False):
        self.server = server
        self.term_mode = term_mode        # Web: Zeichensatz steht fest, keine Auswahl
        self.via = via                    # telnet | tls | ssh
        self.secure = secure
        self.preauth_id = preauth_id      # SSH: Benutzer ist schon angemeldet
        self.register_first = register_first
        self.local = local                # lokaler Login per Ticket: Sprache kommt aus dem Konto, kein Passwort
        self.node = node
        self.ip = ip
        self.stream = TelnetStream(reader, writer, telnet=telnet)
        self.stream.set_size(*size)
        attach = getattr(reader, "attach", None)
        if attach:
            attach(self.stream.set_size)  # SSH: Fenstergröße live nachführen
        self.term = Terminal(self.stream, server.config.idle_timeout)
        self.theme_name = ""              # leer = Theme aus den Einstellungen
        self.lang = server.config.default_lang
        self.user: Optional[Dict[str, Any]] = None
        self.since = time.time()
        self.activity = "login"
        self.notices: List[str] = []      # Sysop-Durchsagen, erscheinen beim nächsten Menü
        self.login_ts: Optional[float] = None
        self.day = time.strftime("%Y-%m-%d")
        self._base = 0                    # heute schon genutzte Sekunden beim Login
        self.warned = False

    # --- Hilfen für Menüs und Aktionen ----------------------------------
    @property
    def level(self) -> int:
        return self.user["level"] if self.user else 0

    def t(self, key: str, /, **kw: Any) -> str:
        return self.theme.t(self.lang, key, **kw)

    @property
    def theme(self):
        """Immer das aktuelle Theme des Servers: Änderungen an Texten und Menüs gelten so auch für laufende Anrufer."""
        return self.server.theme_for(self.theme_name)

    def ctx(self) -> Dict[str, object]:
        cfg = self.server.config
        now = time.localtime()
        return {
            "UN": self.user["handle"] if self.user else "Guest",
            "RN": self.user["real_name"] if self.user else "",
            "SL": self.level,
            "LC": self.user["call_count"] if self.user else 0,
            "BN": cfg.bbs_name, "BL": cfg.bbs_location, "SY": cfg.sysop_name, "ND": self.node,
            "DT": time.strftime("%Y-%m-%d", now), "TM": time.strftime("%H:%M", now),
            "OL": len(self.server.nodes), "UC": self.server.db.count_users(),
            "TL": "--" if self.time_left() is None else max(0, self.time_left() // 60),
        }

    # --- Limits -----------------------------------------------------------
    def _limit(self, column: str, default: int) -> int:
        """0 = unbegrenzt. Sysop (Stufe 200+) ist ausgenommen; Benutzerwert schlägt Standard."""
        if self.level >= 200 or not self.user:
            return 0
        value = self.user.get(column)
        return default if value is None else value

    def time_left(self) -> Optional[int]:
        """Verbleibende Sekunden heute oder None (unbegrenzt / nicht angemeldet)."""
        if self.login_ts is None:
            return None
        limit = self._limit("time_limit", levels.pick(self.server.config, self.level, "daily_minutes"))
        if not limit:
            return None
        limit += access.group_extras(self.server.db, self.user["id"])["minutes"]
        return int(limit * 60 - self._base - (time.time() - self.login_ts))

    def shift_time(self, seconds: int) -> None:
        """Time Bank: verschiebt die heutige Zeit. Positiv = Zeit verbrauchen (einzahlen), negativ = Zeit gutschreiben."""
        self.server.db.add_usage(self.user["id"], self.day, seconds=seconds)
        self._base += seconds
        if seconds < 0:
            self.warned = False

    def dl_remaining(self) -> Optional[int]:
        return self.server.download_remaining(self.user, self.day)

    def msgs_remaining(self) -> Optional[int]:
        limit = self._limit("msg_limit", levels.pick(self.server.config, self.level, "daily_messages"))
        if not limit:
            return None
        return max(0, limit - self.server.db.usage(self.user["id"], self.day)["msgs"])

    def flush_usage(self) -> None:
        """Schreibt die Online-Zeit dieses Anrufs in die Tagesstatistik (einmal, beim Auflegen)."""
        if self.user and self.login_ts is not None:
            elapsed = int(time.time() - self.login_ts)
            self.login_ts = None
            if elapsed > 0:
                self.server.db.add_usage(self.user["id"], self.day, seconds=elapsed)
                points.award(self.server, self.user["id"], "time", elapsed // points.TIME_STEP)

    async def enforce_limits(self) -> None:
        """Zeigt Durchsagen und beendet den Anruf, wenn das Tageslimit erreicht ist."""
        while self.notices:
            await self.term.send("\n|14*** |15%s|14 ***|07\n" % self.notices.pop(0))
        left = self.time_left()
        if left is None:
            return
        if left <= 0:
            await self.say("limits.time.up")
            raise LogoutRequest()
        if left <= 300 and not self.warned:
            self.warned = True
            await self.say("limits.time.warn", min=left // 60 + 1)

    async def say(self, key: str, /, nl: bool = True, **kw: Any) -> None:
        await self.term.send(self.t(key, **kw) + ("|07\n" if nl else ""), self.ctx())

    async def head(self, screen: str, key: str, clear: bool = False, keep: bool = False, **kw: Any) -> None:
        """Kopf einer Seite: das Bild `screen` des Themes (nur mit ANSI), sonst die Titelzeile `key`. Mit `keep` steht die Titelzeile
        auch unter dem Bild (wenn sie Zahlen enthält), mit `clear` wird der Bildschirm vorher gelöscht."""
        text = self.theme.screen(screen, self.lang, self.term.columns) if self.term.ansi else None
        if text is None:
            await self.say(key, **kw)
            return
        await self.term.send(("|CL" if clear else "\n") + text.rstrip("\n") + "|07\n", self.ctx())
        if keep:                                                   # die Titelzeile ohne ihr eigenes „Bildschirm löschen“
            await self.term.send(self.t(key, **kw).replace("|CL", "").lstrip("\n") + "|07\n", self.ctx())

    async def show(self, screen: str) -> bool:
        text = None
        if not self.term.ansi:                                 # Terminal ohne ANSI: schlichte Variante `<name>_plain`, falls es sie gibt
            text = self.theme.screen(screen + "_plain", self.lang, self.term.columns)
        if text is None:
            text = self.theme.screen(screen, self.lang, self.term.columns)
        if text is None:
            return False
        await self.term.send(text + "|07", self.ctx())
        return True

    def _fits(self, text: str, room: int) -> bool:
        """Passt hinter die letzte Zeile der Frage noch eine Eingabe von `room` Zeichen?"""
        last = re.sub(r"\|\d\d|\x1b\[[0-9;]*m", "", text).split("\n")[-1]
        return len(last) + room < self.term.columns

    async def prompt(self, key: str, maxlen: int = 40, mask: bool = False, below: bool = False, **kw: Any) -> str:
        """Fragen und eine Zeile lesen. Mit `below` steht die Eingabe in einer eigenen Zeile unter der Frage."""
        await self.say(key, nl=False, **kw)
        if below:
            await self.term.send("\n|07> ")
        await self.term.send("|15")
        value = await self.term.read_line(maxlen, mask)
        await self.term.send("|07")
        return value

    async def confirm(self, key: str, default: bool = True, **kw: Any) -> bool:
        await self.say(key, nl=False, **kw)
        k = await self.term.read_key()
        await self.term.send("|07\n")
        if k in ("y", "Y", "j", "J"):
            return True
        if k in ("n", "N"):
            return False
        return default

    async def pause(self) -> None:
        await self.say("pause", nl=False)
        run = getattr(self.term, "animate", None)
        await (run(self.term.read_key()) if run else self.term.read_key())
        getattr(self.term, "stop_tickers", lambda: None)()
        await self.term.send("\n")

    async def hash_password(self, pw: str) -> str:
        return await asyncio.get_running_loop().run_in_executor(None, auth.hash_password, pw)

    async def check_password(self, pw: str, stored: str) -> bool:
        return await asyncio.get_running_loop().run_in_executor(None, auth.verify_password, pw, stored)

    # --- Ablauf ---------------------------------------------------------
    async def run(self) -> None:
        try:
            await self.stream.negotiate()
            await self._local_ticket()
            await self._choose_language()
            await self._choose_terminal()
            await self._choose_theme()
            await self.show("banner")
            await self.show("welcome")
            await self.show("prelogin")
            if await self._login():
                await self._after_login()
                await run_flow(self, "login")
                await run_menu(self, self._start_menu())
        except LogoutRequest:
            pass
        except IdleTimeout:
            try:
                await self.say("idle")
            except Exception:
                pass
            return
        try:
            await self.show("goodbye")
        except Exception:
            pass

    def apply_prefs(self) -> None:
        """Persönliche Einstellungen des Benutzers (Bildschirmgröße, Theme, Datum) anwenden."""
        u = self.user or {}
        profile.DATE_FORMAT.set(u.get("date_format", "") or "")
        if u.get("theme") in self.server.theme_names():
            self.theme_name = u["theme"]
        if u.get("no_idle"):
            self.term.idle_timeout = 86400                       # praktisch keine Grenze, aber keine ewige Leiche
        self.term.size_override = (u.get("screen_width", 0) or 0, u.get("screen_height", 0) or 0)

    def _start_menu(self) -> str:
        """Start-Menü des Benutzers, sonst das aus den Einstellungen, sonst `main`; unbekannte Namen fallen zurück."""
        menus = self.theme.menus()
        by_level = levels.pick(self.server.config, self.level, "start_menu") if self.user else ""
        for name in ((self.user or {}).get("start_menu"), by_level, self.server.config.start_menu, "main"):
            if name and name in menus and allowed(self, menus[name]):
                return name
        return "main"

    async def _local_ticket(self) -> None:
        """Lokaler Login: Wer von diesem Rechner kommt und ein gültiges einmaliges Ticket vorzeigt, braucht kein Passwort."""
        cfg, base = self.server.config, self.server.base_dir
        if self.local and self.preauth_id is not None:                      # Web: Ticket wurde schon geprüft
            self._apply_local()
            return
        if not (cfg.local_login and self.stream.telnet and self.via == "telnet" and localtickets.is_loopback(self.ip)
                and localtickets.pending(base)):
            return
        raw = await self.stream.read_local_ticket(0.8)
        if not raw:
            return
        token, _, mode = raw.partition("|")
        uid = localtickets.consume(base, token)
        user = self.server.db.get_user(uid) if uid is not None else None
        if user is None or user["locked"] or user["pw_hash"] == "!":
            log.warning("node %d: lokales Ticket abgelehnt (%s)", self.node, self.ip)
            return
        self.preauth_id, self.local = user["id"], True
        if mode in ("utf8", "cp437", "ascii"):
            self.term_mode = mode
        self._apply_local()

    def _apply_local(self) -> None:
        user = self.server.db.get_user(self.preauth_id) if self.preauth_id is not None else None
        self.secure = True
        if self.via == "telnet":
            self.via = "local"                                               # in „Wer ist online“ sichtbar
        if user and user["lang"] in self.theme.languages:
            self.lang = user["lang"]
        log.info("node %d: lokaler Login als %s", self.node, user["handle"] if user else "?")

    async def _choose_language(self) -> None:
        if self.local:                                                       # lokal: die Sprache des Kontos, keine Frage
            return
        langs = [l for l in self.server.config.languages if l in self.theme.languages]
        if len(langs) < 2:
            self.lang = langs[0] if langs else "en"
            return
        default = self.lang if self.lang in langs else langs[0]
        names = {l: self.theme.lang_name(l) for l in langs}
        keys: Dict[str, str] = {}
        for i, l in enumerate(langs):                                        # Anfangsbuchstabe, wenn frei, sonst eine Ziffer
            letter = names[l][0].upper()
            keys[letter if letter.isalnum() and letter not in keys else str(i + 1)] = l
        opts = "  ".join("[%s] %s" % (k, esc(names[l])) for k, l in keys.items())
        await self.term.send("\nLanguage / Sprache:  %s\n(Enter = %s): " % (opts, esc(names[default])))
        key = await self.term.read_key()
        self.lang = keys.get(key.upper(), default) if len(key) == 1 else default
        await self.term.send("\n")

    async def _announce_login(self) -> None:
        """Den anderen Angemeldeten sagen, wer gekommen ist: sofort als Zeile ganz oben, sonst beim nächsten Menü.
        Unsichtbare melden sich nur bei Sysops; wer den Ankömmling ignoriert, erfährt nichts."""
        from . import sysopchat
        me = self.user
        for x in list(self.server.nodes.values()):
            if x is self or not x.user or (me.get("invisible") and x.level < 200):
                continue
            if self.level < 200 and me["handle"].casefold() in self.server.db.twits(x.user["id"]):
                continue
            text = x.t("login.notice", user=esc(me["handle"]), node=self.node)
            if await sysopchat.show_line(x, text):
                continue
            if len(x.notices) < 3:                  # Platz für Node-Nachrichten lassen
                x.notices.append(text)

    async def _choose_terminal(self) -> None:
        if self.term_mode:
            self.term.set_mode(self.term_mode)
            return
        if self.server.config.detect_terminal:
            mode = await self.stream.detect_terminal()
            if mode:
                self.term.set_mode(mode)
                return
        await self.say("term.title")
        await self.say("term.1")
        await self.say("term.2")
        await self.say("term.3")
        await self.say("term.prompt", nl=False)
        key = await self.term.read_key()
        self.term.set_mode({"2": "cp437", "3": "ascii"}.get(key, "utf8"))
        await self.term.send("\n")

    async def _choose_theme(self) -> None:
        """Beim Verbinden nach dem Theme fragen (Einstellung `ask_theme`). Ein im Konto gespeichertes gilt nach der Anmeldung."""
        names = self.server.theme_names()[:9]
        if not self.server.config.ask_theme or self.local or len(names) < 2:
            return
        await self.say("theme.title")
        block = "".join("|14[%d]|07 %s\n" % (n, name.capitalize()) for n, name in enumerate(names, 1))
        key = await choice.ask(self, block + self.t("theme.prompt", name=names[0].capitalize()), default="1", vertical=True)
        await self.term.send("|07\n")
        if len(key) == 1 and key in "123456789"[:len(names)]:
            self.theme_name = names[int(key) - 1]

    def _multi_login_blocked(self, user: Dict[str, Any]) -> bool:
        """Mehr gleichzeitige Anmeldungen desselben Kontos als erlaubt (Sysops ausgenommen)."""
        limit = self.server.config.max_logins_per_user
        if limit <= 0 or user["level"] >= 200:
            return False
        online = sum(1 for sess in self.server.nodes.values()
                     if sess is not self and sess.user and sess.user["id"] == user["id"])
        return online >= limit

    async def _system_password(self) -> bool:
        """Systempasswort vor der Anmeldung (leer in den Einstellungen = keins)."""
        secret, guard = self.server.config.system_password, self.server.guard
        if not secret:
            return True
        for _ in range(3):
            attempt = await self.prompt("login.syspw", 64, mask=True)
            if hmac.compare_digest(attempt.encode("utf-8"), secret.encode("utf-8")):
                return True
            guard.fail(self.ip)
            log.warning("node %d: falsches Systempasswort von %s", self.node, self.ip)
            if guard.banned_now(self.ip):
                await self.say("login.banned")
                return False
            await self.say("login.syspw.bad")
        return False

    async def _login(self) -> bool:
        cfg, guard = self.server.config, self.server.guard
        if self.preauth_id is not None:                 # SSH: Passwort wurde schon geprüft
            self.user = self.server.db.get_user(self.preauth_id)
            if self.user is None or self.user["locked"]:
                return False
            if self._multi_login_blocked(self.user):
                await self.say("login.multi")
                return False
            return True
        if not await self._system_password():
            return False
        if self.register_first:                         # SSH-Benutzername "new"
            for _ in range(3):
                if await self._register():
                    return True
            return False
        if cfg.matrix_login:                            # Menü vor der Anmeldung
            while True:
                key = await choice.prompt(self, "matrix.menu", default="L")
                await self.term.send("|07\n")
                k = key.upper() if len(key) == 1 else key
                if k == "N":
                    if await self._register():
                        return True
                elif k == "L":
                    break
                elif k in ("Q", "ESC"):
                    return False
        attempts = 0
        while attempts < cfg.login_attempts:
            name = clean_text(await self.prompt("login.prompt", 20))
            if not name:
                attempts += 1
                continue
            if name.lower() in ("new", "neu"):
                if await self._register():
                    return True
                continue
            pw = await self.prompt("login.password", 64, mask=True)
            if pw == "?" and verify.reset_active(cfg):
                await verify.reset_password(self, name)
                attempts += 1
                continue
            self.server.apply_expiry()
            user = self.server.db.get_user_by_handle(name)
            ok = await self.check_password(pw, user["pw_hash"] if user else auth.DUMMY_HASH)
            if user and ok and not user["locked"]:
                if self._multi_login_blocked(user):
                    await self.say("login.multi")
                    return False
                self.user = user
                return True
            log.warning("node %d: Fehlversuch von %s (Handle %r)", self.node, self.ip, name[:20])
            if user and not ok and user["pw_hash"] != "!":
                self.server.db.update_user(user["id"], failed_logins=min(user["failed_logins"] + 1, 9999))
            guard.fail(self.ip)
            attempts += 1
            if guard.banned_now(self.ip):
                await self.say("login.banned")
                return False
            await self.say("login.locked" if user and ok and user["locked"] else "login.bad")
            if verify.reset_active(cfg):
                await self.say("reset.hint")
        await self.say("login.toomany")
        return False

    async def _ask_field(self, field: str, required: bool) -> Optional[str]:
        """Eine Registrierungsfrage stellen. Liefert den Wert (auch leer) oder None, wenn ein Pflichtfeld fehlt."""
        if field == "real_name":
            return await self._ask_name(required)
        prompt_key, _label, width = profile.FIELDS[field]
        if required and self.theme.t(self.lang, prompt_key + ".req") != prompt_key + ".req":
            prompt_key += ".req"                                  # „(Pflicht)“ statt „(optional)“
        for _ in range(3):
            raw = await self.prompt(prompt_key, max(width, 20))
            value, err = profile.normalize(field, raw)
            if not err and field == "email" and value and self.server.banlists.email_banned(value):
                err = "reg.email.banned"
            if err:
                await self.say(err)
                continue
            if not value and required:
                await self.say("reg.required")
                continue
            return value
        return None if required else ""

    async def _ask_name(self, required: bool) -> Optional[str]:
        """Vor- und Nachname (für Netze mit Echtnamenpflicht). Wie `_ask_field`: "" wenn freiwillig und leer, None ohne Pflichtangabe."""
        suffix = ".req" if required else ""
        for _ in range(3):
            first = clean_text(await self.prompt("reg.firstname" + suffix, 25)).strip()
            if not first:
                if not required:
                    return ""
                await self.say("reg.required")
                continue
            if len(first.split()) > 1:                           # beides schon in einer Zeile
                return profile.full_name(first, "")[:40]
            last = clean_text(await self.prompt("reg.lastname", 30)).strip()
            if last:
                return profile.full_name(first, last)[:40]
            await self.say("reg.name.both")
        return None if required else ""

    async def ask_pref(self, name: str) -> Dict[str, Any]:
        """Eine persönliche Einstellung erfragen; liefert die zu speichernden Spalten (leer = unverändert)."""
        if name == "editor":
            return {"editor_mode": "" if await self.confirm("pref.editor", True) else "line"}
        if name == "msg_index":
            return {"msg_index": "" if await self.confirm("pref.msgindex", True) else "off"}
        if name == "netbox":
            return {"netbox": "" if await self.confirm("pref.netbox", True) else "off"}
        if name == "hotkeys":
            return {"menu_mode": "" if await self.confirm("pref.lightbar", True) else "hotkeys"}
        if name == "date_format":
            pick = (await self.prompt("pref.date", 1)).strip()
            return {"date_format": {"1": "", "2": "dmy", "3": "mdy"}[pick]} if pick in ("1", "2", "3") else {}
        if name == "protocol":
            pick = (await self.prompt("pref.protocol", 1)).strip().upper()
            return {"protocol": pick} if pick in profile.PROTOCOLS and pick else {}
        if name == "tagline":
            from .messages import load_taglines
            if not load_taglines(self.server.base_dir, self.lang):
                return {}
            return {"tagline": int(await self.confirm("pref.tagline", False))}
        if name == "screen":
            sizes = []
            for key in ("w", "h"):
                raw = (await self.prompt("prefs.screen.ask." + key, 4, cur=0)).strip()
                sizes.append(int(raw) if raw.isdigit() else 0)
            if not profile.valid_size(*sizes):
                await self.say("prefs.screen.bad")
                return {}
            return {"screen_width": sizes[0], "screen_height": sizes[1]}
        if name == "theme":
            names = self.server.theme_names()
            if len(names) < 2:
                return {}
            listing = "  ".join("%d) %s" % (n, t.capitalize()) for n, t in enumerate(names, 1))
            pick = (await self.prompt("pref.theme", 2, below=True, names=listing)).strip()
            return {"theme": names[int(pick) - 1]} if pick.isdigit() and 1 <= int(pick) <= len(names) else {}
        return {}

    async def _ask_question(self, question: str, required: bool) -> Optional[str]:
        for _ in range(3):
            await self.say("reg.question", nl=False, question=esc(question))
            if not self._fits(self.t("reg.question", question=esc(question)), 60):
                await self.term.send("\n|07> ")
            await self.term.send("|15")
            value = clean_text(await self.term.read_line(60))
            await self.term.send("|07")
            if value or not required:
                return value
            await self.say("reg.required")
        return None

    async def say_password_rules(self) -> None:
        """Vor der Eingabe sagen, wie ein neues Passwort aussehen muss."""
        cfg = self.server.config
        rules = [self.t("pw.rule.len", n=cfg.min_password)]
        rules += [self.t("pw.rule." + name) for name, on in (("upper", cfg.pw_require_upper), ("digit", cfg.pw_require_digit),
                                                             ("symbol", cfg.pw_require_symbol)) if on]
        await self.say("pw.rules", rules=", ".join(rules))

    async def _new_password(self) -> Optional[str]:
        """Passwort bei der Registrierung: bei einem Fehler nur das Passwort neu fragen, leer bricht ab."""
        await self.say_password_rules()
        for _ in range(5):
            pw = await self.prompt("reg.password", 64, mask=True)
            if not pw:
                break
            problem = auth.password_problem(self.server.config, pw)
            if problem:
                await self.say(problem[0], **problem[1])
            elif pw != await self.prompt("reg.password2", 64, mask=True):
                await self.say("reg.pw.mismatch")
            else:
                return pw
        await self.say("reg.cancel")
        return None

    async def _register(self) -> bool:
        cfg, db = self.server.config, self.server.db
        if not cfg.allow_new_users:
            if not await self.show("closed"):
                await self.say("login.nonew")
            return False
        if cfg.newuser_password:
            attempt = await self.prompt("reg.newpw", 64, mask=True)
            if not hmac.compare_digest(attempt.encode("utf-8"), cfg.newuser_password.encode("utf-8")):
                self.server.guard.fail(self.ip)
                await self.say("reg.newpw.bad")
                return False
        await self.say("reg.title")
        handle = clean_text(await self.prompt("reg.handle", 20, below=True))
        if not handle:
            await self.say("reg.cancel")
            return False
        if not HANDLE_RE.match(handle) or handle.lower() in RESERVED:
            await self.say("reg.handle.bad")
            return False
        if self.server.banlists.name_banned(handle):
            await self.say("reg.handle.banned")
            log.warning("node %d: gesperrter Name %r bei der Registrierung von %s", self.node, handle, self.ip)
            return False
        if db.get_user_by_handle(handle):
            await self.say("reg.handle.taken")
            return False
        pw = await self._new_password()
        if pw is None:
            return False
        values: Dict[str, str] = {}
        required = profile.required_fields(cfg)
        for field in profile.active_fields(cfg):
            value = await self._ask_field(field, field in required)
            if value is None:
                await self.say("reg.cancel")
                return False
            values[field] = value
        prefs: Dict[str, Any] = {}
        for name in profile.active_prefs(cfg):
            prefs.update(await self.ask_pref(name))
        if cfg.min_age > 0 and profile.age_years(values["birthdate"]) < cfg.min_age:
            await self.say("reg.age.young", n=cfg.min_age)
            log.warning("node %d: Registrierung von %s abgelehnt (zu jung)", self.node, self.ip)
            return False
        answers = []
        for question in (cfg.reg_question1, cfg.reg_question2, cfg.reg_question3):
            required = question.startswith("*")
            question = clean_text(question.lstrip("*"))
            if not question:
                continue
            answer = await self._ask_question(question, required)
            if answer is None:
                await self.say("reg.cancel")
                return False
            answers.append("%s\t%s" % (question, answer))
        probation = {}
        if cfg.new_user_expire_days > 0:                      # Probezeit: nach Ablauf gilt new_user_expire_to
            probation = {"expires": int(time.time()) + cfg.new_user_expire_days * 86400, "expire_to": cfg.new_user_expire_to}
        level = min(cfg.verify_level, cfg.new_user_level) if verify.active(cfg) else cfg.new_user_level
        uid = db.create_user(handle, await self.hash_password(pw), level=level, lang=self.lang,
                             pw_changed=int(time.time()), **values, **probation)
        if answers:
            db.update_user(uid, answers="\n".join(answers))
        if prefs:
            db.update_user(uid, **prefs)
        db.join_groups(uid, cfg.new_user_groups)
        self.user = db.get_user(uid)
        self.apply_prefs()
        log.info("node %d: neuer Benutzer %s", self.node, handle)
        self._registration_mails(self.user)
        report.new_user(cfg, self.user, self.via)
        push.send(cfg, "new_user", self.user, self.via)
        await self.server.plugins.emit("user_registered", session=self, user=self.user)
        await self.say("reg.done")
        if verify.active(cfg):
            await verify.offer(self)
        return True

    def _registration_mails(self, user: Dict[str, Any]) -> None:
        """Hinweis an die Sysops und Willkommens-Post (beide mit dem Namen der Box als Absender)."""
        cfg, db, theme = self.server.config, self.server.db, self.theme
        sysops = [u for u in db.list_users() if u["level"] >= 200 and not u["locked"] and not u["system"]
                  and u["pw_hash"] != "!"]
        try:
            if cfg.notify_sysop_new_user:
                lang = cfg.default_lang
                subject = theme.t(lang, "reg.notify.subject", handle=user["handle"])
                body = theme.t(lang, "reg.notify.body", handle=user["handle"], real=user["real_name"] or "-",
                               email=user["email"] or "-", location=user["location"] or "-", ip=self.ip,
                               level=user["level"], via=self.via)
                for line in (user.get("answers") or "").splitlines():
                    body += "\n%s: %s" % tuple(line.split("\t", 1))
                for sysop in sysops[:5]:
                    db.send_mail(user["id"], sysop["id"], subject[:60], body, from_name=cfg.bbs_name)
            if cfg.welcome_mail:
                sender = sysops[0]["id"] if sysops else user["id"]
                db.send_mail(sender, user["id"], self.t("reg.welcomemail.subject", bbs=cfg.bbs_name)[:60],
                             self.t("reg.welcomemail.body", handle=user["handle"], bbs=cfg.bbs_name, sysop=cfg.sysop_name),
                             from_name=cfg.bbs_name)
        except Exception:                                      # eine Mail darf die Registrierung nie scheitern lassen
            log.exception("node %d: Registrierungs-Post fehlgeschlagen", self.node)

    async def _force_password_change(self) -> None:
        """Abgelaufenes Passwort: neues wählen oder auflegen."""
        cfg, db = self.server.config, self.server.db
        await self.say("pw.expired")
        await self.say_password_rules()
        for _ in range(3):
            new = await self.prompt("pw.new", 64, mask=True)
            problem = auth.password_problem(cfg, new)
            if problem:
                await self.say(problem[0], **problem[1])
                continue
            if await self.check_password(new, self.user["pw_hash"]):
                await self.say("pw.same")
                continue
            if new != await self.prompt("pw.new2", 64, mask=True):
                await self.say("reg.pw.mismatch")
                continue
            db.set_password(self.user["id"], await self.hash_password(new))
            self.user = db.get_user(self.user["id"])
            await self.say("pw.changed")
            return
        await self.say("pw.force.fail")
        raise LogoutRequest()

    async def _show_paused(self, name: str) -> None:
        if await self.show(name):
            await self.pause()

    @staticmethod
    def is_birthday(birthdate: str, today: "time.struct_time") -> bool:
        """Heute Geburtstag? Wer am 29.2. geboren ist, feiert in Jahren ohne Schalttag am 28.2."""
        try:
            _y, mo, d = (int(x) for x in birthdate.split("-"))
        except ValueError:
            return False
        if (mo, d) == (2, 29) and not calendar.isleap(today.tm_year):
            d = 28
        return (today.tm_mon, today.tm_mday) == (mo, d)

    async def _event_screens(self, previous: Optional[int]) -> None:
        """Anzeigen nach der Anmeldung: `login1` bis `login9`, `sl<Stufe>` (höchste Stufe bis zur eigenen), `birthday`
        (nur beim ersten Anruf des Tages). Jede vorhandene Datei wartet auf eine Taste."""
        for n in range(1, 10):
            await self._show_paused("login%d" % n)
        levels = [n for n in self.theme.levels() if n <= self.level]
        if levels:
            await self._show_paused("sl%d" % max(levels))
        today = time.localtime()
        first_today = not previous or time.strftime("%Y-%m-%d", time.localtime(previous)) != time.strftime("%Y-%m-%d", today)
        if first_today and self.user.get("birthdate") and self.is_birthday(self.user["birthdate"], today):
            await self._show_paused("birthday")
        cfg = self.server.config
        if first_today and cfg.holiday_screens and self.term.ansi:       # Feiertagsbilder sind Farbgrafik
            for name in holidays.for_login(datetime.date(today.tm_year, today.tm_mon, today.tm_mday), cfg.holiday_days):
                await self._show_paused("holiday_" + name)

    async def _after_login(self) -> None:
        db, user = self.server.db, self.user
        if db.password_expired(user, self.server.config.pw_max_age_days):
            await self._force_password_change()
            user = self.user
        previous = user["last_login"]
        calls = 0 if user["level"] >= 200 else levels.pick(self.server.config, user["level"], "calls_per_day")
        if calls and db.calls_today(user["id"]) >= calls:
            await self.say("limits.calls.up", n=calls)
            raise LogoutRequest()
        db.log_call(user["id"], self.ip)
        self.user = db.get_user(user["id"])
        self.apply_prefs()
        await promote.check(self)
        self.day = time.strftime("%Y-%m-%d")
        self._base = db.usage(user["id"], self.day)["seconds"]
        self.login_ts = time.time()
        if self.time_left() is not None and self.time_left() <= 0:
            await self.say("limits.time.up")
            raise LogoutRequest()
        log.info("node %d: %s angemeldet von %s", self.node, user["handle"], self.ip)
        await self.server.plugins.emit("login", session=self)
        push.send(self.server.config, "login", self.user, self.via)
        await self._announce_login()
        if previous:
            when = profile.format_time(previous)
            await self.say("login.welcome", last=when)
        else:
            await self.say("login.first")
        if user["failed_logins"]:
            await self.say("login.failed.warn", n=user["failed_logins"])
            db.update_user(user["id"], failed_logins=0)
        new_msgs, boards = db.unread_summary(user["id"], self.level)
        new_mail = db.unread_mail(user["id"])
        if new_msgs or new_mail:
            await self.say("msg.summary.subs", msgs=new_msgs, boards=boards, mail=new_mail)
        new_files = db.unread_files(user["id"], self.level)
        if new_files:
            await self.say("files.summary", n=new_files)
        if verify.active(self.server.config) and not db.get_user(user["id"])["email_verified"]:
            await self.say("verify.hint")
        await extras.required_polls(self)
        new_polls = db.unvoted_polls(user["level"], user["id"])
        if new_polls:
            await self.say("poll.summary", n=new_polls)
        if user["level"] >= 200 and db.count_bbs("pending"):
            await self.say("bbs.summary", n=db.count_bbs("pending"))
        await infotexts.show_due(self)
        if new_mail and db.unread_mail(user["id"]) and await self.confirm("login.mail.ask", True, n=new_mail):
            from . import messages
            await messages.read_new_mail(self)
        await self._event_screens(previous)
        await self.show("news")
        await self.pause()
