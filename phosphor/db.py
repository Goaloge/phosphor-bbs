"""SQLite-Datenbank mit einfachen Migrationen."""
from __future__ import annotations

import hashlib
import hmac
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Iterable

from . import acs

MIGRATIONS = [
    """
    CREATE TABLE users (
        id          INTEGER PRIMARY KEY,
        handle      TEXT NOT NULL UNIQUE COLLATE NOCASE,
        pw_hash     TEXT NOT NULL,
        real_name   TEXT NOT NULL DEFAULT '',
        email       TEXT NOT NULL DEFAULT '',
        location    TEXT NOT NULL DEFAULT '',
        level       INTEGER NOT NULL DEFAULT 10,
        lang        TEXT NOT NULL DEFAULT 'en',
        locked      INTEGER NOT NULL DEFAULT 0,
        created     INTEGER NOT NULL,
        last_login  INTEGER,
        call_count  INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE calls (
        id       INTEGER PRIMARY KEY,
        user_id  INTEGER NOT NULL REFERENCES users(id),
        ip       TEXT,
        at       INTEGER NOT NULL
    );
    CREATE INDEX calls_at ON calls(at);
    """,
    # Phase 2: Nachrichtenbereiche, private Post, One-Liner
    """
    CREATE TABLE msg_areas (
        id INTEGER PRIMARY KEY,
        tag TEXT NOT NULL UNIQUE COLLATE NOCASE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        read_level INTEGER NOT NULL DEFAULT 0,
        write_level INTEGER NOT NULL DEFAULT 10,
        sort INTEGER NOT NULL DEFAULT 100
    );
    CREATE TABLE messages (
        id INTEGER PRIMARY KEY,
        area_id INTEGER NOT NULL REFERENCES msg_areas(id),
        from_id INTEGER NOT NULL REFERENCES users(id),
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        reply_to INTEGER,
        created INTEGER NOT NULL,
        deleted INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX messages_area ON messages(area_id, id);
    CREATE TABLE msg_read (
        user_id INTEGER NOT NULL,
        area_id INTEGER NOT NULL,
        last_id INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (user_id, area_id)
    );
    CREATE TABLE mail (
        id INTEGER PRIMARY KEY,
        from_id INTEGER NOT NULL REFERENCES users(id),
        to_id INTEGER NOT NULL REFERENCES users(id),
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        created INTEGER NOT NULL,
        is_read INTEGER NOT NULL DEFAULT 0,
        deleted INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX mail_to ON mail(to_id, deleted);
    CREATE TABLE oneliners (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id),
        text TEXT NOT NULL,
        created INTEGER NOT NULL
    );
    INSERT INTO msg_areas (tag, name, description, sort) VALUES
        ('general', 'General', 'General discussion', 10),
        ('offtopic', 'Off-Topic', 'Anything else', 20),
        ('sysop', 'Sysop Feedback', 'Questions and feedback for the sysop', 30);
    """,
    # Phase 3: Dateibereiche
    """
    CREATE TABLE file_areas (
        id INTEGER PRIMARY KEY,
        tag TEXT NOT NULL UNIQUE COLLATE NOCASE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        read_level INTEGER NOT NULL DEFAULT 0,
        download_level INTEGER NOT NULL DEFAULT 10,
        upload_level INTEGER NOT NULL DEFAULT 10,
        sort INTEGER NOT NULL DEFAULT 100
    );
    CREATE TABLE files (
        id INTEGER PRIMARY KEY,
        area_id INTEGER NOT NULL REFERENCES file_areas(id),
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        size INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        uploader_id INTEGER NOT NULL REFERENCES users(id),
        uploaded INTEGER NOT NULL,
        downloads INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ok'
    );
    CREATE INDEX files_area ON files(area_id, id);
    CREATE INDEX files_sha ON files(sha256);
    CREATE TABLE file_scan (
        user_id INTEGER PRIMARY KEY,
        last_id INTEGER NOT NULL DEFAULT 0
    );
    INSERT INTO file_areas (tag, name, description, sort) VALUES
        ('general', 'General Files', 'Uploads of all kinds', 10),
        ('utils', 'Utilities', 'Tools and utilities', 20);
    """,
    # Phase 4: Limits und Nutzungsstatistik
    """
    ALTER TABLE users ADD COLUMN time_limit INTEGER;
    ALTER TABLE users ADD COLUMN dl_limit_mb INTEGER;
    CREATE TABLE usage (
        user_id INTEGER NOT NULL,
        day TEXT NOT NULL,
        seconds INTEGER NOT NULL DEFAULT 0,
        dl_bytes INTEGER NOT NULL DEFAULT 0,
        msgs INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (user_id, day)
    );
    """,
    # Phase 5: Plugin-Speicher
    """
    CREATE TABLE plugin_kv (
        plugin TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT NOT NULL,
        PRIMARY KEY (plugin, key)
    );
    """,
    # Phase 6: Netzwerke (QWK, FidoNet)
    """
    ALTER TABLE users ADD COLUMN system INTEGER NOT NULL DEFAULT 0;
    INSERT INTO users (handle, pw_hash, level, locked, system, created)
        VALUES ('Network', '!', 0, 1, 1, strftime('%s','now'));
    ALTER TABLE msg_areas ADD COLUMN echotag TEXT NOT NULL DEFAULT '';
    ALTER TABLE messages ADD COLUMN from_name TEXT;
    ALTER TABLE messages ADD COLUMN to_name TEXT;
    ALTER TABLE messages ADD COLUMN msgid TEXT;
    ALTER TABLE messages ADD COLUMN origin TEXT;
    ALTER TABLE messages ADD COLUMN net_status TEXT NOT NULL DEFAULT '';
    CREATE INDEX messages_net ON messages(net_status);
    ALTER TABLE mail ADD COLUMN from_name TEXT;
    ALTER TABLE mail ADD COLUMN origin TEXT;
    CREATE TABLE seen_msgid (
        msgid TEXT PRIMARY KEY,
        at INTEGER NOT NULL
    );
    CREATE TABLE netmail_out (
        id INTEGER PRIMARY KEY,
        from_id INTEGER NOT NULL REFERENCES users(id),
        to_name TEXT NOT NULL,
        to_addr TEXT NOT NULL,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        created INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending'
    );
    CREATE TABLE qwk_sel (
        user_id INTEGER NOT NULL,
        area_id INTEGER NOT NULL,
        PRIMARY KEY (user_id, area_id)
    );
    """,
    # 7: Ratios (Upload-Guthaben) und Gruppen
    """
    ALTER TABLE users ADD COLUMN credits INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN up_bytes INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN up_files INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN dl_total INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN dl_files INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN ratio_factor INTEGER;
    ALTER TABLE users ADD COLUMN ratio_free INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE file_areas ADD COLUMN free_dl INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE bbs_groups (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        description TEXT NOT NULL DEFAULT '',
        ratio_factor INTEGER,
        ratio_free INTEGER NOT NULL DEFAULT 0,
        extra_minutes INTEGER NOT NULL DEFAULT 0,
        extra_dl_mb INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE user_groups (
        user_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        PRIMARY KEY (user_id, group_id)
    );
    CREATE TABLE area_groups (
        kind TEXT NOT NULL,
        area_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        PRIMARY KEY (kind, area_id, group_id)
    );
    """,
    # 8: Zugriffs-Ausdrücke (ACS)
    """
    ALTER TABLE msg_areas ADD COLUMN acs TEXT NOT NULL DEFAULT '';
    ALTER TABLE msg_areas ADD COLUMN post_acs TEXT NOT NULL DEFAULT '';
    ALTER TABLE file_areas ADD COLUMN acs TEXT NOT NULL DEFAULT '';
    ALTER TABLE file_areas ADD COLUMN download_acs TEXT NOT NULL DEFAULT '';
    ALTER TABLE file_areas ADD COLUMN upload_acs TEXT NOT NULL DEFAULT '';
    """,
    # 9: Ordner (beliebig tief verschachtelt) für Nachrichten- und Dateibereiche
    """
    CREATE TABLE folders (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL,
        parent_id INTEGER,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        sort INTEGER NOT NULL DEFAULT 0,
        read_level INTEGER NOT NULL DEFAULT 0,
        acs TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_folders_parent ON folders (kind, parent_id);
    ALTER TABLE msg_areas ADD COLUMN folder_id INTEGER;
    ALTER TABLE file_areas ADD COLUMN folder_id INTEGER;
    """,
    # Phase 15: Aufbewahrung von Nachrichten, Konto-Ablauf
    """
    ALTER TABLE msg_areas ADD COLUMN max_messages INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE msg_areas ADD COLUMN max_age_days INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN expires INTEGER;
    ALTER TABLE users ADD COLUMN expire_to INTEGER NOT NULL DEFAULT 1;
    """,
    """
    ALTER TABLE users ADD COLUMN signature TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN bank_minutes INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE mail ADD COLUMN sender_deleted INTEGER NOT NULL DEFAULT 0;
    """,
    # Anmeldung: zusätzliche Profilfelder, Passwortalter, unsichtbar, Fehlversuche
    """
    ALTER TABLE users ADD COLUMN address TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN phone TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN birthdate TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN gender TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN note TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN pw_changed INTEGER;
    ALTER TABLE users ADD COLUMN invisible INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0;
    """,
    # 13: Start-Menü pro Benutzer (leer = Standard aus der Konfiguration)
    """
    ALTER TABLE users ADD COLUMN start_menu TEXT NOT NULL DEFAULT '';
    """,
    # 15: persönliche Einstellungen: Bildschirmgröße, Standard-Protokoll, Menü-Bedienung
    """
    ALTER TABLE users ADD COLUMN screen_width INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN screen_height INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN protocol TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN menu_mode TEXT NOT NULL DEFAULT '';
    """,
    # 14: Voting Booth (Umfragen) und BBS-Liste
    """
    CREATE TABLE polls (
        id        INTEGER PRIMARY KEY,
        question  TEXT NOT NULL,
        min_level INTEGER NOT NULL DEFAULT 0,
        closed    INTEGER NOT NULL DEFAULT 0,
        created   INTEGER NOT NULL
    );
    CREATE TABLE poll_options (
        id      INTEGER PRIMARY KEY,
        poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
        text    TEXT NOT NULL,
        sort    INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX poll_options_poll ON poll_options(poll_id, sort);
    CREATE TABLE poll_votes (
        poll_id   INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
        user_id   INTEGER NOT NULL REFERENCES users(id),
        option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
        created   INTEGER NOT NULL,
        PRIMARY KEY (poll_id, user_id)
    );
    CREATE TABLE bbs_list (
        id          INTEGER PRIMARY KEY,
        name        TEXT NOT NULL,
        host        TEXT NOT NULL,
        port        INTEGER NOT NULL DEFAULT 23,
        sysop       TEXT NOT NULL DEFAULT '',
        software    TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        added_by    INTEGER REFERENCES users(id),
        status      TEXT NOT NULL DEFAULT 'pending',
        created     INTEGER NOT NULL
    );
    CREATE UNIQUE INDEX bbs_list_addr ON bbs_list(lower(host), port);
    CREATE INDEX bbs_list_status ON bbs_list(status, name);
    """,
    # 16: E-Mail-Bestätigung (Code per Mail). Bestehende Konten gelten als bestätigt, damit niemand ausgesperrt wird.
    """
    ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN verify_hash TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN verify_expires INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN verify_tries INTEGER NOT NULL DEFAULT 0;
    UPDATE users SET email_verified=1;
    """,
    """
    ALTER TABLE file_areas ADD COLUMN path TEXT NOT NULL DEFAULT '';
    ALTER TABLE files ADD COLUMN stored TEXT NOT NULL DEFAULT '';
    ALTER TABLE files ADD COLUMN offline INTEGER NOT NULL DEFAULT 0;
    """,
    """
    CREATE TABLE newscan_off (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        area_id INTEGER NOT NULL REFERENCES msg_areas(id) ON DELETE CASCADE,
        PRIMARY KEY (user_id, area_id));
    """,
    """
    ALTER TABLE users ADD COLUMN theme TEXT NOT NULL DEFAULT '';
    """,
    """
    CREATE TABLE twits (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name    TEXT NOT NULL,
        PRIMARY KEY (user_id, name));
    """,
    """
    ALTER TABLE polls ADD COLUMN required INTEGER NOT NULL DEFAULT 0;
    """,
    # 22: Taglines
    """
    ALTER TABLE users ADD COLUMN tagline INTEGER NOT NULL DEFAULT 0;
    """,
    # 23: Entwurf einer unterbrochenen Nachricht (einer je Benutzer)
    """
    CREATE TABLE drafts (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        subject TEXT NOT NULL,
        body    TEXT NOT NULL,
        saved   INTEGER NOT NULL);
    """,
    # 24: privater Entwurf (Post, Rundmail) wird nie für ein öffentliches Brett angeboten
    """
    ALTER TABLE drafts ADD COLUMN private INTEGER NOT NULL DEFAULT 1;
    """,
    # 25: Netmail-Flags ("crash", "hold", "direct" oder "")
    """
    ALTER TABLE netmail_out ADD COLUMN flag TEXT NOT NULL DEFAULT '';
    """,
    # 26: Antworten auf die eigenen Fragen bei der Registrierung ("Frage<TAB>Antwort" je Zeile)
    """
    ALTER TABLE users ADD COLUMN answers TEXT NOT NULL DEFAULT '';
    """,
    # 27: mehrere Entwürfe je Benutzer
    """
    CREATE TABLE drafts_new (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        subject TEXT NOT NULL,
        body    TEXT NOT NULL,
        saved   INTEGER NOT NULL,
        private INTEGER NOT NULL DEFAULT 1);
    INSERT INTO drafts_new (user_id,subject,body,saved,private) SELECT user_id,subject,body,saved,private FROM drafts;
    DROP TABLE drafts;
    ALTER TABLE drafts_new RENAME TO drafts;
    CREATE INDEX drafts_user ON drafts(user_id);
    """,
    # 28: einzelne Benutzer von der Leerlaufgrenze ausnehmen
    """
    ALTER TABLE users ADD COLUMN no_idle INTEGER NOT NULL DEFAULT 0;
    """,
    # 29: eigene Farbe des Lightbar-Balkens
    """
    ALTER TABLE users ADD COLUMN bar_color TEXT NOT NULL DEFAULT '';
    """,
    # 30: Trennzeilen in den Bereichslisten (stehen beim ersten Bereich darunter)
    """
    ALTER TABLE msg_areas ADD COLUMN heading TEXT NOT NULL DEFAULT '';
    ALTER TABLE file_areas ADD COLUMN heading TEXT NOT NULL DEFAULT '';
    """,
    # 31: weitere Angaben und Einstellungen der Benutzer
    """
    ALTER TABLE users ADD COLUMN zipcode TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN mobile TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN user_note TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN date_format TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN editor_mode TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN msg_index TEXT NOT NULL DEFAULT '';
    """,
    # 32: Punkte für Aktionen
    """
    ALTER TABLE users ADD COLUMN points INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN points_day TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN points_today INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN points_marks TEXT NOT NULL DEFAULT '';
    """,
    # 33: Aufnahmeanträge für ein eigenes Netz
    """
    CREATE TABLE net_applications (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        network TEXT NOT NULL DEFAULT '',
        bbs_name TEXT NOT NULL,
        location TEXT NOT NULL DEFAULT '',
        host TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open',
        address TEXT NOT NULL DEFAULT '',
        created INTEGER NOT NULL
    );
    """,
    # 34: welche Info-Texte jemand schon gesehen hat
    """
    CREATE TABLE info_seen (
        user_id INTEGER NOT NULL,
        text_id INTEGER NOT NULL,
        stamp TEXT NOT NULL,
        day TEXT NOT NULL,
        PRIMARY KEY (user_id, text_id)
    );
    """,
    # Trennzeilen auch zwischen den Ordnern
    """
    ALTER TABLE folders ADD COLUMN heading TEXT NOT NULL DEFAULT '';
    """,
    # Monitor: Verbindungen (ohne IP-Adresse), abgewiesene je Tag, empfangene Netzdateien
    """
    CREATE TABLE connections (
        id      INTEGER PRIMARY KEY,
        at      INTEGER NOT NULL,
        ended   INTEGER,
        who     TEXT NOT NULL,
        via     TEXT NOT NULL,
        user_id INTEGER
    );
    CREATE INDEX connections_at ON connections(at);
    CREATE TABLE rejected (day TEXT PRIMARY KEY, n INTEGER NOT NULL);
    CREATE TABLE received (
        id      INTEGER PRIMARY KEY,
        at      INTEGER NOT NULL,
        address TEXT NOT NULL,
        files   INTEGER NOT NULL,
        bytes   INTEGER NOT NULL
    );
    CREATE INDEX received_at ON received(at);
    """,
    # Netz-Adressen im Nachrichtenmenü je Anrufer abschaltbar
    """
    ALTER TABLE users ADD COLUMN netbox TEXT NOT NULL DEFAULT '';
    """,
]

def _statements(script: str):
    """Ein SQL-Skript in einzelne Anweisungen zerlegen (Semikolons in Texten und Triggern bleiben heil)."""
    buf = ""
    for line in script.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            if buf.strip():
                yield buf.strip()
            buf = ""
    if buf.strip():
        yield buf.strip()


def _fold(value: Any) -> str:
    return value.casefold() if isinstance(value, str) else ""


class RealNameMissing(ValueError):
    pass


def real_name_of(user) -> str:
    """Der echte Name, wenn er nach Vor- und Nachname aussieht, sonst ""."""
    name = " ".join(str((user or {}).get("real_name") or "").split())
    return name[:35] if len(name.split()) >= 2 else ""


_UPDATABLE = {"real_name", "email", "location", "level", "lang", "locked",
              "pw_hash", "last_login", "call_count", "time_limit", "dl_limit_mb", "ratio_factor",
              "ratio_free", "expires", "expire_to", "signature", "bank_minutes", "address", "phone", "birthdate",
              "gender", "note", "pw_changed", "invisible", "failed_logins", "start_menu", "screen_width", "screen_height",
              "protocol", "menu_mode", "bar_color", "email_verified", "theme", "tagline", "answers", "no_idle",
              "zipcode", "mobile", "user_note", "date_format", "editor_mode", "msg_index", "netbox", "points"}


# Bereichs-Zugriff über Gruppen: Hat ein Bereich Gruppen, müssen Benutzer Mitglied einer davon sein (Stufe 200+ immer).
_GROUP_OK = ("(:lvl>=200 OR NOT EXISTS (SELECT 1 FROM area_groups ag WHERE ag.kind=:kind AND ag.area_id=a.id) "
             "OR EXISTS (SELECT 1 FROM area_groups ag JOIN user_groups ug ON ug.group_id=ag.group_id "
             "WHERE ag.kind=:kind AND ag.area_id=a.id AND ug.user_id=:uid))")


# Ignorierte Absender (Twit-Filter): `{m}` ist die Tabelle mit from_id/from_name, `:uid` bzw. `?` der Leser.
_NOT_TWIT = ("NOT EXISTS (SELECT 1 FROM twits t WHERE t.user_id={uid} AND t.name="
             "fold(COALESCE({m}.from_name, (SELECT handle FROM users WHERE id={m}.from_id))))")


class Database:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.create_function("fold", 1, _fold, deterministic=True)   # Groß-/Kleinschreibung auch bei Umlauten
        for attempt in range(20):                       # beim ersten Öffnen durch mehrere Prozesse gleichzeitig kann das kurz belegt sein
            try:
                self.conn.execute("PRAGMA journal_mode=WAL")
                break
            except sqlite3.OperationalError:
                if attempt == 19:
                    raise
                time.sleep(0.1)
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        """Schema aktualisieren. Unter einer Schreibsperre und mit erneutem Lesen der Version, damit zwei Prozesse
        oder Threads (z. B. BBS und Steuer-Oberfläche) nicht gleichzeitig dieselbe Änderung ausführen."""
        if self.conn.execute("PRAGMA user_version").fetchone()[0] >= len(MIGRATIONS):
            return
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            for i in range(version, len(MIGRATIONS)):
                for stmt in _statements(MIGRATIONS[i]):
                    self.conn.execute(stmt)
                self.conn.execute("PRAGMA user_version=%d" % (i + 1))
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def close(self) -> None:
        self.conn.close()

    # --- Benutzer -------------------------------------------------------
    def create_user(self, handle: str, pw_hash: str, **fields: Any) -> int:
        cols = {"real_name", "email", "location", "level", "lang", "expires", "expire_to", "address", "phone", "birthdate",
                "gender", "pw_changed", "zipcode", "mobile", "user_note"}
        extra = {k: v for k, v in fields.items() if k in cols}
        names = ["handle", "pw_hash", "created"] + list(extra)
        values = [handle, pw_hash, int(time.time())] + list(extra.values())
        sql = "INSERT INTO users (%s) VALUES (%s)" % (
            ",".join(names), ",".join("?" * len(names)))
        uid = self.conn.execute(sql, values).lastrowid
        if not self.echo_subscribed:                         # Netzbretter nicht abonniert: nur eigene Bretter zählen
            self.conn.execute("INSERT OR IGNORE INTO newscan_off (user_id,area_id) SELECT ?, id FROM msg_areas WHERE echotag!=''", (uid,))
        return uid

    def get_user_by_handle(self, handle: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM users WHERE handle=?", (handle,)).fetchone()
        return dict(row) if row else None

    def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def update_user(self, user_id: int, **fields: Any) -> None:
        bad = set(fields) - _UPDATABLE
        if bad:
            raise ValueError("nicht änderbar: %s" % ", ".join(sorted(bad)))
        if not fields:
            return
        sets = ",".join("%s=?" % k for k in fields)
        self.conn.execute("UPDATE users SET %s WHERE id=?" % sets,
                          list(fields.values()) + [user_id])

    def set_password(self, user_id: int, pw_hash: str, forced: bool = False) -> None:
        """Setzt das Passwort und merkt sich wann. `forced` = vom Sysop zurückgesetzt: gilt mit Passwort-Ablauf als abgelaufen."""
        self.conn.execute("UPDATE users SET pw_hash=?, pw_changed=? WHERE id=?",
                          (pw_hash, 1 if forced else int(time.time()), user_id))

    def password_expired(self, user: Dict[str, Any], max_age_days: int, now: Optional[int] = None) -> bool:
        if max_age_days <= 0 or user.get("pw_hash") == "!":
            return False
        ref = user.get("pw_changed")
        ref = ref if ref is not None else user.get("created") or 0
        return ref < (now or int(time.time())) - max_age_days * 86400

    def count_users(self) -> int:
        """Echte Konten: ohne das Netzkonto und ohne gelöschte (anonymisierte) Konten, die nur für alte Nachrichten bleiben."""
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE system=0 AND pw_hash!='!'").fetchone()[0]

    def list_users(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM users WHERE system=0 ORDER BY handle").fetchall()
        return [dict(r) for r in rows]

    # --- Monitor --------------------------------------------------------
    def connection_open(self, who: str, via: str) -> int:
        return self.conn.execute("INSERT INTO connections (at, who, via) VALUES (?,?,?)",
                                 (int(time.time()), who, via)).lastrowid

    def connection_close(self, cid: int, user_id: Optional[int]) -> None:
        self.conn.execute("UPDATE connections SET ended=?, user_id=? WHERE id=?", (int(time.time()), user_id, cid))

    def count_rejected(self) -> None:
        day = time.strftime("%Y-%m-%d")
        self.conn.execute("INSERT OR IGNORE INTO rejected (day, n) VALUES (?, 0)", (day,))
        self.conn.execute("UPDATE rejected SET n=n+1 WHERE day=?", (day,))

    def log_received(self, address: str, files: int, size: int) -> None:
        self.conn.execute("INSERT INTO received (at, address, files, bytes) VALUES (?,?,?,?)",
                          (int(time.time()), address, files, size))

    def monitor_prune(self, days: int) -> None:
        limit = int(time.time()) - days * 86400
        self.conn.execute("DELETE FROM connections WHERE at<?", (limit,))
        self.conn.execute("DELETE FROM received WHERE at<?", (limit,))
        self.conn.execute("DELETE FROM rejected WHERE day<?", (time.strftime("%Y-%m-%d", time.localtime(limit)),))

    # --- Anrufe ---------------------------------------------------------
    def log_call(self, user_id: int, ip: str) -> None:
        self.conn.execute("INSERT INTO calls (user_id, ip, at) VALUES (?,?,?)",
                          (user_id, ip, int(time.time())))
        self.conn.execute(
            "UPDATE users SET last_login=?, call_count=call_count+1 WHERE id=?",
            (int(time.time()), user_id))

    def calls_today(self, user_id: int, now: Optional[float] = None) -> int:
        """Anrufe dieses Benutzers seit Mitternacht (Ortszeit)."""
        t = time.localtime(time.time() if now is None else now)
        start = int(time.mktime(t[:3] + (0, 0, 0, 0, 0, -1)))
        return self.conn.execute("SELECT COUNT(*) FROM calls WHERE user_id=? AND at>=?", (user_id, start)).fetchone()[0]

    def recent_calls(self, limit: int = 10) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT u.handle, u.location, c.at FROM calls c "
            "JOIN users u ON u.id=c.user_id ORDER BY c.id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # --- Nachrichtenbereiche -------------------------------------------
    def areas(self, level: int, user_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT a.*,
                 (SELECT COUNT(*) FROM messages m
                    WHERE m.area_id=a.id AND m.deleted=0) AS total,
                 (SELECT COUNT(*) FROM messages m
                    WHERE m.area_id=a.id AND m.deleted=0 AND m.from_id!=:uid
                      AND m.id > COALESCE((SELECT last_id FROM msg_read r
                            WHERE r.user_id=:uid AND r.area_id=a.id), 0)
                      AND """ + _NOT_TWIT.format(m="m", uid=":uid") + """) AS unread
               FROM msg_areas a WHERE a.read_level<=:lvl AND """ + _GROUP_OK + """ ORDER BY a.sort, a.name""",
            {"uid": user_id, "lvl": level, "kind": "m"}).fetchall()
        return self._by_folder("m", self._acs_filter([dict(r) for r in rows], "acs", user_id, level), user_id, level)

    def create_area(self, tag: str, name: str, description: str = "",
                    read_level: int = 0, write_level: int = 10) -> int:
        rid = self.conn.execute(
            "INSERT INTO msg_areas (tag,name,description,read_level,write_level) "
            "VALUES (?,?,?,?,?)", (tag, name, description, read_level, write_level)).lastrowid
        self._to_end("msg_areas", rid)
        return rid

    def _to_end(self, table: str, area_id: int) -> None:
        """Gibt es Trennzeilen, gehört ein neuer Bereich ans Ende und nicht (mit Sortierung 0) über die erste."""
        if self.conn.execute("SELECT 1 FROM %s WHERE heading!='' AND folder_id IS NULL" % table).fetchone():
            self.conn.execute("UPDATE %s SET sort=(SELECT MAX(sort) FROM %s)+10 WHERE id=?" % (table, table), (area_id,))

    def area_tag_exists(self, tag: str) -> bool:
        return self.conn.execute("SELECT 1 FROM msg_areas WHERE tag=?", (tag,)).fetchone() is not None

    def message_ids(self, area_id: int, reader: Optional[int] = None) -> List[int]:
        """Mit `reader` ohne dessen ignorierte Absender."""
        sql, args = "SELECT m.id FROM messages m WHERE m.area_id=? AND m.deleted=0", [area_id]
        if reader is not None:
            sql += " AND " + _NOT_TWIT.format(m="m", uid="?")
            args.append(reader)
        return [r[0] for r in self.conn.execute(sql + " ORDER BY m.id", args)]

    def reply_ids(self, parent_id: int) -> List[int]:
        """Nummern der (nicht gelöschten) Antworten auf eine Nachricht, älteste zuerst."""
        return [r[0] for r in self.conn.execute(
            "SELECT id FROM messages WHERE reply_to=? AND deleted=0 ORDER BY id", (parent_id,))]

    MAX_DRAFTS = 5

    def save_draft(self, user_id: int, subject: str, body: str, private: bool = True,
                   draft_id: Optional[int] = None) -> int:
        """Entwurf anlegen oder (mit `draft_id`) ersetzen; über MAX_DRAFTS fällt der älteste weg."""
        values = (subject, body, int(time.time()), int(private))
        if draft_id is not None and self.conn.execute(
                "UPDATE drafts SET subject=?, body=?, saved=?, private=? WHERE id=? AND user_id=?",
                values + (draft_id, user_id)).rowcount:
            return draft_id
        new = self.conn.execute("INSERT INTO drafts (subject,body,saved,private,user_id) VALUES (?,?,?,?,?)",
                                values + (user_id,)).lastrowid
        self.conn.execute("DELETE FROM drafts WHERE user_id=? AND id NOT IN "
                          "(SELECT id FROM drafts WHERE user_id=? ORDER BY saved DESC, id DESC LIMIT ?)",
                          (user_id, user_id, self.MAX_DRAFTS))
        return new

    def drafts(self, user_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute("SELECT id, subject, body, saved, private FROM drafts WHERE user_id=? "
                                 "ORDER BY saved DESC, id DESC", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def draft(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Der neueste Entwurf."""
        found = self.drafts(user_id)
        return found[0] if found else None

    def delete_draft(self, user_id: int, draft_id: Optional[int] = None) -> None:
        sql, args = "DELETE FROM drafts WHERE user_id=?", [user_id]
        if draft_id is not None:
            sql, args = sql + " AND id=?", args + [draft_id]
        self.conn.execute(sql, args)

    def twits(self, user_id: int) -> List[str]:
        return [r[0] for r in self.conn.execute("SELECT name FROM twits WHERE user_id=? ORDER BY name", (user_id,))]

    def toggle_twit(self, user_id: int, name: str) -> bool:
        """Absender ignorieren oder wieder zulassen. True = wird jetzt ignoriert."""
        key = _fold(name)
        if self.conn.execute("DELETE FROM twits WHERE user_id=? AND name=?", (user_id, key)).rowcount:
            return False
        self.conn.execute("INSERT INTO twits (user_id,name) VALUES (?,?)", (user_id, key))
        return True

    def get_message(self, message_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS from_handle FROM messages m "
            "JOIN users u ON u.id=m.from_id WHERE m.id=? AND m.deleted=0", (message_id,)).fetchone()
        return dict(row) if row else None

    echo_subscribed = True          # von der BBS gesetzt: neue Netzbretter und neue Benutzer sind abonniert
    real_name_check = None          # von der BBS gesetzt: echotag -> braucht den echten Namen?

    def needs_real_name(self, area_id: int) -> bool:
        row = self.conn.execute("SELECT echotag FROM msg_areas WHERE id=?", (area_id,)).fetchone()
        return bool(row and row[0] and self.real_name_check and self.real_name_check(row[0]))

    def get_user_by_real_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Nur wenn genau ein Konto diesen echten Namen trägt."""
        if not name:
            return None
        rows = self.conn.execute("SELECT id FROM users WHERE real_name=? COLLATE NOCASE LIMIT 2", (name,)).fetchall()
        return self.get_user(rows[0][0]) if len(rows) == 1 else None

    def post_message(self, area_id: int, from_id: int, subject: str, body: str,
                     reply_to: Optional[int] = None, from_name: Optional[str] = None,
                     to_name: Optional[str] = None, msgid: Optional[str] = None,
                     origin: Optional[str] = None, net_status: Optional[str] = None,
                     created: Optional[int] = None) -> int:
        """Neue Nachricht. In Bereichen mit Echotag wird eine lokale Nachricht zum Export vorgemerkt.

        In Netzen mit Echtnamenpflicht steht eine lokale Nachricht unter dem echten Namen; fehlt er: RealNameMissing.
        """
        if from_name is None and self.needs_real_name(area_id):
            user = self.get_user(from_id)
            from_name = real_name_of(user)
            if not from_name:
                raise RealNameMissing("Dieses Brett verlangt den echten Namen (Vor- und Nachname).")
        if net_status is None:
            tag = self.conn.execute("SELECT echotag FROM msg_areas WHERE id=?", (area_id,)).fetchone()
            net_status = "pending" if tag and tag[0] else ""
        return self.conn.execute(
            "INSERT INTO messages (area_id,from_id,subject,body,reply_to,created,from_name,to_name,"
            "msgid,origin,net_status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (area_id, from_id, subject, body, reply_to, created or int(time.time()), from_name, to_name,
             msgid, origin, net_status)).lastrowid

    def delete_message(self, message_id: int) -> None:
        self.conn.execute("UPDATE messages SET deleted=1 WHERE id=?", (message_id,))

    def lastread(self, user_id: int, area_id: int) -> int:
        row = self.conn.execute("SELECT last_id FROM msg_read WHERE user_id=? AND area_id=?",
                                (user_id, area_id)).fetchone()
        return row[0] if row else 0

    def set_lastread(self, user_id: int, area_id: int, last_id: int) -> None:
        self.conn.execute("INSERT OR IGNORE INTO msg_read (user_id,area_id,last_id) VALUES (?,?,0)",
                          (user_id, area_id))
        self.conn.execute("UPDATE msg_read SET last_id=MAX(last_id,?) WHERE user_id=? AND area_id=?",
                          (last_id, user_id, area_id))

    def reset_lastread(self, user_id: int, area_id: int, since: Optional[int] = None) -> None:
        """Lesezeiger bewusst setzen (auch zurück): ohne `since` ist alles gelesen, sonst ist alles ab `since` neu."""
        row = None
        if since is not None:
            row = self.conn.execute("SELECT MIN(id)-1 FROM messages WHERE area_id=? AND deleted=0 AND created>=?",
                                    (area_id, since)).fetchone()
        if row is None or row[0] is None:
            row = self.conn.execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE area_id=?", (area_id,)).fetchone()
        self.conn.execute("INSERT OR IGNORE INTO msg_read (user_id,area_id,last_id) VALUES (?,?,0)", (user_id, area_id))
        self.conn.execute("UPDATE msg_read SET last_id=? WHERE user_id=? AND area_id=?", (row[0], user_id, area_id))

    def unread_total(self, user_id: int, level: int) -> int:
        off = self.newscan_off(user_id)
        return sum(a["unread"] for a in self.areas(level, user_id) if a["id"] not in off)

    def unread_summary(self, user_id: int, level: int) -> Tuple[int, int]:
        """(neue Beiträge, Zahl der Bretter damit) in den abonnierten Brettern."""
        off = self.newscan_off(user_id)
        mine = [a["unread"] for a in self.areas(level, user_id) if a["id"] not in off and a["unread"]]
        return sum(mine), len(mine)

    def set_newscan_many(self, user_id: int, area_ids: Iterable[int], on: bool) -> None:
        for aid in area_ids:
            self.set_newscan(user_id, aid, on)

    def newscan_off(self, user_id: int) -> set:
        """Bereiche, die der Benutzer von der Suche nach Neuem ausgenommen hat (neue Bereiche sind also dabei)."""
        return {r[0] for r in self.conn.execute("SELECT area_id FROM newscan_off WHERE user_id=?", (user_id,))}

    def set_newscan(self, user_id: int, area_id: int, on: bool) -> None:
        if on:
            self.conn.execute("DELETE FROM newscan_off WHERE user_id=? AND area_id=?", (user_id, area_id))
        else:
            self.conn.execute("INSERT OR IGNORE INTO newscan_off (user_id,area_id) VALUES (?,?)", (user_id, area_id))

    # --- Private Post ---------------------------------------------------
    def send_mail(self, from_id: int, to_id: int, subject: str, body: str,
                  from_name: Optional[str] = None, origin: Optional[str] = None,
                  created: Optional[int] = None) -> int:
        return self.conn.execute(
            "INSERT INTO mail (from_id,to_id,subject,body,created,from_name,origin) VALUES (?,?,?,?,?,?,?)",
            (from_id, to_id, subject, body, created or int(time.time()), from_name, origin)).lastrowid

    def inbox(self, user_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT m.id, m.subject, m.created, m.is_read, m.origin, COALESCE(m.from_name, u.handle) AS from_handle "
            "FROM mail m JOIN users u ON u.id=m.from_id "
            "WHERE m.to_id=? AND m.deleted=0 AND " + _NOT_TWIT.format(m="m", uid="m.to_id") + " ORDER BY m.id DESC",
            (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_mail(self, mail_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS from_handle FROM mail m JOIN users u ON u.id=m.from_id "
            "WHERE m.id=? AND m.to_id=? AND m.deleted=0", (mail_id, user_id)).fetchone()
        return dict(row) if row else None

    def mark_mail_read(self, mail_id: int) -> None:
        self.conn.execute("UPDATE mail SET is_read=1 WHERE id=?", (mail_id,))

    def delete_mail(self, mail_id: int, user_id: int) -> None:
        self.conn.execute("UPDATE mail SET deleted=1 WHERE id=? AND to_id=?", (mail_id, user_id))

    def sent_mail(self, user_id: int) -> List[Dict[str, Any]]:
        """Von diesem Benutzer gesendete Post (neueste zuerst) samt Empfänger und Lesestatus."""
        rows = self.conn.execute(
            "SELECT m.id, m.subject, m.created, m.is_read, m.deleted, u.handle AS to_handle "
            "FROM mail m JOIN users u ON u.id=m.to_id "
            "WHERE m.from_id=? AND m.sender_deleted=0 AND m.from_name IS NULL ORDER BY m.id DESC", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_sent_mail(self, mail_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT m.*, u.handle AS to_handle FROM mail m JOIN users u ON u.id=m.to_id "
            "WHERE m.id=? AND m.from_id=? AND m.sender_deleted=0 AND m.from_name IS NULL", (mail_id, user_id)).fetchone()
        return dict(row) if row else None

    def delete_sent_mail(self, mail_id: int, user_id: int) -> str:
        """Entfernt eine Post aus der eigenen Liste. Hat der Empfänger sie noch nicht gelesen, wird sie zurückgezogen.
        Rückgabe: "retracted", "removed" oder "" (nicht gefunden)."""
        row = self.get_sent_mail(mail_id, user_id)
        if row is None:
            return ""
        retract = not row["is_read"] and not row["deleted"]
        self.conn.execute("UPDATE mail SET sender_deleted=1, deleted=CASE WHEN ? THEN 1 ELSE deleted END WHERE id=?",
                          (1 if retract else 0, mail_id))
        return "retracted" if retract else "removed"

    def unread_mail(self, user_id: int) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM mail m WHERE m.to_id=? AND m.deleted=0 AND m.is_read=0 AND "
            + _NOT_TWIT.format(m="m", uid="m.to_id"),
            (user_id,)).fetchone()[0]

    # --- One-Liner ------------------------------------------------------
    def add_oneliner(self, user_id: int, text: str) -> None:
        self.conn.execute("INSERT INTO oneliners (user_id,text,created) VALUES (?,?,?)",
                          (user_id, text, int(time.time())))

    def recent_oneliners(self, limit: int = 12) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT o.text, o.created, u.handle FROM oneliners o JOIN users u ON u.id=o.user_id "
            "ORDER BY o.id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    # --- Dateibereiche ---------------------------------------------------
    _FILE_SELECT = (
        "SELECT f.*, u.handle AS uploader, a.name AS area_name, a.tag AS area_tag, a.download_level, a.download_acs, a.free_dl "
        "FROM files f JOIN users u ON u.id=f.uploader_id "
        "JOIN file_areas a ON a.id=f.area_id ")

    def file_areas(self, level: int, user_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT a.*,
                 (SELECT COUNT(*) FROM files f WHERE f.area_id=a.id AND f.status='ok') AS total,
                 (SELECT COUNT(*) FROM files f WHERE f.area_id=a.id AND f.status='ok'
                    AND f.id > COALESCE((SELECT last_id FROM file_scan s WHERE s.user_id=:uid), 0)) AS new
               FROM file_areas a WHERE a.read_level<=:lvl AND """ + _GROUP_OK + """ ORDER BY a.sort, a.name""",
            {"uid": user_id, "lvl": level, "kind": "f"}).fetchall()
        return self._by_folder("f", self._acs_filter([dict(r) for r in rows], "acs", user_id, level), user_id, level)

    def create_file_area(self, tag: str, name: str, description: str = "",
                         read_level: int = 0, download_level: int = 10,
                         upload_level: int = 10) -> int:
        rid = self.conn.execute(
            "INSERT INTO file_areas (tag,name,description,read_level,download_level,upload_level) "
            "VALUES (?,?,?,?,?,?)",
            (tag, name, description, read_level, download_level, upload_level)).lastrowid
        self._to_end("file_areas", rid)
        return rid

    def file_area_by_tag(self, tag: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM file_areas WHERE tag=?", (tag,)).fetchone()
        return dict(row) if row else None

    def file_area_tag_exists(self, tag: str) -> bool:
        return self.conn.execute("SELECT 1 FROM file_areas WHERE tag=?", (tag,)).fetchone() is not None

    def list_files(self, area_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            self._FILE_SELECT + "WHERE f.area_id=? AND f.status='ok' ORDER BY f.id", (area_id,))
        return [dict(r) for r in rows]

    def get_file(self, file_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(self._FILE_SELECT + "WHERE f.id=?", (file_id,)).fetchone()
        return dict(row) if row else None

    def add_file(self, area_id: int, name: str, description: str, size: int, sha256: str,
                 uploader_id: int, status: str = "ok") -> int:
        return self.conn.execute(
            "INSERT INTO files (area_id,name,description,size,sha256,uploader_id,uploaded,status) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (area_id, name, description, size, sha256, uploader_id, int(time.time()), status)).lastrowid

    def find_file_by_hash(self, sha256: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM files WHERE sha256=? LIMIT 1", (sha256,)).fetchone()
        return dict(row) if row else None

    def set_file_status(self, file_id: int, status: str) -> None:
        self.conn.execute("UPDATE files SET status=? WHERE id=?", (status, file_id))

    def update_file(self, file_id: int, **fields: Any) -> None:
        """Name, Beschreibung oder Bereich einer Datei ändern."""
        bad = set(fields) - {"name", "description", "area_id"}
        if bad or not fields:
            raise ValueError("ungültige Felder")
        self.conn.execute("UPDATE files SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                          list(fields.values()) + [file_id])

    def set_stored(self, file_id: int, stored: str) -> None:
        self.conn.execute("UPDATE files SET stored=? WHERE id=?", (stored, file_id))

    def set_file_state(self, file_id: int, offline: bool, size: int) -> None:
        self.conn.execute("UPDATE files SET offline=?, size=? WHERE id=?", (int(offline), size, file_id))

    def files_for_storage(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT id, area_id, name, stored, size, offline FROM files ORDER BY id")]

    def delete_file(self, file_id: int) -> None:
        self.conn.execute("DELETE FROM files WHERE id=?", (file_id,))

    def count_download(self, file_id: int) -> None:
        self.conn.execute("UPDATE files SET downloads=downloads+1 WHERE id=?", (file_id,))

    def pending_files(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(self._FILE_SELECT + "WHERE f.status='pending' ORDER BY f.id")
        return [dict(r) for r in rows]

    def visible_file(self, file_id: int, level: int, user_id: int) -> Optional[Dict[str, Any]]:
        """Eine freigegebene Datei, wenn der Benutzer ihren Bereich sehen darf (Stufe, Gruppen, Ausdruck, Ordner), sonst None."""
        rows = self.conn.execute(
            self._FILE_SELECT + "WHERE f.id=:fid AND f.status='ok' AND a.read_level<=:lvl AND " + _GROUP_OK,
            {"fid": file_id, "lvl": level, "uid": user_id, "kind": "f"})
        found = self._only_visible_files([dict(r) for r in rows], user_id, level)
        return found[0] if found else None

    def top_posters(self, area_ids: List[int], limit: int = 10) -> List[Tuple[str, int]]:
        """Fleißigste Schreiber in den angegebenen Bereichen (nur hiesige Konten)."""
        if not area_ids:
            return []
        rows = self.conn.execute(
            "SELECT u.handle, COUNT(*) AS n FROM messages m JOIN users u ON u.id=m.from_id "
            "WHERE m.deleted=0 AND m.from_name IS NULL AND u.system=0 AND u.pw_hash!='!' AND m.area_id IN (%s) "
            "GROUP BY u.id ORDER BY n DESC, u.handle LIMIT ?" % ",".join("?" * len(area_ids)), (*area_ids, limit))
        return [(r[0], r[1]) for r in rows]

    def master_files(self, level: int, user_id: int, limit: int = 2000) -> List[Dict[str, Any]]:
        """Alle Dateien aus allen sichtbaren Bereichen (neueste zuerst, höchstens `limit`)."""
        rows = self.conn.execute(
            self._FILE_SELECT + "WHERE f.status='ok' AND a.read_level<=:lvl AND " + _GROUP_OK + " ORDER BY f.id DESC LIMIT :lim",
            {"lvl": level, "uid": user_id, "kind": "f", "lim": limit})
        return self._only_visible_files([dict(r) for r in rows], user_id, level)

    def search_files(self, text: str, level: int, user_id: int = 0) -> List[Dict[str, Any]]:
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = self.conn.execute(
            self._FILE_SELECT + "WHERE f.status='ok' AND a.read_level<=:lvl AND " + _GROUP_OK + " AND "
            "(f.name LIKE :like ESCAPE '\\' OR f.description LIKE :like ESCAPE '\\') ORDER BY f.id DESC LIMIT 200",
            {"lvl": level, "uid": user_id, "kind": "f", "like": like})
        return self._only_visible_files([dict(r) for r in rows], user_id, level)

    def _scan_pointer(self, user_id: int) -> int:
        row = self.conn.execute("SELECT last_id FROM file_scan WHERE user_id=?", (user_id,)).fetchone()
        return row[0] if row else 0

    def new_files(self, user_id: int, level: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            self._FILE_SELECT + "WHERE f.status='ok' AND a.read_level<=:lvl AND " + _GROUP_OK +
            " AND f.id>:ptr ORDER BY f.id",
            {"lvl": level, "uid": user_id, "kind": "f", "ptr": self._scan_pointer(user_id)})
        return self._only_visible_files([dict(r) for r in rows], user_id, level)

    def mark_files_seen(self, user_id: int) -> None:
        top = self.conn.execute("SELECT COALESCE(MAX(id),0) FROM files").fetchone()[0]
        self.conn.execute("INSERT OR IGNORE INTO file_scan (user_id,last_id) VALUES (?,0)", (user_id,))
        self.conn.execute("UPDATE file_scan SET last_id=MAX(last_id,?) WHERE user_id=?", (top, user_id))

    def unread_files(self, user_id: int, level: int) -> int:
        return len(self.new_files(user_id, level))

    # --- Nutzung / Limits ----------------------------------------------------
    def usage(self, user_id: int, day: str) -> Dict[str, int]:
        row = self.conn.execute("SELECT seconds, dl_bytes, msgs FROM usage WHERE user_id=? AND day=?",
                                (user_id, day)).fetchone()
        return dict(row) if row else {"seconds": 0, "dl_bytes": 0, "msgs": 0}

    def add_usage(self, user_id: int, day: str, seconds: int = 0, dl_bytes: int = 0,
                  msgs: int = 0) -> None:
        self.conn.execute("INSERT OR IGNORE INTO usage (user_id,day) VALUES (?,?)", (user_id, day))
        self.conn.execute(
            "UPDATE usage SET seconds=seconds+?, dl_bytes=dl_bytes+?, msgs=msgs+? "
            "WHERE user_id=? AND day=?", (seconds, dl_bytes, msgs, user_id, day))

    # --- Zugriffs-Ausdrücke (ACS) ------------------------------------------------
    def acs_context(self, user_id: int) -> Optional[acs.Ctx]:
        user = self.get_user(user_id)
        if user is None:
            return None
        return acs.Ctx.for_user(user, [g["name"] for g in self.user_groups(user_id)])

    def acs_ok(self, expr: str, user_id: int, level: Optional[int] = None) -> bool:
        """Erfüllt der Benutzer diesen Ausdruck? Leer = ja; unbekannter Benutzer (z. B. anonymes NNTP) = nur wenn leer."""
        if not expr or not expr.strip():
            return True
        ctx = self.acs_context(user_id)
        if ctx is None:
            return False
        if level is not None:
            ctx.level = level
        return acs.check(expr, ctx)

    def _acs_filter(self, rows: List[Dict[str, Any]], column: str, user_id: int, level: int) -> List[Dict[str, Any]]:
        if not any(r.get(column) for r in rows):
            return rows
        ctx = self.acs_context(user_id) or acs.Ctx()
        ctx.level = level
        return [r for r in rows if acs.check(r.get(column, ""), ctx)]

    def public_files_since(self, since: int, level: int) -> List[Dict[str, Any]]:
        """Freigegebene Dateien ab `since`, die jemand mit dieser Stufe ohne Gruppen sehen darf, die neuesten zuerst."""
        rows = self.conn.execute(
            "SELECT f.id,f.area_id,f.name,f.description,f.size,f.uploaded,a.tag AS area_tag,a.name AS area_name "
            "FROM files f JOIN file_areas a ON a.id=f.area_id WHERE f.status='ok' AND f.uploaded>:since AND a.read_level<=:lvl "
            "AND " + _GROUP_OK + " ORDER BY f.uploaded DESC, f.id DESC",
            {"since": since, "lvl": level, "uid": 0, "kind": "f"})
        return self._only_visible_files([dict(r) for r in rows], 0, level)

    def _only_visible_files(self, rows: List[Dict[str, Any]], user_id: int, level: int) -> List[Dict[str, Any]]:
        areas = self.conn.execute("SELECT id, acs, folder_id FROM file_areas WHERE acs!='' OR folder_id IS NOT NULL").fetchall()
        if not areas:
            return rows
        ctx = self.acs_context(user_id) or acs.Ctx()
        ctx.level = level
        hidden_folders = self.hidden_folders("f", user_id, level)
        hidden = {a["id"] for a in areas if (a["acs"] and not acs.check(a["acs"], ctx)) or a["folder_id"] in hidden_folders}
        return [r for r in rows if r["area_id"] not in hidden]

    # --- Ordner ----------------------------------------------------------------------
    def _by_folder(self, kind: str, rows: List[Dict[str, Any]], user_id: int, level: int) -> List[Dict[str, Any]]:
        """Bereiche in Ordnern, die der Benutzer nicht sehen darf (er selbst oder ein übergeordneter), ausblenden."""
        if level >= 200 or not any(r.get("folder_id") is not None for r in rows):
            return rows
        hidden = self.hidden_folders(kind, user_id, level)
        return [r for r in rows if r.get("folder_id") not in hidden]

    def hidden_folders(self, kind: str, user_id: int, level: int) -> set:
        """Nummern der Ordner, die dieser Benutzer nicht sehen darf. Ein Ordner ist nur sichtbar, wenn er selbst und alle
        übergeordneten Ordner Stufe, Gruppen und Ausdruck erfüllen. Sysops (200+) sehen alles."""
        rows = {r["id"]: dict(r) for r in self.conn.execute("SELECT * FROM folders WHERE kind=?", (kind,))}
        if not rows or level >= 200:
            return set()
        gids = {g["id"] for g in self.user_groups(user_id)} if user_id else set()
        need: Dict[int, set] = {}
        for r in self.conn.execute("SELECT area_id, group_id FROM area_groups WHERE kind=?", ("d" + kind,)):
            need.setdefault(r["area_id"], set()).add(r["group_id"])
        ctx = None
        memo: Dict[int, bool] = {}

        def visible(fid: Optional[int]) -> bool:
            nonlocal ctx
            if fid is None or fid not in rows:
                return True                                   # Wurzel (oder verwaister Verweis)
            if fid in memo:
                return memo[fid]
            memo[fid] = False                                 # Schutz vor Zyklen
            f = rows[fid]
            ok = f["read_level"] <= level and (not need.get(fid) or bool(need[fid] & gids))
            if ok and f["acs"]:
                if ctx is None:
                    ctx = self.acs_context(user_id) or acs.Ctx()
                    ctx.level = level
                ok = acs.check(f["acs"], ctx)
            memo[fid] = ok and visible(f["parent_id"])
            return memo[fid]

        return {fid for fid in rows if not visible(fid)}

    def list_folders(self, kind: str) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT f.*, (SELECT COUNT(*) FROM folders c WHERE c.kind=f.kind AND c.parent_id=f.id) AS subfolders, "
            "(SELECT COUNT(*) FROM %s a WHERE a.folder_id=f.id) AS areas "
            "FROM folders f WHERE f.kind=? ORDER BY f.sort, f.name, f.id" % self._AREA[kind][0], (kind,))
        return [dict(r) for r in rows]

    def create_folder(self, kind: str, parent_id: Optional[int], name: str, description: str = "") -> int:
        return self.conn.execute(
            "INSERT INTO folders (kind, parent_id, name, description, sort) VALUES (?,?,?,?,"
            "COALESCE((SELECT MAX(sort)+10 FROM folders WHERE kind=? AND parent_id IS ?), 10))",
            (kind, parent_id, name, description, kind, parent_id)).lastrowid

    def update_folder(self, folder_id: int, **fields: Any) -> None:
        if not fields or set(fields) - {"name", "description", "read_level", "acs"}:
            raise ValueError("ungültige Felder")
        self.conn.execute("UPDATE folders SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                          list(fields.values()) + [folder_id])

    def folder_groups(self, folder_id: int, kind: str) -> List[Dict[str, Any]]:
        return self.area_groups("d" + kind, folder_id)

    def set_folder_groups(self, folder_id: int, kind: str, group_ids: List[int]) -> None:
        self.set_area_groups("d" + kind, folder_id, group_ids)

    def folder_descendants(self, kind: str, folder_id: int) -> set:
        children: Dict[Optional[int], List[int]] = {}
        for r in self.conn.execute("SELECT id, parent_id FROM folders WHERE kind=?", (kind,)):
            children.setdefault(r["parent_id"], []).append(r["id"])
        out, todo = set(), [folder_id]
        while todo:
            for c in children.get(todo.pop(), []):
                if c not in out:
                    out.add(c)
                    todo.append(c)
        return out

    def move_folder(self, kind: str, folder_id: int, parent_id: Optional[int]) -> None:
        if parent_id is not None:
            if parent_id == folder_id or parent_id in self.folder_descendants(kind, folder_id):
                raise ValueError("Ein Ordner kann nicht in sich selbst verschoben werden.")
            if not self.conn.execute("SELECT 1 FROM folders WHERE id=? AND kind=?", (parent_id, kind)).fetchone():
                raise ValueError("Zielordner nicht gefunden")
        self.conn.execute(
            "UPDATE folders SET parent_id=?, sort=COALESCE((SELECT MAX(sort)+10 FROM folders WHERE kind=? AND parent_id IS ?), 10) "
            "WHERE id=? AND kind=?", (parent_id, kind, parent_id, folder_id, kind))

    def move_area(self, kind: str, area_id: int, folder_id: Optional[int]) -> None:
        table = self._AREA[kind][0]
        if folder_id is not None and not self.conn.execute(
                "SELECT 1 FROM folders WHERE id=? AND kind=?", (folder_id, kind)).fetchone():
            raise ValueError("Zielordner nicht gefunden")
        self.conn.execute(
            "UPDATE %s SET folder_id=?, sort=COALESCE((SELECT MAX(sort)+10 FROM %s WHERE folder_id IS ?), 10) WHERE id=?"
            % (table, table), (folder_id, folder_id, area_id))

    def folder_is_alphabetical(self, kind: str, folder_id: Optional[int]) -> bool:
        """Stehen die Bereiche des Ordners (None = ohne Ordner) schon in der Reihenfolge ihrer Namen (ohne Rücksicht auf Groß/Klein)?"""
        rows = self.conn.execute("SELECT name FROM %s WHERE folder_id IS ? ORDER BY sort, id" % self._AREA[kind][0], (folder_id,)).fetchall()
        names = [str(r[0]).casefold() for r in rows]
        return names == sorted(names)

    def sort_folder_by_name(self, kind: str, folder_id: Optional[int]) -> None:
        """Die Bereiche eines Ordners alphabetisch ordnen: Sortierwerte 10, 20, 30 … nach dem Namen."""
        table = self._AREA[kind][0]
        rows = self.conn.execute("SELECT id, name FROM %s WHERE folder_id IS ?" % table, (folder_id,)).fetchall()
        for n, row in enumerate(sorted(rows, key=lambda r: (str(r[1]).casefold(), r[0])), 1):
            self.conn.execute("UPDATE %s SET sort=? WHERE id=?" % table, (n * 10, row[0]))

    def delete_folder(self, kind: str, folder_id: int) -> bool:
        """Löscht nur leere Ordner (ohne Unterordner und Bereiche). True = gelöscht."""
        if self.conn.execute("SELECT 1 FROM folders WHERE kind=? AND parent_id=?", (kind, folder_id)).fetchone():
            return False
        if self.conn.execute("SELECT 1 FROM %s WHERE folder_id=?" % self._AREA[kind][0], (folder_id,)).fetchone():
            return False
        self.conn.execute("DELETE FROM area_groups WHERE kind=? AND area_id=?", ("d" + kind, folder_id))
        self.conn.execute("DELETE FROM folders WHERE id=? AND kind=?", (folder_id, kind))
        return True

    def reorder(self, kind: str, what: str, item_id: int, delta: int) -> bool:
        """Einen Ordner ('folder') oder Bereich ('area') unter seinen Geschwistern um eine Stelle verschieben
        (delta -1 = nach oben, +1 = nach unten). Nummeriert die Geschwister dabei sauber durch. False = ging nicht."""
        if what == "folder":
            table, where = "folders", "kind=:k AND parent_id IS :p"
            row = self.conn.execute("SELECT parent_id AS p FROM folders WHERE id=? AND kind=?", (item_id, kind)).fetchone()
            params = {"k": kind, "p": row["p"] if row else None}
        else:
            table, where = self._AREA[kind][0], "folder_id IS :p"
            row = self.conn.execute("SELECT folder_id AS p FROM %s WHERE id=?" % table, (item_id,)).fetchone()
            params = {"p": row["p"] if row else None}
        if row is None:
            return False
        ids = [r["id"] for r in self.conn.execute(
            "SELECT id FROM %s WHERE %s ORDER BY sort, name, id" % (table, where), params)]
        i = ids.index(item_id)
        j = i + (1 if delta > 0 else -1)
        if not 0 <= j < len(ids):
            return False
        ids[i], ids[j] = ids[j], ids[i]
        for n, rid in enumerate(ids, 1):
            self.conn.execute("UPDATE %s SET sort=? WHERE id=?" % table, (n * 10, rid))
        return True

    # --- Gruppen ---------------------------------------------------------------
    _GROUP_FIELDS = {"name", "description", "ratio_factor", "ratio_free", "extra_minutes", "extra_dl_mb"}

    def create_group(self, name: str, description: str = "") -> int:
        return self.conn.execute("INSERT INTO bbs_groups (name, description) VALUES (?,?)", (name, description)).lastrowid

    def get_group(self, group_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM bbs_groups WHERE id=?", (group_id,)).fetchone()
        return dict(row) if row else None

    def group_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM bbs_groups WHERE name=?", (name,)).fetchone()
        return dict(row) if row else None

    def join_groups(self, user_id: int, names) -> None:
        """Den Benutzer in die genannten Gruppen aufnehmen; unbekannte Namen werden übergangen."""
        wanted = {str(n).lower() for n in names}
        for group in self.list_groups():
            if group["name"].lower() in wanted:
                self.add_to_group(user_id, group["id"])

    def add_points(self, user_id: int, amount: int, day: str, daily_max: int = 0, once: str = "") -> int:
        """Punkte gutschreiben, begrenzt durch `daily_max` (0 = unbegrenzt); `once` zählt nur einmal am Tag."""
        u = self.get_user(user_id)
        if not u:
            return 0
        today = u["points_today"] if u["points_day"] == day else 0
        marks = u["points_marks"].split(",") if u["points_day"] == day and u["points_marks"] else []
        if once and once in marks:
            return 0
        if daily_max:
            amount = max(0, min(amount, daily_max - today))
        if once:
            marks.append(once)
        self.conn.execute("UPDATE users SET points=points+?, points_day=?, points_today=?, points_marks=? WHERE id=?",
                          (amount, day, today + amount, ",".join(marks), user_id))
        return amount

    def info_seen(self, user_id: int) -> Dict[int, tuple]:
        return {r["text_id"]: (r["stamp"], r["day"]) for r in
                self.conn.execute("SELECT * FROM info_seen WHERE user_id=?", (user_id,))}

    def mark_info(self, user_id: int, text_id: int, stamp: str, day: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO info_seen (user_id,text_id,stamp,day) VALUES (?,?,?,?)",
                          (user_id, text_id, stamp, day))

    def add_application(self, user_id: int, network: str, bbs_name: str, location: str, host: str, note: str) -> int:
        return self.conn.execute("INSERT INTO net_applications (user_id,network,bbs_name,location,host,note,created) "
                                 "VALUES (?,?,?,?,?,?,?)", (user_id, network, bbs_name, location, host, note,
                                                            int(time.time()))).lastrowid

    def application_of(self, user_id: int, network: str, status: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM net_applications WHERE user_id=? AND network=? AND status=?",
                                (user_id, network, status)).fetchone()
        return dict(row) if row else None

    def applications(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(
            "SELECT a.*, u.handle, u.real_name FROM net_applications a LEFT JOIN users u ON u.id=a.user_id "
            "ORDER BY a.status='open' DESC, a.id DESC LIMIT 200")]

    def set_application(self, app_id: int, status: str, address: str = "") -> None:
        self.conn.execute("UPDATE net_applications SET status=?, address=? WHERE id=?", (status, address, app_id))

    def list_groups(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT g.*, (SELECT COUNT(*) FROM user_groups ug WHERE ug.group_id=g.id) AS members "
            "FROM bbs_groups g ORDER BY g.name")
        return [dict(r) for r in rows]

    def update_group(self, group_id: int, **fields: Any) -> None:
        if not fields or set(fields) - self._GROUP_FIELDS:
            raise ValueError("ungültige Felder")
        self.conn.execute("UPDATE bbs_groups SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                          list(fields.values()) + [group_id])

    def delete_group(self, group_id: int) -> None:
        for sql in ("DELETE FROM user_groups WHERE group_id=?", "DELETE FROM area_groups WHERE group_id=?",
                    "DELETE FROM bbs_groups WHERE id=?"):
            self.conn.execute(sql, (group_id,))

    def user_groups(self, user_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT g.* FROM bbs_groups g JOIN user_groups ug ON ug.group_id=g.id WHERE ug.user_id=? ORDER BY g.name",
            (user_id,))
        return [dict(r) for r in rows]

    def group_members(self, group_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT u.id, u.handle FROM users u JOIN user_groups ug ON ug.user_id=u.id "
            "WHERE ug.group_id=? AND u.system=0 ORDER BY u.handle", (group_id,))
        return [dict(r) for r in rows]

    def add_to_group(self, user_id: int, group_id: int) -> None:
        self.conn.execute("INSERT OR IGNORE INTO user_groups (user_id, group_id) VALUES (?,?)", (user_id, group_id))

    def remove_from_group(self, user_id: int, group_id: int) -> None:
        self.conn.execute("DELETE FROM user_groups WHERE user_id=? AND group_id=?", (user_id, group_id))

    def area_groups(self, kind: str, area_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT g.* FROM bbs_groups g JOIN area_groups ag ON ag.group_id=g.id "
            "WHERE ag.kind=? AND ag.area_id=? ORDER BY g.name", (kind, area_id))
        return [dict(r) for r in rows]

    def set_area_groups(self, kind: str, area_id: int, group_ids: List[int]) -> None:
        self.conn.execute("DELETE FROM area_groups WHERE kind=? AND area_id=?", (kind, area_id))
        for gid in dict.fromkeys(group_ids):
            self.conn.execute("INSERT INTO area_groups (kind, area_id, group_id) VALUES (?,?,?)", (kind, area_id, gid))

    # --- Ratios / Guthaben -------------------------------------------------------
    def record_upload(self, user_id: int, size: int, credit: int) -> None:
        self.conn.execute("UPDATE users SET up_bytes=up_bytes+?, up_files=up_files+1, credits=credits+? WHERE id=?",
                          (size, credit, user_id))

    def record_download(self, user_id: int, size: int, files: int, charge: int) -> None:
        self.conn.execute("UPDATE users SET dl_total=dl_total+?, dl_files=dl_files+?, credits=credits-? WHERE id=?",
                          (size, files, charge, user_id))

    def add_credits(self, user_id: int, delta: int) -> None:
        self.conn.execute("UPDATE users SET credits=credits+? WHERE id=?", (delta, user_id))

    # --- Verwaltung ----------------------------------------------------------
    MAX_VERIFY_TRIES = 5

    @staticmethod
    def _verify_digest(user_id: int, code: str) -> str:
        return hashlib.sha256(("verify:%d:%s" % (user_id, code)).encode("utf-8")).hexdigest()

    def set_verify_code(self, user_id: int, code: str, expires: int) -> None:
        """Neuen Bestätigungscode speichern (nur als Hash). Ersetzt einen früheren und setzt den Fehlversuchszähler zurück."""
        self.conn.execute("UPDATE users SET verify_hash=?, verify_expires=?, verify_tries=0 WHERE id=?",
                          (self._verify_digest(user_id, code), expires, user_id))

    def clear_verify_code(self, user_id: int) -> None:
        self.conn.execute("UPDATE users SET verify_hash='', verify_expires=0, verify_tries=0 WHERE id=?", (user_id,))

    def check_verify_code(self, user_id: int, code: str, now: Optional[int] = None) -> str:
        """Liefert `ok` (und markiert die Adresse als bestätigt), `bad`, `expired`, `locked` oder `none`."""
        now = int(time.time()) if now is None else now
        row = self.conn.execute("SELECT verify_hash, verify_expires, verify_tries FROM users WHERE id=?", (user_id,)).fetchone()
        if not row or not row["verify_hash"]:
            return "none"
        if row["verify_tries"] >= self.MAX_VERIFY_TRIES:
            return "locked"
        if row["verify_expires"] < now:
            self.clear_verify_code(user_id)
            return "expired"
        if hmac.compare_digest(row["verify_hash"], self._verify_digest(user_id, (code or "").strip())):
            self.conn.execute("UPDATE users SET email_verified=1, verify_hash='', verify_expires=0, verify_tries=0 WHERE id=?",
                              (user_id,))
            return "ok"
        tries = row["verify_tries"] + 1
        if tries >= self.MAX_VERIFY_TRIES:
            self.clear_verify_code(user_id)               # zu viele Fehlversuche: Code verfällt, ein neuer ist nötig
            return "locked"
        self.conn.execute("UPDATE users SET verify_tries=? WHERE id=?", (tries, user_id))
        return "bad"

    def anonymize_user(self, user_id: int) -> None:
        """'Löschen': Konto sperren und alle persönlichen Daten entfernen; Beiträge bleiben erhalten."""
        self.conn.execute("DELETE FROM net_applications WHERE user_id=?", (user_id,))
        self.conn.execute("DELETE FROM info_seen WHERE user_id=?", (user_id,))
        self.conn.execute(
            "UPDATE users SET handle='deleted_'||id, pw_hash='!', real_name='', email='', "
            "location='', address='', phone='', answers='', birthdate='', gender='', note='', signature='', invisible=0, "
            "zipcode='', mobile='', user_note='', points=0, points_today=0, points_marks='', "
            "email_verified=0, verify_hash='', verify_expires=0, verify_tries=0, locked=1, level=0 WHERE id=?", (user_id,))
        self.conn.execute("DELETE FROM user_groups WHERE user_id=?", (user_id,))
        self.conn.execute("DELETE FROM drafts WHERE user_id=?", (user_id,))

    _AREA = {"m": ("msg_areas", "messages", {"name", "description", "read_level", "write_level", "acs", "post_acs",
                                             "max_messages", "max_age_days"}),
             "f": ("file_areas", "files", {"name", "description", "read_level",
                                           "download_level", "upload_level", "free_dl", "acs", "download_acs",
                                           "upload_acs", "path"})}

    def area_headings(self, kind: str) -> Dict[int, str]:
        """Bereich -> Trennzeile, unter der er steht ('' = keine), in der Reihenfolge je Ordner. Auch für Bereiche,
        deren erster Nachbar für den Anrufer unsichtbar ist."""
        out: Dict[int, str] = {}
        current: Dict[Any, str] = {}
        for r in self.conn.execute("SELECT id, folder_id, heading FROM %s ORDER BY sort, name" % self._AREA[kind][0]):
            if r["heading"]:
                current[r["folder_id"]] = r["heading"]
            out[r["id"]] = current.get(r["folder_id"], "")
        return out

    def arrange(self, kind: str, layout: List[Tuple[Optional[int], List[Any]]]) -> int:
        """Reihenfolge, Ordner und Trennzeilen der Bereiche setzen: je Ordner eine Liste aus Nummern (Bereich) und
        Texten (Trennzeile vor dem nächsten Bereich). Nicht genannte Bereiche bleiben, wie sie sind."""
        table = self._AREA[kind][0]
        known = {r["id"] for r in self.conn.execute("SELECT id FROM %s" % table)}
        folders = {f["id"] for f in self.list_folders(kind)}
        seen: set = set()
        rows = []
        for folder, items in layout:
            if folder is not None and folder not in folders:
                raise ValueError("Diesen Ordner gibt es nicht mehr.")
            heading, n = "", 0
            for item in items:
                if isinstance(item, str):
                    heading = item.strip()
                    continue
                if item not in known or item in seen:
                    raise ValueError("Die Liste ist nicht mehr aktuell; bitte neu laden.")
                seen.add(item)
                n += 10
                rows.append((folder, n, heading, item))
                heading = ""
        self.conn.execute("SAVEPOINT arrange")
        for row in rows:
            self.conn.execute("UPDATE %s SET folder_id=?, sort=?, heading=? WHERE id=?" % table, row)
        self.conn.execute("RELEASE arrange")
        return len(rows)

    def folder_headings(self, kind: str) -> Dict[int, str]:
        """Ordner -> Trennzeile, unter der er steht ('' = keine), je übergeordnetem Ordner in dessen Reihenfolge."""
        out: Dict[int, str] = {}
        current: Dict[Any, str] = {}
        for f in self.list_folders(kind):
            if f["heading"]:
                current[f["parent_id"]] = f["heading"]
            out[f["id"]] = current.get(f["parent_id"], "")
        return out

    def arrange_folders(self, kind: str, items: List[Any]) -> int:
        """Reihenfolge und Trennzeilen der obersten Ordner: Nummern (Ordner) und Texte (Trennzeile vor dem nächsten)."""
        known = {f["id"] for f in self.list_folders(kind) if f["parent_id"] is None}
        heading, n, rows, seen = "", 0, [], set()
        for item in items:
            if isinstance(item, str):
                heading = item.strip()
                continue
            if item not in known or item in seen:
                raise ValueError("Die Liste ist nicht mehr aktuell; bitte neu laden.")
            seen.add(item)
            n += 10
            rows.append((n, heading, item))
            heading = ""
        self.conn.execute("SAVEPOINT arrange_folders")
        for row in rows:
            self.conn.execute("UPDATE folders SET sort=?, heading=? WHERE id=?", row)
        self.conn.execute("RELEASE arrange_folders")
        return len(rows)

    def all_areas(self, kind: str) -> List[Dict[str, Any]]:
        table, content, _ = self._AREA[kind]
        rows = self.conn.execute(
            "SELECT a.*, (SELECT COUNT(*) FROM %s c WHERE c.area_id=a.id) AS items "
            "FROM %s a ORDER BY a.sort, a.name" % (content, table))
        return [dict(r) for r in rows]

    def update_area(self, kind: str, area_id: int, **fields: Any) -> None:
        table, _, allowed = self._AREA[kind]
        if not fields or set(fields) - allowed:
            raise ValueError("ungültige Felder")
        self.conn.execute("UPDATE %s SET %s WHERE id=?" % (table, ",".join("%s=?" % k for k in fields)),
                          list(fields.values()) + [area_id])

    def delete_area(self, kind: str, area_id: int) -> bool:
        """Löscht nur leere Bereiche. True = gelöscht."""
        table, content, _ = self._AREA[kind]
        n = self.conn.execute("SELECT COUNT(*) FROM %s WHERE area_id=?" % content, (area_id,)).fetchone()[0]
        if n:
            return False
        if kind == "m":
            self.conn.execute("DELETE FROM msg_read WHERE area_id=?", (area_id,))
        self.conn.execute("DELETE FROM area_groups WHERE kind=? AND area_id=?", (kind, area_id))
        self.conn.execute("DELETE FROM %s WHERE id=?" % table, (area_id,))
        return True

    # --- Voting Booth ----------------------------------------------------------
    def create_poll(self, question: str, options: List[str], min_level: int = 0) -> int:
        """Umfrage mit 2 bis 10 Antworten anlegen."""
        if not 2 <= len(options) <= 10:
            raise ValueError("options")
        with self.conn:
            cur = self.conn.execute("INSERT INTO polls (question,min_level,created) VALUES (?,?,?)",
                                    (question, min_level, int(time.time())))
            for n, text in enumerate(options):
                self.conn.execute("INSERT INTO poll_options (poll_id,text,sort) VALUES (?,?,?)", (cur.lastrowid, text, n))
        return cur.lastrowid

    def list_polls(self, level: int, user_id: int) -> List[Dict[str, Any]]:
        """Sichtbare Umfragen (offene zuerst, neueste vorn); `voted`: hat der Benutzer schon abgestimmt?"""
        rows = self.conn.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM poll_votes v WHERE v.poll_id=p.id) AS votes, "
            "(SELECT COUNT(*) FROM poll_votes v WHERE v.poll_id=p.id AND v.user_id=?) AS voted "
            "FROM polls p WHERE p.min_level<=? OR ?>=200 ORDER BY p.closed, p.id DESC LIMIT 200",
            (user_id, level, level))
        return [dict(r) for r in rows]

    def get_poll(self, poll_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM polls WHERE id=?", (poll_id,)).fetchone()
        return dict(row) if row else None

    def required_polls(self, level: int, user_id: int) -> List[Dict[str, Any]]:
        """Offene Pflicht-Umfragen, bei denen der Benutzer noch nicht abgestimmt hat."""
        return [p for p in reversed(self.list_polls(level, user_id)) if p["required"] and not p["closed"] and not p["voted"]]

    def set_poll_required(self, poll_id: int, required: bool) -> None:
        self.conn.execute("UPDATE polls SET required=? WHERE id=?", (int(required), poll_id))

    def poll_options(self, poll_id: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT o.id, o.text, (SELECT COUNT(*) FROM poll_votes v WHERE v.option_id=o.id) AS votes "
            "FROM poll_options o WHERE o.poll_id=? ORDER BY o.sort, o.id", (poll_id,))
        return [dict(r) for r in rows]

    def poll_vote(self, poll_id: int, user_id: int, option_id: int, level: int) -> str:
        """Stimme abgeben. Gibt "ok", "closed", "level", "voted", "gone" oder "option" zurück. Eine Stimme pro Benutzer."""
        with self.conn:
            poll = self.get_poll(poll_id)
            if not poll:
                return "gone"
            if poll["closed"]:
                return "closed"
            if level < poll["min_level"] and level < 200:
                return "level"
            if not self.conn.execute("SELECT 1 FROM poll_options WHERE id=? AND poll_id=?", (option_id, poll_id)).fetchone():
                return "option"
            try:
                self.conn.execute("INSERT INTO poll_votes (poll_id,user_id,option_id,created) VALUES (?,?,?,?)",
                                  (poll_id, user_id, option_id, int(time.time())))
            except sqlite3.IntegrityError:
                return "voted"
        return "ok"

    def poll_voted(self, poll_id: int, user_id: int) -> Optional[int]:
        row = self.conn.execute("SELECT option_id FROM poll_votes WHERE poll_id=? AND user_id=?", (poll_id, user_id)).fetchone()
        return row[0] if row else None

    def set_poll_closed(self, poll_id: int, closed: bool) -> None:
        self.conn.execute("UPDATE polls SET closed=? WHERE id=?", (1 if closed else 0, poll_id))

    def delete_poll(self, poll_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM poll_votes WHERE poll_id=?", (poll_id,))
            self.conn.execute("DELETE FROM poll_options WHERE poll_id=?", (poll_id,))
            self.conn.execute("DELETE FROM polls WHERE id=?", (poll_id,))

    def unvoted_polls(self, level: int, user_id: int) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM polls p WHERE p.closed=0 AND (p.min_level<=? OR ?>=200) AND NOT EXISTS "
            "(SELECT 1 FROM poll_votes v WHERE v.poll_id=p.id AND v.user_id=?)", (level, level, user_id)).fetchone()[0]

    # --- BBS-Liste ---------------------------------------------------------------
    def add_bbs(self, name: str, host: str, port: int, sysop: str, software: str, description: str,
                user_id: Optional[int], status: str) -> Optional[int]:
        """Eintrag anlegen. None, wenn es die Adresse (Host und Port) schon gibt."""
        try:
            cur = self.conn.execute(
                "INSERT INTO bbs_list (name,host,port,sysop,software,description,added_by,status,created) VALUES (?,?,?,?,?,?,?,?,?)",
                (name, host, port, sysop, software, description, user_id, status, int(time.time())))
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def list_bbs(self, status: str = "ok", query: str = "") -> List[Dict[str, Any]]:
        rows = [dict(r) for r in self.conn.execute(
            "SELECT b.*, COALESCE(u.handle,'') AS adder FROM bbs_list b LEFT JOIN users u ON u.id=b.added_by "
            "WHERE b.status=? ORDER BY b.name COLLATE NOCASE, b.id LIMIT 2000", (status,))]
        q = _fold(query.strip())
        if q:
            rows = [r for r in rows if q in _fold(" ".join((r["name"], r["host"], r["sysop"], r["software"], r["description"])))]
        return rows

    def get_bbs(self, bbs_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM bbs_list WHERE id=?", (bbs_id,)).fetchone()
        return dict(row) if row else None

    def count_bbs(self, status: Optional[str] = None, user_id: Optional[int] = None) -> int:
        sql, args = "SELECT COUNT(*) FROM bbs_list WHERE 1=1", []
        if status:
            sql += " AND status=?"
            args.append(status)
        if user_id is not None:
            sql += " AND added_by=?"
            args.append(user_id)
        return self.conn.execute(sql, args).fetchone()[0]

    def update_bbs(self, bbs_id: int, **fields: Any) -> bool:
        """Felder eines Eintrags ändern (name, host, port, sysop, software, description). False, wenn die Adresse
        schon bei einem anderen Eintrag steht."""
        allowed = {"name", "host", "port", "sysop", "software", "description"}
        if not fields or set(fields) - allowed:
            raise ValueError("fields")
        try:
            self.conn.execute("UPDATE bbs_list SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                              list(fields.values()) + [bbs_id])
        except sqlite3.IntegrityError:
            return False
        return True

    def set_bbs_status(self, bbs_id: int, status: str) -> None:
        self.conn.execute("UPDATE bbs_list SET status=? WHERE id=?", (status, bbs_id))

    def delete_bbs(self, bbs_id: int) -> None:
        self.conn.execute("DELETE FROM bbs_list WHERE id=?", (bbs_id,))

    # --- Statistik und Wartung -----------------------------------------------
    def stats(self) -> Dict[str, int]:
        q = lambda sql, *a: self.conn.execute(sql, a).fetchone()[0]
        today = time.strftime("%Y-%m-%d")
        start = int(time.mktime(time.strptime(today, "%Y-%m-%d")))
        return {
            "users": q("SELECT COUNT(*) FROM users WHERE locked=0 AND system=0"),
            "locked": q("SELECT COUNT(*) FROM users WHERE locked=1"),
            "new_users_7d": q("SELECT COUNT(*) FROM users WHERE created>=?", int(time.time()) - 7 * 86400),
            "calls_total": q("SELECT COUNT(*) FROM calls"),
            "calls_today": q("SELECT COUNT(*) FROM calls WHERE at>=?", start),
            "messages": q("SELECT COUNT(*) FROM messages WHERE deleted=0"),
            "mail": q("SELECT COUNT(*) FROM mail WHERE deleted=0"),
            "files": q("SELECT COUNT(*) FROM files WHERE status='ok'"),
            "pending": q("SELECT COUNT(*) FROM files WHERE status='pending'"),
            "file_bytes": q("SELECT COALESCE(SUM(size),0) FROM files WHERE status='ok'"),
            "downloads": q("SELECT COALESCE(SUM(downloads),0) FROM files"),
            "oneliners": q("SELECT COUNT(*) FROM oneliners"),
            "polls": q("SELECT COUNT(*) FROM polls"),
            "bbs_list": q("SELECT COUNT(*) FROM bbs_list WHERE status='ok'"),
        }

    def calls_per_day(self, days: int = 7) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT strftime('%Y-%m-%d', at, 'unixepoch', 'localtime') AS day, COUNT(*) AS n "
            "FROM calls GROUP BY day ORDER BY day DESC LIMIT ?", (days,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    # --- Bereinigung und Konto-Ablauf ---------------------------------------
    def bank_move(self, user_id: int, delta: int, cap: int) -> bool:
        """Time Bank: Minuten ein- (delta > 0) oder auszahlen. Das Guthaben bleibt zwischen 0 und `cap`."""
        cur = self.conn.execute(
            "UPDATE users SET bank_minutes = bank_minutes + ? WHERE id=? AND bank_minutes + ? BETWEEN 0 AND ?",
            (delta, user_id, delta, cap))
        return cur.rowcount == 1

    def search_messages(self, text: str, area_ids: List[int], limit: int = 100, scan: int = 20000) -> List[Dict[str, Any]]:
        """Sucht Text in Betreff, Text und Absender der angegebenen Bereiche (ohne Rücksicht auf Groß-/Kleinschreibung).
        Es werden höchstens die neuesten `scan` Nachrichten durchsucht; neueste Treffer zuerst."""
        needle = _fold(text.strip())
        if not needle or not area_ids:
            return []
        marks = ",".join("?" * len(area_ids))
        rows = self.conn.execute(
            "SELECT m.id, m.area_id, m.subject, m.created, COALESCE(m.from_name, u.handle) AS from_handle "
            "FROM (SELECT * FROM messages WHERE area_id IN (%s) AND deleted=0 ORDER BY id DESC LIMIT ?) m "
            "JOIN users u ON u.id=m.from_id "
            "WHERE instr(fold(m.subject),?)>0 OR instr(fold(m.body),?)>0 OR instr(fold(COALESCE(m.from_name,u.handle)),?)>0 "
            "ORDER BY m.id DESC LIMIT ?" % marks, (*area_ids, scan, needle, needle, needle, limit)).fetchall()
        return [dict(r) for r in rows]

    def purge_messages(self, area_id: int, max_messages: int, max_age_days: int, now: Optional[int] = None) -> int:
        """Alte Nachrichten eines Bereichs endgültig löschen: zu alte, über die Höchstzahl hinaus und als gelöscht
        markierte (nach 7 Tagen). Nachrichten, die noch an FidoNet gesendet werden müssen, bleiben immer erhalten."""
        now = int(now if now is not None else time.time())
        conds = ["(deleted=1 AND created<:dead)"]
        params: Dict[str, Any] = {"area": area_id, "dead": now - 7 * 86400}
        if max_age_days > 0:
            conds.append("created<:old")
            params["old"] = now - max_age_days * 86400
        if max_messages > 0:
            row = self.conn.execute("SELECT id FROM messages WHERE area_id=? AND deleted=0 ORDER BY id DESC LIMIT 1 OFFSET ?",
                                    (area_id, max_messages - 1)).fetchone()
            if row:
                conds.append("id<:keep")
                params["keep"] = row[0]
        cur = self.conn.execute("DELETE FROM messages WHERE area_id=:area AND net_status!='pending' AND (%s)" % " OR ".join(conds), params)
        return cur.rowcount

    def purge_all_messages(self, default_max: int = 0, default_days: int = 0, now: Optional[int] = None) -> Dict[str, int]:
        """Alle Nachrichtenbereiche bereinigen. Pro Bereich gilt sein eigener Wert, 0 = Standardwert, dort 0 = unbegrenzt.
        Liefert {Kürzel: gelöschte Nachrichten} nur für Bereiche, in denen etwas gelöscht wurde."""
        out: Dict[str, int] = {}
        for a in self.conn.execute("SELECT id, tag, max_messages, max_age_days FROM msg_areas").fetchall():
            n = self.purge_messages(a["id"], a["max_messages"] or default_max, a["max_age_days"] or default_days, now)
            if n:
                out[a["tag"]] = n
        return out

    def inactive_users(self, days: int, below_level: int, now: Optional[int] = None) -> List[Dict[str, Any]]:
        """Konten ohne Anruf seit `days` Tagen (nie angemeldet: seit Anlage). Nie Systemkonten, gelöschte Konten und Stufe 200+."""
        if days <= 0:
            return []
        cutoff = int(now if now is not None else time.time()) - days * 86400
        rows = self.conn.execute(
            "SELECT * FROM users WHERE system=0 AND pw_hash!='!' AND level<? AND level<200 AND COALESCE(last_login, created)<?",
            (below_level, cutoff)).fetchall()
        return [dict(r) for r in rows]

    def expire_users(self, now: Optional[int] = None) -> List[Dict[str, Any]]:
        """Abgelaufene Konten auf die Ablauf-Stufe setzen (und die Frist entfernen). Liefert die betroffenen Konten (Stand vorher)."""
        now = int(now if now is not None else time.time())
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM users WHERE system=0 AND pw_hash!='!' AND expires IS NOT NULL AND expires<=?", (now,)).fetchall()]
        for u in rows:
            self.conn.execute("UPDATE users SET level=?, expires=NULL WHERE id=?", (u["expire_to"], u["id"]))
        return rows

    def prune_calls(self, older_than_days: int) -> int:
        cur = self.conn.execute("DELETE FROM calls WHERE at<?", (int(time.time()) - older_than_days * 86400,))
        return cur.rowcount

    def all_file_ids(self) -> set:
        return {r[0] for r in self.conn.execute("SELECT id FROM files")}

    def vacuum_into(self, path: str) -> None:
        self.conn.execute("VACUUM INTO ?", (path,))

    def checkpoint(self) -> None:
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.conn.execute("PRAGMA optimize")

    # --- Plugin-Speicher -----------------------------------------------------
    def kv_get(self, plugin: str, key: str) -> Optional[str]:
        row = self.conn.execute("SELECT value FROM plugin_kv WHERE plugin=? AND key=?", (plugin, key)).fetchone()
        return row[0] if row else None

    def kv_set(self, plugin: str, key: str, value: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO plugin_kv (plugin,key,value) VALUES (?,?,?)",
                          (plugin, key, value))

    def kv_delete(self, plugin: str, key: str) -> None:
        self.conn.execute("DELETE FROM plugin_kv WHERE plugin=? AND key=?", (plugin, key))

    # --- Netzwerke -------------------------------------------------------------
    def network_user_id(self) -> int:
        """Platzhalter-Konto für Nachrichten von außen (gesperrt, kein Login möglich)."""
        return self.conn.execute("SELECT id FROM users WHERE system=1 ORDER BY id LIMIT 1").fetchone()[0]

    def area_by_tag(self, tag: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM msg_areas WHERE tag=?", (tag,)).fetchone()
        return dict(row) if row else None

    def area_by_echotag(self, echotag: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM msg_areas WHERE echotag=? COLLATE NOCASE AND echotag!=''",
                                (echotag,)).fetchone()
        return dict(row) if row else None

    def set_echotag(self, area_id: int, echotag: str) -> None:
        new_echo = bool(echotag) and not (self.conn.execute("SELECT echotag FROM msg_areas WHERE id=?", (area_id,)).fetchone() or [""])[0]
        if new_echo and not self.echo_subscribed:            # neues Netzbrett: für niemanden abonniert
            self.conn.execute("INSERT OR IGNORE INTO newscan_off (user_id,area_id) SELECT id, ? FROM users", (area_id,))
        self.conn.execute("UPDATE msg_areas SET echotag=? WHERE id=?", (echotag, area_id))

    def echo_areas(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM msg_areas WHERE echotag!='' ORDER BY id")]

    def pending_export(self, limit: int = 500) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT m.*, a.echotag, COALESCE(m.from_name, u.handle) AS author FROM messages m "
            "JOIN msg_areas a ON a.id=m.area_id JOIN users u ON u.id=m.from_id "
            "WHERE m.net_status='pending' AND m.deleted=0 AND a.echotag!='' ORDER BY m.id LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]

    def set_net_status(self, message_ids: List[int], status: str) -> None:
        for mid in message_ids:
            self.conn.execute("UPDATE messages SET net_status=? WHERE id=?", (status, mid))

    def msgid_seen(self, msgid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM seen_msgid WHERE msgid=?", (msgid,)).fetchone() is not None

    def remember_msgid(self, msgid: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO seen_msgid (msgid, at) VALUES (?,?)", (msgid, int(time.time())))

    def prune_msgids(self, older_than_days: int) -> int:
        return self.conn.execute("DELETE FROM seen_msgid WHERE at<?",
                                 (int(time.time()) - older_than_days * 86400,)).rowcount

    def add_netmail_out(self, from_id: int, to_name: str, to_addr: str, subject: str, body: str,
                        flag: str = "") -> int:
        return self.conn.execute(
            "INSERT INTO netmail_out (from_id,to_name,to_addr,subject,body,created,flag) VALUES (?,?,?,?,?,?,?)",
            (from_id, to_name, to_addr, subject, body, int(time.time()), flag)).lastrowid

    def pending_netmail(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT n.*, u.handle AS from_handle FROM netmail_out n JOIN users u ON u.id=n.from_id "
            "WHERE n.status='pending' ORDER BY n.id").fetchall()
        return [dict(r) for r in rows]

    def set_netmail_status(self, netmail_id: int, status: str) -> None:
        self.conn.execute("UPDATE netmail_out SET status=? WHERE id=?", (status, netmail_id))

    # --- QWK ---------------------------------------------------------------
    def qwk_selection(self, user_id: int) -> Optional[set]:
        rows = self.conn.execute("SELECT area_id FROM qwk_sel WHERE user_id=?", (user_id,)).fetchall()
        return {r[0] for r in rows} if rows else None

    def set_qwk_selection(self, user_id: int, area_ids) -> None:
        self.conn.execute("DELETE FROM qwk_sel WHERE user_id=?", (user_id,))
        for a in area_ids:
            self.conn.execute("INSERT OR IGNORE INTO qwk_sel (user_id, area_id) VALUES (?,?)", (user_id, a))

    def unread_messages(self, user_id: int, area_id: int, limit: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS from_handle FROM messages m "
            "JOIN users u ON u.id=m.from_id WHERE m.area_id=? AND m.deleted=0 AND m.from_id!=? AND m.id>? "
            "AND " + _NOT_TWIT.format(m="m", uid="?") + " "
            "ORDER BY m.id LIMIT ?", (area_id, user_id, self.lastread(user_id, area_id), user_id, limit)).fetchall()
        return [dict(r) for r in rows]

    def messages_after(self, area_ids: List[int], after: int, limit: int = 1000) -> List[Dict[str, Any]]:
        if not area_ids:
            return []
        rows = self.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS from_handle FROM messages m JOIN users u ON u.id=m.from_id "
            "WHERE m.deleted=0 AND m.id>? AND m.area_id IN (%s) ORDER BY m.id LIMIT ?" % ",".join("?" * len(area_ids)),
            [after] + list(area_ids) + [limit])
        return [dict(r) for r in rows]

    def last_message_id(self) -> int:
        return self.conn.execute("SELECT COALESCE(MAX(id), 0) FROM messages").fetchone()[0]

    def unread_mail_list(self, user_id: int, limit: int) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT m.*, COALESCE(m.from_name, u.handle) AS from_handle FROM mail m JOIN users u ON u.id=m.from_id "
            "WHERE m.to_id=? AND m.deleted=0 AND m.is_read=0 ORDER BY m.id LIMIT ?", (user_id, limit)).fetchall()
        return [dict(r) for r in rows]
