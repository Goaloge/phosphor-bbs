"""Telnet-Server: Verbindungen annehmen, Nodes verwalten, Missbrauchsschutz."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import logging.handlers
import shlex
import sqlite3
import ssl
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import doors
from . import monitor
from . import archives, dnsbl, geoblock, levels
from .config import Config
from .db import Database
from .mailgw import SmtpServer
from .maintenance import Scheduler
from .ftpd import FtpServer
from .nntpd import NntpServer
from .pop3d import Pop3Server
from .ftn import FtnManager
from .banlist import BanLists
from .iplists import IpLists
from .plugins import PluginManager
from .session import Session
from .telnet import Disconnected
from . import access, control, qwknet
from .storage import Storage
from .theme import PKG_THEMES, SCREEN_NAME, Theme
from .web import WebServer

ACCOUNT_CHECK_SECONDS = 2.0                 # wie oft angemeldete Konten gegen die Datenbank geprüft werden

log = logging.getLogger("phosphor")
audit_log = logging.getLogger("phosphor.audit")


class Guard:
    """Sperrt IPs vorübergehend nach zu vielen Fehlversuchen."""

    def __init__(self, config: Config, lists: Optional[IpLists] = None):
        self.cfg = config
        self.lists = lists
        self.fails: Dict[str, List[float]] = {}
        self.banned: Dict[str, float] = {}
        self.seen: Dict[str, List[float]] = {}
        self.on_ban = None                          # Rückruf(ip, Grund) bei jeder neuen Sperre

    def whitelisted(self, ip: str) -> bool:
        return self.lists is not None and self.lists.whitelisted(ip)

    def blacklisted(self, ip: str) -> bool:
        return self.lists is not None and self.lists.blacklisted(ip)

    def banned_now(self, ip: str) -> bool:
        """True, wenn von dieser Adresse nichts angenommen wird: Blacklist oder vorübergehende Sperre (die Whitelist gewinnt)."""
        if self.whitelisted(ip):
            return False
        return self.blacklisted(ip) or self.banned.get(ip, 0) > time.time()

    def fail(self, ip: str) -> None:
        if self.whitelisted(ip):
            return
        now = time.time()
        recent = [t for t in self.fails.get(ip, []) if now - t < 600] + [now]
        if len(recent) >= self.cfg.ban_after_fails:
            self.ban(ip, "fails")
            recent = []
        self.fails[ip] = recent

    def ban(self, ip: str, reason: str) -> None:
        self.banned[ip] = time.time() + self.cfg.ban_minutes * 60
        log.warning("IP %s gesperrt für %d Minuten (%s)", ip, self.cfg.ban_minutes,
                    "zu viele Verbindungen" if reason == "rate" else "Fehlversuche")
        if self.on_ban:
            try:
                self.on_ban(ip, reason)
            except Exception:
                log.exception("Sperr-Programm konnte nicht gestartet werden")

    @staticmethod
    def local(ip: str) -> bool:
        """Dieser Rechner selbst: Statusprüfungen der Steuerung verbinden sich laufend und dürfen ihn nicht aussperren."""
        return ip == "::1" or ip.startswith(("127.", "::ffff:127."))

    def connect(self, ip: str) -> bool:
        """Verbindung zählen. False, wenn die Adresse damit zu oft verbunden hat und jetzt gesperrt ist."""
        n = self.cfg.conn_ban_count
        if n <= 0 or self.local(ip) or self.whitelisted(ip):
            return True
        now = time.time()
        recent = [t for t in self.seen.get(ip, []) if now - t < max(1, self.cfg.conn_ban_window)] + [now]
        if len(recent) > n:
            self.seen.pop(ip, None)
            self.ban(ip, "rate")
            return False
        self.seen[ip] = recent
        if len(self.seen) > 5000:                               # alte Einträge nicht ewig sammeln
            for k in [k for k, v in self.seen.items() if now - v[-1] > self.cfg.conn_ban_window]:
                del self.seen[k]
        return True


LOG_LEVELS = {"warning": logging.WARNING, "info": logging.INFO, "debug": logging.DEBUG}


class _Console(logging.StreamHandler):
    """Ausgabe auf der Konsole. Leitet die Oberfläche sie nach `run.out` um (PHOSPHOR_RUN_OUT), wird die Datei bei
    `limit` Bytes geleert: alles steht ohnehin auch in bbs.log, das eigene alte Stände behält."""

    def __init__(self, limit: int):
        super().__init__()
        self.limit = limit if os.environ.get("PHOSPHOR_RUN_OUT") else 0

    def emit(self, record: logging.LogRecord) -> None:
        if self.limit:
            try:
                fd = self.stream.fileno()
                if os.fstat(fd).st_size > self.limit:
                    os.ftruncate(fd, 0)
            except (OSError, ValueError):
                pass
        super().emit(record)


def setup_logging(base_dir: Path, cfg: Optional[Config] = None) -> None:
    """Protokolle einrichten: Stufe, Größe und Anzahl der Dateien kommen aus den Einstellungen (Standard: info, 1000 KB, 5)."""
    logdir = Path(base_dir) / "data" / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    if cfg is None:
        try:
            cfg = Config.load(Path(base_dir) / "config" / "bbs.json")
        except (OSError, ValueError):
            cfg = Config()
    size = max(100, min(100_000, int(cfg.log_max_kb))) * 1000
    keep = max(1, min(50, int(cfg.log_keep)))
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger("phosphor")
    if root.handlers:
        return
    root.setLevel(LOG_LEVELS.get(str(cfg.log_level).strip().lower(), logging.INFO))
    audit = logging.handlers.RotatingFileHandler(logdir / "audit.log", maxBytes=size,
                                                 backupCount=keep, encoding="utf-8")
    audit.setFormatter(fmt)
    logging.getLogger("phosphor.audit").addHandler(audit)
    for h in (_Console(size),
              logging.handlers.RotatingFileHandler(logdir / "bbs.log", maxBytes=size,
                                                   backupCount=keep, encoding="utf-8")):
        h.setFormatter(fmt)
        root.addHandler(h)


class BBSServer:
    def __init__(self, base_dir: Path, config: Optional[Config] = None):
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config" / "bbs.json"
        self.config = config or Config.load(self.config_path)
        self.started = time.time()
        self.db = Database(self.base_dir / "data" / "bbs.db")
        self.storage = Storage(self.base_dir, self.db, self.config.file_roots, self.config.files_dir)
        self.theme = Theme(self.base_dir, self.config.theme)
        self._theme_stamp = self.theme.signature()
        self._themes: dict = {}                    # weitere Themes: Name -> (Theme, Stand)
        self.control = control.Publisher(self)
        self.iplists = IpLists(self.base_dir / "config")
        self.banlists = BanLists(self.base_dir / "config")
        self.levels = levels.Levels(self.base_dir)
        self.config.levels = self.levels                # Stufen-Tabelle; levels.pick() liest sie über die Konfiguration
        self.guard = Guard(self.config, self.iplists)
        self.guard.on_ban = self._run_ban_command
        self.geo = geoblock.CountryBlock(self.base_dir, self.config.block_countries)
        self.files_dir = self.base_dir / "data" / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir = self.base_dir / "data" / "tmp"
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.nodes: Dict[int, Session] = {}
        self._per_ip: Dict[str, int] = {}
        self._server: Optional[asyncio.AbstractServer] = None
        self.scheduler = Scheduler(self)
        self._sched_task: Optional[asyncio.Future] = None
        self._watch_task: Optional[asyncio.Future] = None
        self._tls_server: Optional[asyncio.AbstractServer] = None
        self._ssh = None
        self.web: Optional[WebServer] = None
        self.plugins = PluginManager(self)
        self.ftn: Optional[FtnManager] = None
        self.nntp: Optional[NntpServer] = None
        self.smtp: Optional[SmtpServer] = None
        self.pop3: Optional[Pop3Server] = None
        self.ftp: Optional[FtpServer] = None
        self.qwk_hubs: list = []

    def audit(self, text: str) -> None:
        """Verwaltungsaktionen protokollieren (data/logs/audit.log)."""
        audit_log.info(text)

    def download_remaining(self, user, day: Optional[str] = None) -> Optional[int]:
        """Noch erlaubte Download-Bytes heute; None = unbegrenzt (Sysops immer)."""
        if user["level"] >= 200:
            return None
        limit = user.get("dl_limit_mb")
        if limit is None:
            limit = levels.pick(self.config, user["level"], "daily_download_mb")
        if not limit:
            return None
        limit += access.group_extras(self.db, user["id"])["dl_mb"]
        used = self.db.usage(user["id"], day or time.strftime("%Y-%m-%d"))["dl_bytes"]
        return max(0, limit * 1048576 - used)

    def _path(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else self.base_dir / p

    async def start(self) -> None:
        self.plugins.load_all()
        lacking = archives.missing(self.config.archivers)
        if lacking:
            log.warning("%s", archives.missing_hint(lacking))
        self._server = await asyncio.start_server(
            self._handle, self.config.host, self.config.port)
        self._note(self.db.monitor_prune, monitor.KEEP_DAYS)
        stale = doors.kill_stale_dos(self.tmp_dir)    # erst nach dem Port: so läuft sicher keine zweite BBS dieser Instanz
        if stale:
            log.warning("%d verwaiste DOS-Door-Prozesse beendet", stale)
        cfg = self.config
        if cfg.tls_port:
            cert, key = self._path(cfg.tls_cert), self._path(cfg.tls_key)
            if cert.exists() and key.exists():
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(str(cert), str(key))
                self._tls_server = await asyncio.start_server(
                    self._handle_tls, cfg.host, cfg.tls_port, ssl=ctx)
            else:
                log.error("tls_port gesetzt, aber Zertifikat fehlt (%s). Erzeugen mit: "
                          "python -m phosphor cert", cert)
        if cfg.ssh_port:
            from . import sshd
            self._ssh = await sshd.start_ssh(self)
        self.ftn = FtnManager(self)
        await self.ftn.start()
        if cfg.nntp_port:
            self.nntp = NntpServer(self)
            await self.nntp.start()
            if self.nntp._server is None:
                self.nntp = None
        if cfg.smtp_port:
            self.smtp = SmtpServer(self)
            await self.smtp.start()
        if cfg.pop3_port:
            self.pop3 = Pop3Server(self, cfg.pop3_host, cfg.pop3_port, cfg.pop3_tls)
            await self.pop3.start()
            if not self.pop3.running:
                self.pop3 = None
        if cfg.ftp_port:
            self.ftp = FtpServer(self, cfg.ftp_host, cfg.ftp_port, cfg.ftp_tls)
            await self.ftp.start()
            if not self.ftp.running:
                self.ftp = None
        self.qwk_hubs = qwknet.load(self.base_dir)
        if cfg.web_port:
            self.web = WebServer(self)
            await self.web.start()
            if self.web._server is None:
                self.web = None
        self._watch_task = asyncio.ensure_future(self._watch_accounts())
        try:
            self.control.publish()
        except OSError:
            log.exception("online.json konnte nicht geschrieben werden")
        self.plugins.on_emit = self.emit_signal
        self.db.echo_subscribed = self.config.echo_subscribed
        self.db.real_name_check = lambda tag: bool(getattr(self, "ftn", None)) and self.ftn.needs_real_name(tag)
        await self.plugins.emit("startup", server=self)
        self.plugins.start_timers()

    async def _watch_accounts(self) -> None:
        """Angemeldete Anrufer gegen die Datenbank prüfen: Wer gesperrt oder gelöscht wurde (zum Beispiel über die
        Steuer-Oberfläche, die ein eigener Prozess ist), wird nach wenigen Sekunden getrennt. Stufenänderungen gelten sofort."""
        while True:
            await asyncio.sleep(ACCOUNT_CHECK_SECONDS)
            try:
                self.check_theme()
                await self.check_accounts()
                self.control.publish()
                await control.process(self)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Kontenprüfung fehlgeschlagen")

    def theme_names(self) -> list:
        """Wählbare Themes: das eingestellte zuerst, dann alle aus `themes`, die es gibt."""
        out = [self.config.theme]
        for name in self.config.themes:
            if name not in out and SCREEN_NAME.match(name) and any(
                    (root / name).is_dir() for root in (self.base_dir / "themes", PKG_THEMES)):
                out.append(name)
        return out

    def theme_for(self, name: str) -> Theme:
        """Theme eines Anrufers. Plugin-Ergänzungen des Haupt-Themes gelten auch hier; bei kaputten Dateien das Haupt-Theme."""
        if not name or name == self.config.theme or name not in self.theme_names():
            return self.theme
        cached = self._themes.get(name)
        if cached is None:
            cached = self._themes[name] = self._load_theme(name)
        return cached[0] or self.theme

    def _load_theme(self, name: str) -> tuple:
        stamp = None
        try:
            theme = Theme(self.base_dir, name)
            stamp = (theme.signature(), len(self.theme._plugin_log))
            theme.adopt(self.theme._plugin_log)
        except Exception as exc:
            log.warning("Theme %s nicht geladen (%s)", name, exc)
            return None, stamp
        return theme, stamp

    def check_theme(self) -> bool:
        """Hat sich eine Datei des Themes im Instanz-Ordner geändert, wird es neu gelesen (Texte, Menüs, Bilder gelten dann sofort,
        auch für laufende Anrufer). Ist eine Datei kaputt, bleibt das alte Theme aktiv, bis sie repariert ist."""
        for name, (theme, seen) in list(self._themes.items()):
            if theme is None or seen != (theme.signature(), len(self.theme._plugin_log)):
                del self._themes[name]                  # beim nächsten Zugriff neu laden
        stamp = self.theme.signature()
        if stamp == self._theme_stamp:
            return False
        self._theme_stamp = stamp
        try:
            self.theme = self.theme.reload()
        except Exception as exc:
            log.warning("Theme nicht neu geladen (%s)", exc)
            self.audit("theme reload failed: %s" % exc)
            return False
        self.audit("theme reloaded")
        return True

    async def check_accounts(self) -> int:
        """Ein Durchlauf der Kontenprüfung; liefert die Zahl getrennter Anrufer."""
        kicked = 0
        self.apply_expiry()
        for node, sess in list(self.nodes.items()):
            user = sess.user
            if not user:
                continue
            row = self.db.get_user(user["id"])
            if row is None or row["pw_hash"] == "!":
                reason = "login.deleted"
            elif row["locked"]:
                reason = "login.locked_now"
            else:
                if isinstance(user, dict) and user.get("level") != row["level"]:
                    user["level"] = row["level"]
                continue
            self.audit("account watch: disconnected node %d (%s): %s" % (node, user["handle"], reason))
            await self._disconnect(sess, reason)
            kicked += 1
        return kicked

    def apply_expiry(self) -> int:
        """Abgelaufene Konten auf ihre Ablauf-Stufe setzen. Laufende Anrufer bekommen die neue Stufe über check_accounts."""
        done = self.db.expire_users()
        for u in done:
            self.audit("account expired: %s level %d -> %d" % (u["handle"], u["level"], u["expire_to"]))
        return len(done)

    async def _disconnect(self, sess: Session, text_key: str) -> None:
        """Anrufer mit einem Hinweis trennen (keiner mitten in einer Dateiübertragung, dort würde er den Datenstrom stören)."""
        try:
            if not getattr(sess.stream, "transfer", False):
                await asyncio.wait_for(sess.term.send("\r\n" + sess.t(text_key) + "|07\r\n"), 2)
        except Exception:                                        # noqa: BLE001 - Verbindung kann schon weg sein
            pass
        finally:
            try:
                sess.stream.writer.close()
            except Exception:                                    # noqa: BLE001
                pass

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1]

    @property
    def tls_port(self) -> Optional[int]:
        return self._tls_server.sockets[0].getsockname()[1] if self._tls_server else None

    @property
    def ssh_port(self) -> Optional[int]:
        return self._ssh.get_port() if self._ssh else None

    def emit_signal(self, event: str) -> None:
        from .events import EMIT_SIGNALS, signal_if_wanted
        if event in EMIT_SIGNALS:
            signal_if_wanted(self.base_dir, EMIT_SIGNALS[event])

    async def serve_forever(self) -> None:
        await self.start()
        self._sched_task = asyncio.ensure_future(self.scheduler.run())
        log.info("%s läuft auf %s:%d%s%s", self.config.bbs_name, self.config.host, self.port,
                 " (TLS %d)" % self.tls_port if self.tls_port else "",
                 " (SSH %d)" % self.ssh_port if self.ssh_port else "")
        if self.web:
            log.info("Web: %s://%s:%d/", "https" if self.web.tls else "http", self.config.web_host, self.web.port)
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._sched_task:
            self._sched_task.cancel()
        if self._watch_task:
            self._watch_task.cancel()
        self.control.remove()
        try:
            self.plugins.stop_timers()
            await self.plugins.emit("shutdown", server=self)
        except Exception:
            log.exception("shutdown-Hook fehlgeschlagen")
        for srv in (self._server, self._tls_server):
            if srv:
                srv.close()
                await srv.wait_closed()
        if self.web:
            await self.web.stop()
        if self.ftn:
            await self.ftn.stop()
        for gw in (self.nntp, self.smtp, self.pop3, self.ftp):
            if gw:
                await gw.stop()
        if self._ssh:
            self._ssh.close()
            await self._ssh.wait_closed()
        for sess in list(self.nodes.values()):
            sess.stream.writer.close()

    def _free_node(self) -> Optional[int]:
        for n in range(1, self.config.max_nodes + 1):
            if n not in self.nodes:
                return n
        return None

    def _run_ban_command(self, ip: str, reason: str) -> None:
        """Bei einer neuen Sperre das eingestellte Programm starten (zum Beispiel für die Firewall). Ohne Shell, {ip} wird ersetzt."""
        text = (self.config.ban_command or "").strip()
        if not text:
            return
        try:
            ipaddress.ip_address(ip)                          # nur echte Adressen einsetzen
            argv = [w.replace("{ip}", ip) for w in shlex.split(text)]
        except ValueError:
            return
        if not argv:
            return

        async def go() -> None:
            try:
                proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                await asyncio.wait_for(proc.wait(), 30)
            except Exception as exc:
                log.warning("Sperr-Programm für %s fehlgeschlagen: %s", ip, exc)
        try:
            asyncio.get_running_loop().create_task(go())
        except RuntimeError:
            pass

    def _blocked_bytes(self, default: str) -> bytes:
        """Text für abgewiesene Anrufer: config/blocked.txt, wenn vorhanden (darf ANSI enthalten), sonst der Standardtext."""
        try:
            data = (self.base_dir / "config" / "blocked.txt").read_bytes()[:4096]
            if data.strip():
                return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        except OSError:
            pass
        return default.encode("ascii") + b"\r\n"

    def _note(self, action, *args):
        """Zahlen für den Monitor festhalten; ein Fehler dabei darf keinen Anruf stören."""
        try:
            return action(*args)
        except sqlite3.ProgrammingError:          # die Datenbank ist beim Beenden schon zu
            return None
        except Exception:
            log.exception("Monitor-Eintrag fehlgeschlagen")
            return None

    async def _reject(self, writer: asyncio.StreamWriter, text: str, blocked: bool = False) -> None:
        self._note(self.db.count_rejected)
        try:
            writer.write(self._blocked_bytes(text) if blocked else text.encode("ascii") + b"\r\n")
            await writer.drain()
        finally:
            writer.close()

    async def _login_watch(self, session, writer, node: int, ip: str) -> None:
        """Wer nach login_timeout Sekunden noch nicht angemeldet ist, wird getrennt (hält keine Leitung ohne Gegenleistung)."""
        await asyncio.sleep(self.config.login_timeout)
        if session.user is None:
            log.info("node %d: Anmeldung nach %d Sekunden nicht abgeschlossen, getrennt (%s)", node, self.config.login_timeout, ip)
            try:
                writer.close()
            except Exception:
                pass

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await self.serve(reader, writer, via="telnet")

    async def _handle_tls(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await self.serve(reader, writer, via="tls", secure=True)

    async def serve(self, reader, writer, via: str = "telnet", secure: bool = False,
                    telnet: bool = True, preauth_id: Optional[int] = None,
                    register_first: bool = False, size=(0, 0), term_mode: Optional[str] = None, local: bool = False) -> None:
        """Eine Verbindung bedienen - egal ob Telnet, Telnet über TLS oder SSH."""
        peer = writer.get_extra_info("peername")
        ip = peer[0] if peer else "?"
        if self.guard.blacklisted(ip):
            log.info("Verbindung von %s abgewiesen (Blacklist)", ip)
            return await self._reject(writer, "Access denied. / Zugriff verweigert.", blocked=True)
        if self.guard.banned_now(ip):
            return await self._reject(writer, "Too many failed attempts. Try again later.", blocked=True)
        if not local and not self.guard.whitelisted(ip):
            country = self.geo.blocked(ip)
            if country:
                log.info("Verbindung von %s abgewiesen (Land %s gesperrt)", ip, country.upper())
                return await self._reject(writer, "Access denied. / Zugriff verweigert.", blocked=True)
        if not local and not self.guard.connect(ip):
            return await self._reject(writer, "Too many connections. Try again later.", blocked=True)
        if self.config.dnsbl and not self.guard.whitelisted(ip):
            zone = await dnsbl.listed(ip, self.config.dnsbl)
            if zone:
                log.info("Verbindung von %s abgewiesen (DNSBL %s)", ip, zone)
                return await self._reject(writer, "Access denied. / Zugriff verweigert.")
        if self._per_ip.get(ip, 0) >= self.config.max_per_ip and not self.guard.whitelisted(ip):
            return await self._reject(writer, "Too many connections from your address.")
        node = self._free_node()
        if node is None:
            return await self._reject(writer, "All nodes are busy. Please call again later. "
                                              "/ Alle Leitungen belegt.")
        session = Session(self, reader, writer, node, ip, via=via, secure=secure, telnet=telnet,
                          preauth_id=preauth_id, register_first=register_first, size=size,
                          term_mode=term_mode, local=local)
        self.nodes[node] = session
        self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        log.info("node %d: Verbindung von %s (%s)", node, ip, via)
        cid = None if local else self._note(lambda: self.db.connection_open(monitor.who(self.base_dir, ip), via))
        watch = None
        if self.config.login_timeout > 0 and not local and preauth_id is None:
            watch = asyncio.get_running_loop().create_task(self._login_watch(session, writer, node, ip))
        try:
            await session.run()
        except (Disconnected, ConnectionError, OSError):
            pass
        except Exception:
            log.exception("node %d: unerwarteter Fehler", node)
        finally:
            if watch:
                watch.cancel()
            try:
                if session.user:
                    await self.plugins.emit("logout", session=session)
            except Exception:
                log.exception("node %d: logout-Hook fehlgeschlagen", node)
            try:
                session.flush_usage()
            except Exception:
                log.exception("node %d: Nutzung konnte nicht gespeichert werden", node)
            del self.nodes[node]
            if cid is not None:
                self._note(self.db.connection_close, cid, session.user["id"] if session.user else None)
            self._per_ip[ip] -= 1
            log.info("node %d: getrennt", node)
            writer.close()
