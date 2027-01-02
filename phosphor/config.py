"""Konfiguration (JSON, damit es ohne Zusatzpakete ab Python 3.9 läuft)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List


def _archive_defaults():
    from .archives import DEFAULT_ARCHIVERS
    return DEFAULT_ARCHIVERS


@dataclass
class Config:
    bbs_name: str = "Phosphor BBS"
    sysop_name: str = "Sysop"
    host: str = "0.0.0.0"
    port: int = 2323
    max_nodes: int = 16
    max_per_ip: int = 3
    default_lang: str = "en"
    languages: List[str] = field(default_factory=lambda: ["en", "de"])
    theme: str = "default"
    themes: List[str] = field(default_factory=lambda: ["default"])   # Themes, die Anrufer wählen dürfen (das Theme oben immer)
    ask_theme: bool = False          # beim Verbinden nach dem Theme fragen
    conn_ban_count: int = 0          # Sperre nach so vielen Verbindungen einer Adresse innerhalb von conn_ban_window Sekunden (0 = aus)
    conn_ban_window: int = 120
    login_timeout: int = 0           # Sekunden bis zur Anmeldung (mit Registrierung); danach wird aufgelegt (0 = aus)
    block_countries: str = ""        # Länderkürzel, aus denen nichts angenommen wird („RU, CN“); Listen in config/countries/
    backup_target: str = ""          # zweites Ziel der Sicherung (Ordner: USB-Stick, Netzlaufwerk, Cloud-Ordner)
    backup_mirror: bool = True       # Dateibereiche dorthin abgleichen (nur Neues und Geändertes, nie löschen)
    backup_command: str = ""         # Befehl nach jeder Sicherung, ohne Shell; {file} = Archiv
    ban_command: str = ""            # Programm bei jeder IP-Sperre, z. B. für die Firewall; {ip} wird ersetzt (kein Shell)
    bbs_location: str = ""           # Ort der BBS, als Bildschirmvariable |BL (z. B. "Berlin")
    log_level: str = "info"          # Protokoll: warning (nur Wichtiges), info oder debug
    log_max_kb: int = 1000           # Größe, bei der ein Protokoll in die nächste Datei wechselt
    log_keep: int = 5                # so viele alte Protokolldateien behalten
    binkp_timeout: int = 60          # BinkP: Sekunden ohne Daten, dann wird die Sitzung abgebrochen
    binkp_session_minutes: int = 15  # BinkP: längste Sitzung in Minuten
    update_check: bool = True        # Oberfläche weist auf neue Versionen hin (fragt GitHub, nichts wird geladen)
    bar_color: str = ""              # Farbe des Lightbar-Balkens: Name (blue, cyan ...) oder Code wie |17|15; leer = Theme/Standard
    detect_terminal: bool = True     # Zeichensatz selbst erkennen, sonst fragen
    allow_new_users: bool = True
    new_user_level: int = 10
    start_menu: str = "main"            # Menü nach der Anmeldung (pro Benutzer überschreibbar)
    min_password: int = 6
    pw_require_upper: bool = False   # Passwort braucht Groß- und Kleinbuchstaben
    pw_require_digit: bool = False   # ... eine Ziffer
    pw_require_symbol: bool = False  # ... ein Sonderzeichen
    pw_max_age_days: int = 0         # Passwort muss nach so vielen Tagen erneuert werden (0 = nie)
    system_password: str = ""        # wird vor der Anmeldung verlangt (leer = keins); Klartext, Datei schützen
    reg_question1: str = ""          # eigene Frage bei der Registrierung (leer = aus, "*" davor = Pflicht)
    reg_question2: str = ""
    reg_question3: str = ""
    newuser_password: str = ""       # wird für die Registrierung verlangt (leer = keins)
    matrix_login: bool = False       # Menü vor der Anmeldung (Anmelden, Neuer Benutzer, Ende)
    reg_fields: List[str] = field(default_factory=lambda: ["real_name", "email", "location"])   # Fragen bei der Registrierung und im Profil
    reg_required: List[str] = field(default_factory=list)    # davon Pflichtfelder
    new_user_groups: List[str] = field(default_factory=list)  # Gruppen, in die neue Benutzer kommen
    promote_enabled: bool = False    # Aufstieg durch Nutzung (Bedingungen stehen bei den Stufen)
    promote_max: int = 50            # höchste Stufe, die man sich erarbeiten kann (nie über 199)
    points_enabled: bool = False     # Punkte für Aktionen vergeben
    points_call: int = 5             # ... je Anruftag
    points_time: int = 1             # ... je zehn Minuten online
    points_read: int = 1             # ... je neu gelesener Nachricht
    points_download: int = 2         # ... je heruntergeladener Datei
    points_post: int = 10            # ... je Nachricht
    points_upload: int = 20          # ... je Upload
    points_oneliner: int = 2         # ... je One-Liner
    points_vote: int = 3             # ... je Stimme bei einer Umfrage
    points_door: int = 3             # ... für das erste Spiel des Tages
    points_daily_max: int = 100      # höchstens so viele am Tag (0 = unbegrenzt)
    min_age: int = 0                 # Mindestalter, braucht das Feld birthdate in reg_fields (0 = aus)
    notify_sysop_new_user: bool = True   # Sysops bekommen bei jeder Registrierung eine Post
    report_email: str = ""           # Adresse, an die die BBS dem Sysop Mails schickt (braucht relay_host und relay_from)
    notify_email_new_user: bool = False  # E-Mail an report_email bei jeder neuen Anmeldung
    report_days: int = 0             # Statistik per E-Mail an report_email alle N Tage (7 = wöchentlich, 0 = aus)
    ntfy_url: str = ""               # Push aufs Handy: volle ntfy-Adresse, z. B. https://ntfy.sh/mein-geheimes-thema (leer = aus)
    push_login: bool = True          # Push, wenn sich jemand (kein Sysop) einloggt
    push_new_user: bool = True       # Push bei neuer Anmeldung
    push_page: bool = True           # Push beim Sysop-Ruf
    welcome_mail: bool = True        # neue Benutzer bekommen eine Willkommens-Post
    max_logins_per_user: int = 0     # gleichzeitige Anmeldungen je Konto (0 = unbegrenzt); Sysops ausgenommen
    login_attempts: int = 3
    idle_timeout: int = 900          # Sekunden ohne Eingabe bis Auflegen
    ban_after_fails: int = 8         # Fehlversuche pro IP innerhalb 10 Minuten
    ban_minutes: int = 15
    file_max_mb: int = 50            # größte erlaubte Upload-Datei
    upload_min_free_mb: int = 500    # so viel Platz muss auf dem Datenträger nach einem Upload frei bleiben (0 = egal)
    upload_approval: bool = True     # Uploads normaler Benutzer erst nach Freigabe sichtbar
    scan_command: str = ""           # optional, z. B. "clamscan --no-summary {file}"
    desc_sources: List[str] = field(default_factory=lambda: ["desc", "file_id", "desc_sdi", "descript_ion", "index", "comment"])
    echo_subscribed: bool = False    # neue Netzbretter und neue Benutzer: Netzbretter von Anfang an abonniert (sonst wählt jeder selbst)
    import_check_zip: bool = True    # Massenupload: jedes ZIP vollständig entpackend prüfen
    desc_colors: bool = True         # Farbcodes in Dateibeschreibungen anzeigen
    netbox_show: bool = True         # Netz-Adressen im Nachrichtenmenü zeigen
    ansi_post_users: bool = False    # dürfen alle Benutzer ANSI-Bilder in Nachrichten setzen? (Sysops immer)
    desc_audio: bool = True          # sonst: Beschreibung aus den Metadaten von Audiodateien (auch in ZIP)
    index_files: List[str] = field(default_factory=lambda: ["files.bbs"])   # Indexdatei(en) je Ordner
    index_format: str = "auto"       # auto, inline, pcboard, gtpower, custom
    index_desc_first: int = 0        # nur custom: Spalte der ersten Beschreibung (-1 keine, 0 nach dem Namen)
    index_desc_char: str = ""        # nur custom: Zeichen der Folgezeilen, leer = Einrückung
    index_wrap: int = 50             # lange einzeilige Beschreibungen hier umbrechen
    index_update: bool = False       # Beschreibungen schon eingetragener Dateien aus der Liste aktualisieren
    index_delete: bool = False       # vollständig eingelesene Liste nach data/backups wegräumen
    import_uploader: str = ""        # Name, unter dem Mass-Upload und Import eintragen; leer = der Sysop, der ihn startet
    import_no_desc: str = ""         # Text, wenn keine Beschreibung gefunden wird
    import_ignore: List[str] = field(default_factory=lambda: ["files.bbs", "file_id.diz", "desc.sdi", "descript.ion", "00index*", "*.desc",
                                                             "*.tic", "thumbs.db", "*.tmp", "*.part", "*.crdownload", "*.rename-tmp"])
    files_by_name: bool = False      # Dateilisten nach Dateinamen statt nach Eingang
    massupload_time: str = ""        # Mass-Upload täglich um HH:MM; leer = aus
    archivers: List[str] = field(default_factory=lambda: list(_archive_defaults()))   # externe Entpacker, siehe archives.py
    extract_max_mb: int = 500        # Entpacken: höchste Gesamtgröße
    extract_max_files: int = 1000    # Entpacken: höchste Dateianzahl
    extract_max_ratio: int = 100     # Entpacken: höchstes Verhältnis entpackt/gepackt (Schutz vor Zip-Bomben)
    files_dir: str = ""              # zentraler Ordner der Dateibereiche ("" = data/files/areas); je Bereich ein Unterordner
    file_roots: List[str] = field(default_factory=list)   # zusätzliche erlaubte Ordner für Dateibereiche (außer data/files)
    sz_path: str = ""                # Zmodem: Pfad zu sz (leer = automatisch suchen)
    rz_path: str = ""                # Zmodem: Pfad zu rz
    daily_minutes: int = 120         # Zeit pro Tag und Benutzer (0 = unbegrenzt); Sysop (Stufe 200+) ausgenommen
    daily_download_mb: int = 0       # Download-Volumen pro Tag (0 = unbegrenzt)
    ratio_enabled: bool = False      # Downloads kosten Guthaben, das man durch Uploads verdient (Sysop ausgenommen)
    ratio_factor: int = 2            # Guthaben pro hochgeladenem Byte (2 = 2 Byte Download je 1 Byte Upload)
    ratio_start_mb: int = 5          # Startguthaben für alle Benutzer in MB
    spy_enabled: bool = True         # Sysops dürfen Anrufern live zusehen (wird im Audit-Log festgehalten)
    spy_takeover: bool = True        # ... und im Spy-Modus Tasten für den Anrufer eingeben (er wird darüber informiert)
    daily_messages: int = 0          # Nachrichten + Post pro Tag (0 = unbegrenzt)
    msg_max_messages: int = 0        # Standard-Höchstzahl Nachrichten pro Bereich (0 = unbegrenzt; Bereiche können eigene Werte haben)
    msg_max_age_days: int = 0        # Standard-Höchstalter in Tagen (0 = unbegrenzt)
    page_hours: str = ""             # Sysop-Ruf nur in diesem Zeitraum, "HH:MM-HH:MM"; leer = immer
    page_bell: bool = True           # Glockenton beim Sysop-Ruf (zusätzlich zum Banner)
    page_wait_minutes: int = 5       # so lange wartet der Anrufer auf den Sysop, dann gibt er den Ruf auf
    purge_time: str = "04:30"        # tägliche Bereinigung (Nachrichten, inaktive Konten, abgelaufene Konten); leer = aus
    purge_inactive_days: int = 0     # Konten ohne Anruf so lange löschen (0 = nie); Stufe 200+ nie
    purge_inactive_below_level: int = 100   # nur Konten unterhalb dieser Stufe werden bereinigt
    new_user_expire_days: int = 0    # neue Konten laufen nach so vielen Tagen ab (0 = nie), danach gilt new_user_expire_to
    new_user_expire_to: int = 1      # Stufe nach Ablauf
    mouse: bool = False              # Menüpunkte anklickbar (Terminals mit xterm-Maus, etwa SyncTERM)
    dnsbl: str = ""                  # DNS-Sperrlisten, durch Komma getrennt, z. B. "zen.spamhaus.org" (leer = aus)
    ftp_anonymous: bool = False      # FTP ohne Konto: nur laden, nur Bereiche mit Ladestufe 0
    password_reset: bool = False     # vergessenes Passwort per Code an die bestätigte Adresse neu setzen (braucht email_verify)
    email_verify: bool = False       # neue Benutzer müssen ihre E-Mail-Adresse per Code bestätigen (braucht relay_host und relay_from)
    verify_level: int = 5            # Stufe bis zur Bestätigung (danach new_user_level)
    verify_minutes: int = 30         # so lange gilt ein Code
    verify_daily: int = 5            # neue Codes pro Konto und Tag
    fse_enabled: bool = True         # Vollbild-Editor für Nachrichten (nur mit ANSI; sonst Zeileneditor)
    signature_lines: int = 3         # Zeilen der Auto-Signatur (0 = Funktion aus)
    bbslist_level: int = 10          # ab dieser Stufe dürfen Benutzer BBSen für die Liste vorschlagen (0 = alle, 255+ = nur Sysops)
    filenews_days: int = 0           # alle so viele Tage neue Dateien in Bretter melden (0 = aus)
    filenews_boards: List[str] = field(default_factory=list)   # Kürzel oder Echoname der Bretter
    filenews_areas: List[str] = field(default_factory=list)    # nur diese Dateibereiche (leer = alle für neue Benutzer sichtbaren)
    filenews_lang: str = "de"        # Sprache der Meldung
    ad_days: int = 0                 # alle so viele Tage den Werbetext in Bretter schreiben (0 = aus)
    ad_boards: List[str] = field(default_factory=list)         # Kürzel oder Echoname der Bretter
    ad_art: str = ""                 # ANSI-Bild zum Werbetext: Dateiname aus gallery/ oder das mitgelieferte advert.ans
    ad_art_boards: List[str] = field(default_factory=list)     # Bretter, die das Bild mitbekommen
    ad_subject: str = ""             # Betreff, leer = Name der BBS
    ad_text: str = ""                # der Werbetext; {bbs} und {sysop} werden ersetzt
    holiday_screens: bool = True     # an Feiertagen nach der Anmeldung das Bild holiday_<name> zeigen (erster Anruf des Tages)
    holiday_days: List[str] = field(default_factory=list)   # eigene Tage: "23.05 = bbsgeburtstag", "24.12-26.12 = festtage"
    msg_new_mark: str = "*"          # Zeichen vor ungelesenen Nachrichten, mit Farbe z. B. "|12*"
    bbslist_dial: bool = False       # aus der BBS-Liste andere BBSen anwählen (Taste D): Telnet, nur öffentliche Adressen
    bbslist_dial_level: int = 10     # ab dieser Stufe darf angewählt werden (255+ = nur Sysops)
    bbslist_approval: bool = True    # Vorschläge von Benutzern erst nach Freigabe durch den Sysop zeigen
    timebank_max_minutes: int = 120  # größtes Time-Bank-Guthaben pro Benutzer (0 = Time Bank aus)
    backup_time: str = "03:30"       # täglich, HH:MM; leer = aus
    cleanup_time: str = "04:00"      # tägliche Wartung, HH:MM; leer = aus
    backup_keep: int = 7             # so viele Sicherungen behalten
    backup_files: bool = True        # Dateibereiche in die Sicherung aufnehmen
    keep_calls_days: int = 365       # Anrufprotokoll so lange aufbewahren
    tls_port: int = 0                # Telnet über TLS (0 = aus); Zertifikat siehe tls_cert/tls_key
    tls_cert: str = "config/tls/cert.pem"
    tls_key: str = "config/tls/key.pem"
    ssh_port: int = 0                # SSH (0 = aus); braucht das Paket asyncssh
    web_port: int = 0                # Web-Terminal und Web-Dashboard (0 = aus)
    local_login: bool = True         # Lokaler Login mit einmaligem Ticket (Befehl `local`, Knopf in der GUI), nur von diesem Rechner
    web_host: str = "127.0.0.1"      # nur lokal; für Zugriff von außen einen Reverse-Proxy mit TLS davorsetzen
    web_tls: bool = False            # HTTPS mit tls_cert/tls_key direkt im BBS
    web_terminal: bool = True
    web_admin: bool = True
    gateway_domain: str = "bbs.invalid"   # Domain für Adressen (handle@domain) und Message-IDs der Gateways
    nntp_port: int = 0               # NNTP-Server für Newsreader (0 = aus)
    nntp_host: str = "127.0.0.1"
    nntp_tls: bool = False           # NNTPS: TLS mit tls_cert/tls_key (Anmeldung nur über TLS oder lokal)
    nntp_anonymous: bool = False     # öffentliche Bereiche ohne Anmeldung lesbar
    smtp_port: int = 0               # SMTP-Empfang: Mails an handle@gateway_domain landen in der privaten Post
    smtp_host: str = "127.0.0.1"
    smtp_max_kb: int = 256
    pop3_port: int = 0               # POP3: private Post mit einem Mailprogramm abholen (0 = aus)
    pop3_host: str = "127.0.0.1"
    pop3_tls: bool = False           # POP3S mit tls_cert/tls_key
    ftp_port: int = 0                # FTP für die Dateibereiche und QWK (0 = aus)
    ftp_host: str = "127.0.0.1"
    ftp_tls: bool = False            # implizites FTPS mit tls_cert/tls_key
    ftp_pasv_min: int = 0            # feste Datenports für die Firewall (0 = beliebig)
    ftp_pasv_max: int = 0
    qwk_net_accounts: List[str] = field(default_factory=list)   # Konten, die andere BBSen sind (QWK-Netz, Hub-Seite)
    relay_host: str = ""             # SMTP-Relay für ausgehende Mails von Benutzern (leer = aus)
    relay_port: int = 587
    relay_user: str = ""
    relay_password: str = ""
    relay_from: str = ""             # Absenderadresse, z. B. bbs@example.org
    relay_starttls: bool = True
    email_level: int = 20            # ab dieser Stufe dürfen Benutzer E-Mails senden
    email_daily: int = 5             # E-Mails pro Benutzer und Tag
    qwk_id: str = ""                 # BBS-ID im QWK-Paket (max. 8 Zeichen A-Z/0-9); leer = aus dem Namen
    qwk_max_messages: int = 1000     # höchstens so viele Nachrichten pro Paket
    plugins_enabled: List[str] = field(default_factory=list)       # Namen aus plugins/ der Instanz oder phosphor/plugins/
    plugins: Dict[str, Any] = field(default_factory=dict)          # Einstellungen je Plugin

    @classmethod
    def load(cls, path: Path) -> "Config":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n"
        try:                                                      # enthält Passwörter (Relay, Uplinks): nur der Besitzer darf lesen
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(str(path), 0o600)
        except OSError:                                           # z. B. Windows oder fremdes Dateisystem: wie bisher schreiben
            path.write_text(text, encoding="utf-8")
