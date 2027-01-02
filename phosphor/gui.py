"""Lokale Steuer-Oberfläche: BBS starten/stoppen, Konfiguration bearbeiten, Sicherung, Einrichtung.

`python3 -m phosphor gui` startet einen kleinen Webserver **nur auf 127.0.0.1** und öffnet den Browser. Ohne
Zusatzpakete, läuft überall dort, wo auch die BBS läuft. Die BBS selbst läuft als eigener Prozess und überlebt
das Schließen der Oberfläche (die Oberfläche findet sie über `data/gui.pid` wieder).

Sicherheit: Die Adresse enthält ein zufälliges Token; jeder Zugriff braucht es. Host- und Origin-Header werden
geprüft (Schutz vor DNS-Rebinding und fremden Webseiten), Änderungen nur per JSON-POST. Passwörter gehen nie
in die Kommandozeile, sondern in Umgebungsvariablen des Unterprozesses.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import __version__, localtickets, service, updatecheck
from . import backup
from .config import Config
from .db import Database
from .gui_admin import Data

STATIC = Path(__file__).parent / "gui_static"
THEMES = Path(__file__).parent / "themes"
MAX_BODY = 256 * 1024

# --- Beschreibung der Einstellungen ------------------------------------------------------------------------
# (Schlüssel, Art, Bezeichnung, Hilfe, Minimum, Maximum)
# Arten: str, int, bool, port, time, lang, langs, list, secret
GROUPS: List[Tuple[str, List[Tuple[str, str, str, str, int, int]]]] = [
    ("Grundlagen", [
        ("bbs_name", "str", "Name der BBS", "Erscheint im Willkommensbildschirm und in Nachrichten.", 1, 60),
        ("bbs_location", "str", "Ort der BBS", "Zum Beispiel „Berlin“. Themes können ihn mit |BL anzeigen.", 0, 60),
        ("sysop_name", "str", "Name des Sysops", "Handle des Verwalters. Ein bestehendes Konto wird dadurch nicht umbenannt.", 1, 30),
        ("host", "str", "Lauschadresse", "0.0.0.0 = von überall erreichbar, 127.0.0.1 = nur dieser Rechner.", 1, 100),
        ("port", "port", "Telnet-Port", "Standard 2323. Ports unter 1024 brauchen unter Linux/macOS Admin-Rechte.", 1, 65535),
        ("max_nodes", "int", "Gleichzeitige Anrufer", "Höchstzahl der Nodes.", 1, 999),
        ("max_per_ip", "int", "Verbindungen pro Adresse", "Begrenzt Mehrfachanrufe von derselben IP.", 1, 99),
        ("theme", "str", "Theme", "Ordnername unter themes/ (Standard: default).", 1, 40),
        ("themes", "list", "Wählbare Themes", "Namen durch Komma getrennt. Anrufer wechseln im Profil; das Theme oben ist immer dabei.", 0, 0),
        ("ask_theme", "bool", "Beim Verbinden nach dem Theme fragen", "", 0, 0),
        ("bar_color", "str", "Farbe des Lightbar-Balkens", "Name (blue, cyan, green, red, magenta, brown, gray, black) oder Code wie |17|15 (Hintergrund |16-|23, Schrift |00-|15). Leer = Standard des Themes.", 0, 10),
        ("msg_new_mark", "str", "Zeichen für ungelesene Nachrichten", "Ein Zeichen, z. B. * oder >. Mit Farbe davor: |12* ist hellrot, |10* grün, |14* gelb. Nimm Zeichen, die es auf dem DOS-Zeichensatz gibt. Leer = grüner Stern.", 0, 4),
        ("detect_terminal", "bool", "Terminal selbst erkennen", "Fragt nur noch nach dem Zeichensatz, wenn das Terminal nicht antwortet.", 0, 0),
        ("page_hours", "str", "Sysop-Ruf nur zu diesen Zeiten", "HH:MM-HH:MM, z. B. 18:00-23:00. Leer = immer.", 0, 11),
        ("filenews_days", "int", "Neue Dateien melden alle (Tage)", "0 = aus. Die Meldung geht nur raus, wenn es neue Dateien gibt.", 0, 365),
        ("filenews_boards", "list", "Bretter für die Dateimeldung", "Die angekreuzten Bretter. Netzbretter schicken die Meldung ins Netz.", 0, 0),
        ("filenews_areas", "list", "Nur diese Dateibereiche melden", "Nichts angekreuzt = alle, die ein neuer Benutzer sehen darf.", 0, 0),
        ("filenews_lang", "lang", "Sprache der Dateimeldung", "Deutsch oder Englisch.", 0, 0),
        ("ad_days", "int", "Werbetext verteilen alle (Tage)", "0 = aus. Viele Netze erlauben Werbung nur in bestimmten Brettern.", 0, 365),
        ("ad_subject", "str", "Betreff des Werbetexts", "Leer = Name der BBS.", 0, 60),
        ("ad_art", "str", "Bild zum Werbetext", "Ein ANSI-Bild aus dem Ordner gallery/ oder das mitgelieferte. {bbs} und {sysop} im Bild werden ersetzt. Eine Zeile [ANSI] im Text bestimmt, wo es steht, sonst steht es oben.", 0, 80),
        ("ad_boards", "list", "Bretter für den Werbetext", "Die angekreuzten Bretter. Netzbretter schicken den Text ins Netz.", 0, 0),
        ("ad_art_boards", "list", "Bretter für den Werbetext mit Bild", "Nur hier kommt das Bild mit. Viele Netzbretter wollen keine Farbcodes.", 0, 0),
        ("ad_text", "text", "Werbetext", "{bbs} und {sysop} werden durch den Namen der BBS und des Sysops ersetzt.", 0, 4000),
        ("holiday_screens", "bool", "Feiertagsbilder zeigen", "An Feiertagen sehen Anrufer beim ersten Anruf des Tages ein Bild des Themes (holiday_<name>).", 0, 0),
        ("holiday_days", "list", "Eigene Feiertage", "Durch Komma getrennt, z. B. 23.05 = bbsgeburtstag, 24.12-26.12 = festtage. Das Bild heißt dann holiday_bbsgeburtstag.", 0, 0),
        ("page_bell", "bool", "Glockenton beim Sysop-Ruf", "Beim Ruf kommt zusätzlich zum Banner ein Piepton im Terminal des Sysops.", 0, 0),
        ("page_wait_minutes", "int", "Wartezeit auf den Sysop (Minuten)", "So lange wartet ein Anrufer im Sysop-Chat, dann gibt er den Ruf auf.", 1, 60),
    ]),
    ("Sprache", [
        ("default_lang", "lang", "Standardsprache", "Vorgabe in der Sprachwahl.", 0, 0),
        ("languages", "langs", "Angebotene Sprachen", "Mindestens eine.", 0, 0),
    ]),
    ("Benutzer & Anmeldung", [
        ("allow_new_users", "bool", "Neue Benutzer zulassen", "Wenn aus, kann sich niemand selbst registrieren.", 0, 0),
        ("new_user_level", "int", "Startstufe neuer Benutzer", "0 bis 255. Sysop-Rechte ab 200.", 0, 255),
        ("new_user_groups", "list", "Gruppen neuer Benutzer", "Gruppennamen durch Komma getrennt (Reiter „Gruppen“). Leer = keine. Vorsicht: Eine Gruppe kann Zugriff auf geschützte Bereiche geben.", 0, 0),
        ("promote_enabled", "bool", "Aufstieg durch Nutzung", "Wer die Bedingungen einer höheren Stufe erfüllt (Reiter „Stufen“), bekommt sie beim nächsten Anruf und eine Nachricht darüber.", 0, 0),
        ("promote_max", "int", "Höchste erreichbare Stufe", "Weiter steigt niemand von selbst. Sysop-Stufen (ab 200) sind nie erreichbar.", 0, 199),
        ("points_enabled", "bool", "Punkte vergeben", "Anrufer sammeln Punkte für Aktionen; bei den Stufen kannst du „ab Punkten“ als Aufstiegsbedingung eintragen.", 0, 0),
        ("points_call", "int", "Punkte je Anruftag", "Zählt einmal am Tag. 0 = keine.", 0, 10000),
        ("points_time", "int", "Punkte je 10 Minuten online", "Wird beim Auflegen gutgeschrieben.", 0, 10000),
        ("points_read", "int", "Punkte je gelesener Nachricht", "Nur neue Nachrichten in den Bereichen.", 0, 10000),
        ("points_download", "int", "Punkte je Download", "Je Datei.", 0, 10000),
        ("points_post", "int", "Punkte je Nachricht", "", 0, 10000),
        ("points_upload", "int", "Punkte je Upload", "Uploads, die noch auf Freigabe warten, zählen nicht.", 0, 10000),
        ("points_oneliner", "int", "Punkte je One-Liner", "", 0, 10000),
        ("points_vote", "int", "Punkte je Umfrage-Stimme", "", 0, 10000),
        ("points_door", "int", "Punkte für das erste Spiel des Tages", "", 0, 10000),
        ("points_daily_max", "int", "Höchstens Punkte am Tag", "Schutz vor Punktesammeln durch Massenbeiträge. 0 = unbegrenzt.", 0, 1000000),
        ("start_menu", "str", "Start-Menü", "Menü nach der Anmeldung (Name aus menus.json, Standard „main“). Pro Benutzer überschreibbar.", 1, 30),
        ("min_password", "int", "Mindestlänge Passwort", "", 1, 64),
        ("pw_require_upper", "bool", "Passwort: Groß- und Kleinbuchstaben", "Gilt bei Registrierung und Passwortwechsel.", 0, 0),
        ("pw_require_digit", "bool", "Passwort: mindestens eine Ziffer", "", 0, 0),
        ("pw_require_symbol", "bool", "Passwort: mindestens ein Sonderzeichen", "", 0, 0),
        ("pw_max_age_days", "int", "Passwort läuft ab nach (Tagen)", "0 = nie. Danach wird beim Anmelden ein neues verlangt. Vom Sysop zurückgesetzte Passwörter gelten dann als abgelaufen.", 0, 3650),
        ("system_password", "secret", "Systempasswort", "Wird vor jeder Anmeldung verlangt (nicht bei SSH). Leer = keins. Steht im Klartext in bbs.json.", 0, 64),
        ("reg_question1", "str", "Eigene Frage 1 bei der Registrierung", "Leer = aus. Mit * davor ist eine Antwort Pflicht. Antworten stehen beim Benutzer und in der Meldung an den Sysop.", 0, 70),
        ("reg_question2", "str", "Eigene Frage 2 bei der Registrierung", "Leer = aus. Mit * davor ist eine Antwort Pflicht. Antworten stehen beim Benutzer und in der Meldung an den Sysop.", 0, 70),
        ("reg_question3", "str", "Eigene Frage 3 bei der Registrierung", "Leer = aus. Mit * davor ist eine Antwort Pflicht. Antworten stehen beim Benutzer und in der Meldung an den Sysop.", 0, 70),
        ("newuser_password", "secret", "Passwort für neue Benutzer", "Wird nur für die Registrierung verlangt. Leer = keins. Steht im Klartext in bbs.json.", 0, 64),
        ("matrix_login", "bool", "Menü vor der Anmeldung", "Anmelden, Neuer Benutzer oder Ende statt direkter Namenseingabe.", 0, 0),
        ("reg_fields", "list", "Fragen bei der Registrierung", "Angaben (real_name, email, location, address, zipcode, phone, mobile, birthdate, gender, user_note) und Einstellungen (theme, screen, protocol, hotkeys, editor, msg_index, date_format, tagline). Die Oberfläche zeigt sie als Tabelle zum Anhaken.", 0, 0),
        ("reg_required", "list", "Davon Pflichtfelder", "Dieselben Namen. Pflichtfelder müssen bei der Registrierung beantwortet werden.", 0, 0),
        ("mouse", "bool", "Maus in Menüs", "Menüpunkte sind anklickbar, wenn das Terminal die Maus meldet. Beim Markieren von Text dann die Umschalttaste halten.", 0, 0),
        ("dnsbl", "str", "DNS-Sperrlisten", "Zonen, durch Komma getrennt. Gelistete IPv4-Adressen werden bei Telnet, TLS und SSH abgewiesen. Leer = aus.", 0, 0),
        ("ftp_anonymous", "bool", "Anonymes FTP", "Anmeldung als anonymous: nur herunterladen, nur Dateibereiche mit Ladestufe 0.", 0, 0),
        ("password_reset", "bool", "Passwort per E-Mail zurücksetzen", "Wer bei der Passwortfrage „?“ eingibt, bekommt einen Code an die bestätigte Adresse und setzt ein neues Passwort. Braucht die E-Mail-Bestätigung.", 0, 0),
        ("email_verify", "bool", "E-Mail-Bestätigung", "Neue Benutzer bekommen einen Code per Mail und erhalten erst nach der Eingabe die volle Stufe. Braucht relay_host und relay_from (Mail-Versand).", 0, 0),
        ("verify_level", "int", "Stufe bis zur Bestätigung", "Gilt, bis der Code eingegeben ist. Höchstens so hoch wie die Stufe für neue Benutzer, sonst gilt diese.", 0, 254),
        ("verify_minutes", "int", "Code gültig (Minuten)", "", 1, 1440),
        ("verify_daily", "int", "Neue Codes pro Konto und Tag", "", 1, 50),
        ("min_age", "int", "Mindestalter", "0 = kein Mindestalter. Sonst wird das Geburtsdatum verlangt.", 0, 120),
        ("notify_sysop_new_user", "bool", "Sysops bei Registrierung benachrichtigen", "Sie bekommen eine Post mit Name, E-Mail, Ort und Herkunft.", 0, 0),
        ("ntfy_url", "str", "ntfy-Adresse für Push", "z. B. https://ntfy.sh/ein-langer-zufallsname. Dasselbe Thema in der ntfy-App abonnieren. Leer = aus.", 0, 200),
        ("push_login", "bool", "Push bei Login", "Eigene Logins (Sysop) werden nicht gemeldet.", 0, 0),
        ("push_new_user", "bool", "Push bei neuer Anmeldung", "", 0, 0),
        ("push_page", "bool", "Push beim Sysop-Ruf", "", 0, 0),
        ("welcome_mail", "bool", "Willkommens-Post an neue Benutzer", "", 0, 0),
        ("report_email", "str", "E-Mail-Adresse für Berichte", "Dorthin schickt die BBS dir Mails. Braucht relay_host und relay_from (Mail-Versand).", 0, 200),
        ("notify_email_new_user", "bool", "E-Mail bei neuer Anmeldung", "Mit Handle, Ort und Verbindung; ohne E-Mail-Adresse, Klarname und IP.", 0, 0),
        ("report_days", "int", "Statistik per E-Mail alle (Tage)", "7 = wöchentlich, 0 = aus. Die erste Mail geht gleich nach dem Einschalten raus.", 0, 365),
        ("max_logins_per_user", "int", "Gleichzeitige Anmeldungen je Konto", "0 = unbegrenzt, 1 = nur eine. Sysops sind ausgenommen.", 0, 20),
        ("login_attempts", "int", "Anmeldeversuche pro Anruf", "", 1, 20),
        ("idle_timeout", "int", "Leerlauf bis Auflegen (Sekunden)", "", 30, 86400),
        ("ban_after_fails", "int", "Fehlversuche bis IP-Sperre", "Innerhalb von 10 Minuten.", 1, 1000),
        ("ban_minutes", "int", "Dauer der IP-Sperre (Minuten)", "", 1, 100000),
        ("conn_ban_count", "int", "Verbindungen bis IP-Sperre", "Sperrt eine Adresse, die in kurzer Zeit zu oft verbindet, auch ohne Anmeldeversuch. 0 = aus. Mystic-Vorgabe: 4.", 0, 1000),
        ("conn_ban_window", "int", "… innerhalb von (Sekunden)", "Zeitfenster dazu.", 1, 86400),
        ("login_timeout", "int", "Zeit bis zur Anmeldung (Sekunden)", "Wer bis dahin nicht angemeldet ist, wird getrennt. Die Registrierung zählt dazu, also nicht zu knapp wählen (120 bis 300). 0 = aus.", 0, 3600),
        ("block_countries", "str", "Gesperrte Länder", "Länderkürzel, aus denen nichts angenommen wird, zum Beispiel RU, CN. Die Adresslisten holt der Befehl python3 -m phosphor countries ru cn (siehe Handbuch). Wer ein VPN nutzt, erscheint aus einem anderen Land.", 0, 200),
        ("ban_command", "str", "Programm bei IP-Sperre", "Wird bei jeder neuen Sperre gestartet, ohne Shell; {ip} wird durch die Adresse ersetzt. Zum Beispiel für die Firewall (Handbuch, „Schutz“).", 0, 300),
    ]),
    ("Limits & Ratios", [
        ("daily_minutes", "int", "Minuten pro Tag", "0 = unbegrenzt. Sysops sind ausgenommen.", 0, 1440),
        ("daily_download_mb", "int", "Download-MB pro Tag", "0 = unbegrenzt.", 0, 10000000),
        ("daily_messages", "int", "Nachrichten pro Tag", "0 = unbegrenzt.", 0, 100000),
        ("timebank_max_minutes", "int", "Time Bank: größtes Guthaben (Minuten)", "Benutzer zahlen ungenutzte Tagesminuten ein und heben sie später ab. 0 = Time Bank aus.", 0, 10000),
        ("bbslist_level", "int", "BBS-Liste: Mindeststufe zum Vorschlagen", "Ab dieser Stufe dürfen Benutzer BBSen eintragen. 255 = nur Sysops.", 0, 255),
        ("bbslist_dial", "bool", "BBS-Liste: Anwählen erlauben", "Benutzer können aus der Liste mit D eine andere BBS per Telnet anrufen. Nur öffentliche Adressen, interne (192.168.x.x, localhost …) sind gesperrt. Die Verbindung kommt von der Adresse deiner BBS.", 0, 0),
        ("bbslist_dial_level", "int", "BBS-Liste: Mindeststufe zum Anwählen", "Ab dieser Stufe darf angewählt werden. 255 = nur Sysops.", 0, 255),
        ("bbslist_approval", "bool", "BBS-Liste: Vorschläge freigeben", "Neue Einträge von Benutzern erscheinen erst, wenn ein Sysop sie freigibt.", 0, 0),
        ("fse_enabled", "bool", "Vollbild-Editor", "Nachrichten und Post mit ANSI im Vollbild schreiben, mit Zitatfenster. Aus: immer der Zeileneditor.", 0, 0),
        ("signature_lines", "int", "Auto-Signatur: Zeilen", "Benutzer können eine Signatur mit so vielen Zeilen an Nachrichten und Post hängen. 0 = aus.", 0, 10),
        ("ratio_enabled", "bool", "Ratios einschalten", "Downloads kosten Guthaben, das man mit Uploads verdient.", 0, 0),
        ("ratio_factor", "int", "Ratio-Faktor", "2 = 2 Byte Download je 1 Byte Upload.", 1, 100),
        ("ratio_start_mb", "int", "Startguthaben (MB)", "", 0, 10000000),
    ]),
    ("Dateien", [
        ("file_max_mb", "int", "Größte Upload-Datei (MB)", "", 1, 100000),
        ("upload_min_free_mb", "int", "Mindestens frei lassen (MB)", "Uploads werden abgelehnt, wenn danach weniger Platz frei wäre. 0 = nicht prüfen.", 0, 1000000),
        ("upload_approval", "bool", "Uploads erst nach Freigabe", "Uploads normaler Benutzer sieht erst der Sysop.", 0, 0),
        ("files_dir", "str", "Zentraler Dateiordner", "Je Dateibereich ein Unterordner darin. Leer = data/files/areas. Beispiele: /Volumes/Platte/BBS, /srv/bbs/files, D:\\BBS\\Files. Vorhandene Dateien werden nicht verschoben.", 0, 400),
        ("file_roots", "paths", "Weitere erlaubte Ordner", "Durch Komma getrennt. Dateibereiche dürfen nur unterhalb von data/files oder eines dieser Ordner liegen, z. B. /Volumes/BBS-Platte.", 0, 0),
        ("desc_sources", "list", "Quellen für Dateibeschreibungen", "Reihenfolge, der erste Treffer gewinnt: desc, file_id, desc_sdi, descript_ion, index, comment.", 0, 0),
        ("import_check_zip", "bool", "ZIPs beim Massenupload vollständig prüfen", "Entpackt jedes ZIP zur Probe und sortiert beschädigte aus. Aus: schneller, es wird nur das Inhaltsverzeichnis gelesen. Uploads von Benutzern werden immer geprüft.", 0, 0),
        ("desc_colors", "bool", "Farbige Dateibeschreibungen", "Zeigt Farben aus FILE_ID.DIZ und Farbcodes an. Aus: alle Beschreibungen einfarbig.", 0, 0),
        ("ansi_post_users", "bool", "ANSI-Bilder für alle Benutzer", "Benutzer dürfen mit einer Zeile [ANSI] ein Bild in ihre Nachricht setzen. Sysops dürfen das immer.", 0, 0),
        ("desc_audio", "bool", "Beschreibung aus Audio-Metadaten", "MP3, WAV, FLAC, OGG, M4A und Tracker-Module, auch in ZIP. Greift, wenn keine andere Quelle etwas liefert.", 0, 0),
        ("netbox_show", "bool", "Netz-Adressen im Nachrichtenmenü", "Zeigt je Netz Name@Adresse. Jeder Anrufer kann es für sich im Profil abschalten.", 0, 0),
        ("echo_subscribed", "bool", "Netzbretter von Anfang an abonniert", "Aus: Neue Netzbretter und neue Benutzer starten ohne abonnierte Netzbretter, jeder wählt in der Brettliste selbst (Taste S). Bestehende Benutzer behalten ihre Auswahl.", 0, 0),
        ("index_files", "globs", "Indexdateien je Ordner", "Dateinamen, durch Komma getrennt, z. B. files.bbs, 00index.txt.", 0, 0),
        ("index_format", "str", "Format der Indexdatei", "auto, inline, pcboard, gtpower oder custom.", 0, 10),
        ("index_desc_first", "int", "custom: Spalte der Beschreibung", "-1 = keine in der ersten Zeile, 0 = direkt nach dem Namen.", -1, 200),
        ("index_desc_char", "str", "custom: Zeichen der Folgezeilen", "z. B. |. Leer = eingerückte Zeilen.", 0, 1),
        ("index_wrap", "int", "Lange Zeilen umbrechen bei", "Zeichen.", 20, 60),
        ("index_update", "bool", "Vorhandene Beschreibungen aus der Liste aktualisieren", "Gilt beim Einlesen.", 0, 0),
        ("index_delete", "bool", "Eingelesene Liste wegräumen", "Nach data/backups, erst wenn alle Dateien eingetragen sind.", 0, 0),
        ("import_uploader", "str", "Uploader beim Einlesen", "Name eines Benutzers. Leer = der Sysop.", 0, 30),
        ("import_no_desc", "str", "Text ohne Beschreibung", "Wird eingetragen, wenn nichts gefunden wird. Leer = keine Beschreibung.", 0, 60),
        ("import_ignore", "globs", "Beim Einlesen ignorieren", "Dateinamen oder Muster mit * und ?, durch Komma getrennt.", 0, 0),
        ("archivers", "lines", "Externe Entpacker", "Je Zeile: endungen | anzeigen | entpacken | eine Datei holen, mit {archive}, {dir}, {member}. ZIP und TAR gehen ohne Programm. Diese Befehle werden auf diesem Rechner ausgeführt.", 0, 0),
        ("extract_max_mb", "int", "Entpacken: höchstens MB", "", 1, 100000),
        ("extract_max_files", "int", "Entpacken: höchstens Dateien", "", 1, 100000),
        ("extract_max_ratio", "int", "Entpacken: höchstes Größenverhältnis", "Entpackt geteilt durch gepackt; schützt vor Zip-Bomben.", 2, 10000),
        ("scan_command", "str", "Virenscanner-Befehl", "Optional, z. B. clamscan --no-summary {file}. Leer = aus. Schlägt er fehl, wird die Datei abgelehnt.", 0, 300),
        ("sz_path", "str", "Pfad zu sz (Zmodem senden)", "Leer = automatisch im PATH suchen.", 0, 300),
        ("rz_path", "str", "Pfad zu rz (Zmodem empfangen)", "Leer = automatisch im PATH suchen.", 0, 300),
    ]),
    ("Sicherung & Wartung", [
        ("log_level", "str", "Protokoll-Stufe", "warning (nur Wichtiges), info (Standard) oder debug (sehr ausführlich). Gilt nach einem Neustart.", 4, 7),
        ("log_max_kb", "int", "Protokoll: Größe je Datei (KB)", "Bei dieser Größe beginnt die nächste Datei. Standard 1000.", 100, 100000),
        ("log_keep", "int", "Protokoll: alte Dateien behalten", "Standard 5. Auf dem Raspberry Pi mit kleiner SD-Karte lieber wenige.", 1, 50),
        ("backup_time", "time", "Tägliche Sicherung um", "HH:MM, leer = aus.", 0, 0),
        ("cleanup_time", "time", "Tägliche Wartung um", "HH:MM, leer = aus.", 0, 0),
        ("backup_keep", "int", "Sicherungen behalten", "", 1, 1000),
        ("backup_files", "bool", "Dateibereiche mitsichern", "Macht die Sicherung größer.", 0, 0),
        ("backup_target", "str", "Zweites Sicherungsziel", "Ordner auf USB-Stick, externer Platte, Netzlaufwerk oder Cloud-Ordner. Am besten im Bereich „Sicherung“ auswählen. Leer = keins.", 0, 400),
        ("backup_mirror", "bool", "Dateibereiche ins zweite Ziel abgleichen", "Kopiert nur neue und geänderte Dateien, löscht dort nichts.", 0, 0),
        ("backup_command", "str", "Befehl nach der Sicherung", "Ohne Shell; {file} wird durch das Archiv ersetzt, z. B. rclone copy {file} cloud:bbs. Leer = keiner.", 0, 400),
        ("keep_calls_days", "int", "Anrufprotokoll behalten (Tage)", "", 1, 36500),
        ("files_by_name", "bool", "Dateilisten nach Namen sortieren", "Sonst in der Reihenfolge des Eingangs.", 0, 0),
        ("massupload_time", "time", "Mass-Upload täglich um", "Neue Dateien aus den Bereichsordnern eintragen. HH:MM, leer = aus.", 0, 0),
        ("purge_time", "time", "Tägliche Bereinigung um", "Alte Nachrichten, inaktive und abgelaufene Konten. HH:MM, leer = aus.", 0, 0),
        ("msg_max_messages", "int", "Nachrichten pro Bereich (Standard)", "0 = unbegrenzt. Jeder Bereich kann einen eigenen Wert haben.", 0, 1000000),
        ("msg_max_age_days", "int", "Höchstalter von Nachrichten in Tagen (Standard)", "0 = unbegrenzt. Noch nicht an FidoNet gesendete Nachrichten bleiben immer.", 0, 36500),
        ("purge_inactive_days", "int", "Konten ohne Anruf löschen nach (Tagen)", "0 = nie. Stufe 200+ und Systemkonten nie.", 0, 36500),
        ("purge_inactive_below_level", "int", "…nur Konten unter Stufe", "Zum Beispiel 100: höhere Stufen bleiben verschont.", 1, 255),
        ("new_user_expire_days", "int", "Neue Konten laufen ab nach (Tagen)", "0 = nie. Probezeit: danach gilt die Stufe unten.", 0, 36500),
        ("new_user_expire_to", "int", "Stufe nach Ablauf", "", 0, 199),
    ]),
    ("Zugänge", [
        ("binkp_timeout", "int", "BinkP: Zeit ohne Daten (Sekunden)", "Danach wird eine Netzpost-Sitzung abgebrochen. Für langsame Gegenstellen erhöhen. Standard 60.", 10, 600),
        ("binkp_session_minutes", "int", "BinkP: längste Sitzung (Minuten)", "Standard 15.", 1, 240),
        ("tls_port", "port", "Telnet über TLS", "0 = aus. Braucht Zertifikat (Reiter Werkzeuge).", 0, 65535),
        ("tls_cert", "str", "TLS-Zertifikat", "Pfad relativ zur Instanz oder absolut.", 1, 300),
        ("tls_key", "str", "TLS-Schlüssel", "", 1, 300),
        ("ssh_port", "port", "SSH", "0 = aus. Braucht das Python-Paket asyncssh.", 0, 65535),
        ("web_port", "port", "Web-Terminal und Dashboard", "0 = aus.", 0, 65535),
        ("local_login", "bool", "Lokaler Login", "Erlaubt den Befehl „local“ und den Knopf „Lokal anrufen“: Anmeldung ohne Passwort, aber nur von diesem Rechner und mit einem einmaligen Ticket.", 0, 0),
        ("web_host", "str", "Web-Adresse", "127.0.0.1 = nur lokal. Für Zugriff von außen nur hinter einem Reverse-Proxy mit TLS.", 1, 100),
        ("web_tls", "bool", "Web über HTTPS", "Nutzt tls_cert und tls_key.", 0, 0),
        ("web_terminal", "bool", "Web-Terminal erlauben", "", 0, 0),
        ("web_admin", "bool", "Web-Dashboard erlauben", "", 0, 0),
        ("nntp_port", "port", "NNTP für Newsreader", "0 = aus.", 0, 65535),
        ("nntp_host", "str", "NNTP-Adresse", "", 1, 100),
        ("nntp_tls", "bool", "NNTP über TLS", "Anmeldung nur über TLS oder lokal.", 0, 0),
        ("nntp_anonymous", "bool", "NNTP ohne Anmeldung lesen", "Öffentliche Bereiche.", 0, 0),
        ("smtp_port", "port", "SMTP-Empfang", "0 = aus. Mails an handle@Domain landen in der privaten Post.", 0, 65535),
        ("smtp_host", "str", "SMTP-Adresse", "", 1, 100),
        ("smtp_max_kb", "int", "Größte Mail (KB)", "", 1, 100000),
        ("pop3_port", "port", "POP3 für Mailprogramme", "0 = aus. Private Post abholen; Anmeldung nur über TLS oder lokal.", 0, 65535),
        ("pop3_host", "str", "POP3-Adresse", "", 1, 100),
        ("pop3_tls", "bool", "POP3 über TLS", "Braucht das Zertifikat.", 0, 0),
        ("ftp_port", "port", "FTP für Dateien und QWK", "0 = aus. Anmeldung nur über TLS oder lokal.", 0, 65535),
        ("ftp_host", "str", "FTP-Adresse", "", 1, 100),
        ("ftp_tls", "bool", "FTP über TLS (implizit)", "Braucht das Zertifikat.", 0, 0),
        ("ftp_pasv_min", "int", "FTP-Datenports von", "Für die Firewall; 0 = beliebig.", 0, 65535),
        ("ftp_pasv_max", "int", "FTP-Datenports bis", "", 0, 65535),
        ("qwk_net_accounts", "list", "QWK-Netz: Konten anderer BBSen", "Ihre Nachrichten behalten den Absender als Name@Konto.", 0, 0),
    ]),
    ("E-Mail", [
        ("gateway_domain", "str", "Gateway-Domain", "Für Adressen handle@Domain und Message-IDs.", 1, 200),
        ("relay_host", "str", "SMTP-Relay für Versand", "Leer = Versand aus.", 0, 200),
        ("relay_port", "port", "Relay-Port", "", 1, 65535),
        ("relay_user", "str", "Relay-Benutzer", "", 0, 200),
        ("relay_password", "secret", "Relay-Passwort", "Steht im Klartext in bbs.json (nur für den Besitzer lesbar, Rechte 600). Am besten ein eigenes Postfach mit App-Passwort.", 0, 200),
        ("relay_from", "str", "Absenderadresse", "z. B. bbs@example.org", 0, 200),
        ("relay_starttls", "bool", "STARTTLS nutzen", "", 0, 0),
        ("email_level", "int", "Mindeststufe zum Senden", "", 0, 255),
        ("email_daily", "int", "Mails pro Benutzer und Tag", "", 0, 1000),
    ]),
    ("Sonstiges", [
        ("update_check", "bool", "Auf neue Versionen hinweisen", "Die Steuer-Oberfläche fragt höchstens alle 12 Stunden bei GitHub nach der neuesten Version (anonym, ohne Daten der BBS). Es wird nichts geladen oder installiert.", 0, 0),
        ("qwk_id", "str", "QWK-BBS-ID", "Bis zu 8 Zeichen A–Z/0–9, leer = aus dem Namen.", 0, 8),
        ("qwk_max_messages", "int", "QWK: Nachrichten pro Paket", "", 1, 100000),
        ("spy_enabled", "bool", "Sysops dürfen zusehen", "Wird im Audit-Log festgehalten. Auf öffentlichen Boxen in die Nutzungsbedingungen schreiben.", 0, 0),
        ("spy_takeover", "bool", "…und für den Anrufer tippen", "Der Anrufer wird dabei informiert.", 0, 0),
        ("plugins_enabled", "list", "Aktive Plugins", "Namen durch Komma getrennt, z. B. hello, quote. Plugins laufen mit allen Rechten der BBS.", 0, 0),
    ]),
]
FIELDS = {f[0]: f for _, fs in GROUPS for f in fs}
PORT_KEYS = ["port", "tls_port", "ssh_port", "web_port", "nntp_port", "smtp_port", "pop3_port", "ftp_port"]
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

DOORS_DEFAULT = "[]\n"
IP_DEFAULT_BLACK = "# Gesperrte Adressen und Netze, je Zeile eine, z. B.:\n# 203.0.113.7\n# 198.51.100.0/24\n"
TAGLINE_DEFAULT = "# Taglines: ein Spruch pro Zeile, höchstens 70 Zeichen.\n"
EVENTS_DEFAULT = "[]\n"
BAN_DEFAULT_NAMES = "# Gesperrte Benutzernamen als Muster (* und ?), ein Muster pro Zeile, z. B.:\n# sysop*\n# *admin*\n"
BAN_DEFAULT_EMAILS = "# Gesperrte E-Mail-Adressen als Muster, ein Muster pro Zeile, z. B.:\n# *@mailinator.com\n"
IP_DEFAULT_WHITE = "# Immer erlaubte Adressen und Netze (nie gesperrt, keine Grenze pro IP), z. B.:\n# 192.168.1.0/24\n"
FTN_DEFAULT = json.dumps({"enabled": False, "address": "2:240/9999", "origin": "Meine Box", "binkp_port": 24554,
                          "links": [], "areas": {}}, indent=2, ensure_ascii=False) + "\n"


class ValidationError(Exception):
    def __init__(self, errors: Dict[str, str]):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


log = logging.getLogger("phosphor.gui")


def area_choices(state) -> Dict[str, Any]:
    """Auswahllisten für die Einstellungen; ohne (lesbare) Datenbank leer, dann bleibt es beim Textfeld."""
    if not state.initialised():
        return {}
    try:
        from .gui_admin import Data
        return Data(state.base).area_choices()
    except Exception:
        log.exception("Auswahllisten")
        return {}


# Lange Gruppen der Einstellungen in Reiter geteilt, höchstens zwölf Felder je Reiter (Test test_phase142)
SUBTABS = {
    "Grundlagen": [
        ("BBS", "bbs_name bbs_location sysop_name host port max_nodes max_per_ip"),
        ("Darstellung", "theme themes ask_theme bar_color msg_new_mark detect_terminal"),
        ("Sysop-Ruf", "page_hours page_bell page_wait_minutes"),
        ("Feiertage", "holiday_screens holiday_days"),
        ("Dateimeldung", "filenews_days filenews_boards filenews_areas filenews_lang"),
        ("Werbetext", "ad_days ad_subject ad_art ad_boards ad_art_boards ad_text"),
    ],
    "Benutzer & Anmeldung": [
        ("Registrierung", "allow_new_users new_user_level new_user_groups min_age newuser_password system_password notify_sysop_new_user welcome_mail"),
        ("Fragen", "reg_fields reg_required reg_question1 reg_question2 reg_question3"),
        ("Passwörter", "min_password pw_require_upper pw_require_digit pw_require_symbol pw_max_age_days password_reset"),
        ("E-Mail-Berichte", "report_email notify_email_new_user report_days"),
        ("Push-Meldungen", "ntfy_url push_login push_new_user push_page"),
        ("E-Mail-Prüfung", "email_verify verify_level verify_minutes verify_daily"),
        ("Anmelden", "matrix_login start_menu mouse max_logins_per_user login_attempts idle_timeout login_timeout ftp_anonymous"),
        ("Sperren", "dnsbl block_countries ban_after_fails ban_minutes conn_ban_count conn_ban_window ban_command"),
        ("Aufstieg", "promote_enabled promote_max points_enabled points_daily_max"),
        ("Punkte", "points_call points_time points_read points_download points_post points_upload points_oneliner points_vote points_door"),
    ],
    "Limits & Ratios": [
        ("Limits", "daily_minutes daily_download_mb daily_messages timebank_max_minutes fse_enabled signature_lines"),
        ("Ratios", "ratio_enabled ratio_factor ratio_start_mb"),
        ("BBS-Liste", "bbslist_level bbslist_dial bbslist_dial_level bbslist_approval"),
    ],
    "Dateien": [
        ("Hochladen", "file_max_mb upload_min_free_mb upload_approval desc_colors ansi_post_users netbox_show files_dir file_roots echo_subscribed scan_command sz_path rz_path"),
        ("Beschreibungen", "desc_sources desc_audio index_files index_format index_desc_first index_desc_char index_wrap index_update index_delete import_uploader import_no_desc import_ignore"),
        ("Entpacken", "import_check_zip archivers extract_max_mb extract_max_files extract_max_ratio"),
    ],
    "Sicherung & Wartung": [
        ("Sicherung", "backup_time backup_keep backup_files backup_target backup_mirror backup_command"),
        ("Wartung", "cleanup_time keep_calls_days files_by_name massupload_time"),
        ("Bereinigung", "purge_time msg_max_messages msg_max_age_days purge_inactive_days purge_inactive_below_level new_user_expire_days new_user_expire_to"),
        ("Protokoll", "log_level log_max_kb log_keep"),
    ],
    "Zugänge": [
        ("Telnet und SSH", "tls_port tls_cert tls_key ssh_port local_login qwk_net_accounts"),
        ("Web", "web_port web_host web_tls web_terminal web_admin"),
        ("News und Mail", "nntp_port nntp_host nntp_tls nntp_anonymous smtp_port smtp_host smtp_max_kb pop3_port pop3_host pop3_tls"),
        ("FTP", "ftp_port ftp_host ftp_tls ftp_pasv_min ftp_pasv_max"),
        ("BinkP", "binkp_timeout binkp_session_minutes"),
    ],
}


def available_languages(base: Optional[Path] = None) -> List[str]:
    """Eingebaute Sprachen, mit `base` auch die eigenen der Instanz."""
    langs = {p.stem for p in (THEMES / "default" / "lang").glob("*.json")} or {"en", "de"}
    if base is not None:
        langs |= {p.stem for p in (Path(base) / "lang").glob("*.json")}
    return sorted(langs)


def validate_config(values: Dict[str, Any], base: Config, instance: Optional[Path] = None) -> Config:
    """Prüft und wandelt Eingaben; liefert eine neue Config oder wirft ValidationError."""
    errors: Dict[str, str] = {}
    data = asdict(base)
    langs_ok = available_languages(instance)
    for key, kind, label, _help, lo, hi in (f for _, fs in GROUPS for f in fs):
        if key not in values:
            continue
        v = values[key]
        try:
            if kind in ("bool",):
                if not isinstance(v, bool):
                    raise ValueError("Ja oder Nein erwartet")
            elif kind in ("int", "port"):
                if isinstance(v, bool) or (isinstance(v, str) and not v.strip().lstrip("-").isdigit()) \
                        or not isinstance(v, (int, str)):
                    raise ValueError("Ganze Zahl erwartet")
                v = int(v)
                if not lo <= v <= hi:
                    raise ValueError("Wert zwischen %d und %d erwartet" % (lo, hi))
            elif kind in ("str", "secret"):
                if not isinstance(v, str):
                    raise ValueError("Text erwartet")
                v = v.strip() if kind == "str" else v
                if any(ord(c) < 32 for c in v):
                    raise ValueError("Steuerzeichen sind nicht erlaubt")
                if not lo <= len(v) <= hi:
                    raise ValueError("Länge zwischen %d und %d erwartet" % (lo, hi) if lo else "Höchstens %d Zeichen" % hi)
                if key == "qwk_id" and not re.fullmatch(r"[A-Z0-9]{0,8}", v):
                    raise ValueError("Nur A–Z und 0–9, bis zu 8 Zeichen")
                if key == "page_hours" and v and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d-([01]?\d|2[0-3]):[0-5]\d", v):
                    raise ValueError("Format HH:MM-HH:MM oder leer")
                if key == "bar_color" and v:
                    from .barcolor import resolve
                    if resolve(v) is None:
                        raise ValueError("Ein Name (blue, cyan, green, red, magenta, brown, gray, black) oder ein Code wie |17|15")
                if key == "theme" and not re.fullmatch(r"[A-Za-z0-9_.-]+", v):
                    raise ValueError("Nur Buchstaben, Ziffern, _ . -")
                if key == "ntfy_url" and v and not re.fullmatch(r"https?://[^\s]+/[^\s]+", v):
                    raise ValueError("Volle Adresse mit Thema erwartet, z. B. https://ntfy.sh/thema")
                if key in ("relay_from", "report_email") and v and not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", v):
                    raise ValueError("Keine gültige E-Mail-Adresse")
            elif kind == "text":
                if not isinstance(v, str):
                    raise ValueError("Text erwartet")
                v = v.replace("\r\n", "\n").replace("\r", "\n").rstrip()
                if any(ord(c) < 32 and c not in "\n\t" for c in v):
                    raise ValueError("Steuerzeichen sind nicht erlaubt")
                if len(v) > hi:
                    raise ValueError("Höchstens %d Zeichen" % hi)
            elif kind == "time":
                if not isinstance(v, str) or (v.strip() and not TIME_RE.match(v.strip())):
                    raise ValueError("Format HH:MM (z. B. 03:30) oder leer")
                v = v.strip()
            elif kind == "lang":
                if v not in langs_ok:
                    raise ValueError("Unbekannte Sprache (vorhanden: %s)" % ", ".join(langs_ok))
            elif kind == "langs":
                if not isinstance(v, list) or not v or any(x not in langs_ok for x in v):
                    raise ValueError("Mindestens eine Sprache aus: %s" % ", ".join(langs_ok))
                v = list(dict.fromkeys(v))
            elif kind == "lines":
                if isinstance(v, str):
                    v = [x.strip() for x in v.splitlines() if x.strip()]
                if not isinstance(v, list) or any(not isinstance(x, str) or len(x) > 500 for x in v):
                    raise ValueError("Eine Zeile je Entpacker")
                from .archives import parse_archivers
                parse_archivers(v)
            elif kind == "globs":
                if isinstance(v, str):
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if not isinstance(v, list) or any(not isinstance(x, str) or len(x) > 80 or "/" in x or not x.isprintable() for x in v):
                    raise ValueError("Dateinamen oder Muster ohne /, durch Komma getrennt")
            elif kind == "paths":
                if isinstance(v, str):
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if not isinstance(v, list) or any(not isinstance(x, str) or len(x) > 400 or any(ord(c) < 32 for c in x) for x in v):
                    raise ValueError("Ordnerpfade, durch Komma getrennt")
                if any(not os.path.isabs(os.path.expanduser(x)) for x in v):
                    raise ValueError("Bitte vollständige Pfade angeben (beginnend mit / oder ~).")
            elif kind == "list":
                if isinstance(v, str):
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if not isinstance(v, list) or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in v):
                    raise ValueError("Namen aus Buchstaben, Ziffern, _ . -, durch Komma getrennt")
                if key == "desc_sources":
                    from .descriptions import SOURCES
                    bad = [x for x in v if x not in SOURCES]
                    if bad:
                        raise ValueError("Unbekannt: %s. Erlaubt: %s" % (", ".join(bad), ", ".join(SOURCES)))
                if key in ("reg_fields", "reg_required"):
                    from .profile import FIELDS as _FIELDS
                    from .profile import PREFS as _PREFS
                    if key == "reg_fields":
                        _FIELDS = dict(_FIELDS, **{p: None for p in _PREFS})
                    bad = [x for x in v if x not in _FIELDS]
                    if bad:
                        raise ValueError("Unbekannt: %s. Erlaubt: %s" % (", ".join(bad), ", ".join(_FIELDS)))
            data[key] = v
        except ValueError as exc:
            errors[key] = str(exc)
    if "index_format" not in errors:
        from .indexfile import FORMATS
        if data["index_format"] not in FORMATS:
            errors["index_format"] = "Erlaubt: %s" % ", ".join(FORMATS)
    if not errors:
        if data["default_lang"] not in data["languages"]:
            errors["default_lang"] = "Die Standardsprache muss unter den angebotenen Sprachen sein"
        seen: Dict[int, str] = {}
        for k in PORT_KEYS:
            p = data[k]
            if p:
                if p in seen:
                    errors[k] = "Port %d ist schon für %s vergeben" % (p, FIELDS[seen[p]][2])
                seen[p] = seen.get(p, k)
    if errors:
        raise ValidationError(errors)
    return Config(**data)


# --- Prozesssteuerung -----------------------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


UI_LANGS = ("de", "en")


def saved_ui_lang(base: Path) -> str:
    """Zuletzt gewählte Sprache der Oberfläche, sonst leer."""
    try:
        lang = (base / "data" / "gui.lang").read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return ""
    return lang if lang in UI_LANGS else ""


def _process_started(pid: int) -> Optional[int]:
    """Startzeit eines Prozesses (Unix-Zeit) aus /proc. None, wo es kein /proc gibt."""
    try:
        stat = Path("/proc/%d/stat" % pid).read_text()
        ticks = int(stat.rsplit(")", 1)[1].split()[19])
        boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines() if line.startswith("btime "))
        return boot + ticks // os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def _looks_like_bbs(pid: int) -> bool:
    """Schutz vor wiederverwendeten PIDs: nur beenden, was wirklich nach 'phosphor run' aussieht."""
    if os.name == "nt":
        return True                              # keine einfache Abfrage der Kommandozeile ohne Zusatzwerkzeuge
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    except OSError:
        return False
    return "phosphor" in cmd and " run" in cmd


class BBSProcess:
    def __init__(self, base: Path):
        # Immer ein absoluter Pfad: Die BBS läuft mit dem Instanz-Ordner als Arbeitsverzeichnis (cwd), ein relatives
        # `--dir instance` würde dort als `instance/instance` gesucht („Keine Konfiguration in instance“).
        self.base = Path(base).resolve()
        self.proc: Optional[subprocess.Popen] = None
        self.lock = threading.Lock()

    @property
    def pidfile(self) -> Path:
        return self.base / "data" / "gui.pid"

    def _read_pidfile(self) -> Optional[Dict[str, Any]]:
        try:
            return json.loads(self.pidfile.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def status(self) -> Dict[str, Any]:
        if self.proc is not None:
            if self.proc.poll() is None:
                info = self._read_pidfile() or {}
                return {"running": True, "pid": self.proc.pid, "since": info.get("since")}
            self.proc = None
        info = self._read_pidfile()
        if info and _pid_alive(int(info.get("pid", 0))) and _looks_like_bbs(int(info["pid"])):
            return {"running": True, "pid": int(info["pid"]), "since": info.get("since")}
        if info:
            try:
                self.pidfile.unlink()
            except OSError:
                pass
        if self.service():
            pid = service.main_pid()
            if pid > 0 and _pid_alive(pid):
                return {"running": True, "pid": pid, "since": _process_started(pid), "service": True}
        return {"running": False, "pid": None, "since": None}

    def service(self) -> bool:
        """Läuft die BBS dieser Instanz als systemd-Dienst? Dann steuert die Oberfläche den Dienst statt eines eigenen Prozesses."""
        return service.manages(self.base)

    def _service_do(self, action: str) -> None:
        ok, message = service.control(action)
        if not ok:
            raise RuntimeError(message)

    def restart(self, cfg: Config) -> Dict[str, Any]:
        if self.service() and self.proc is None:
            with self.lock:
                self._service_do("restart")
            time.sleep(1.5)
            return self.status()
        self.stop()
        return self.start(cfg)

    def start(self, cfg: Config) -> Dict[str, Any]:
        with self.lock:
            if self.status()["running"]:
                raise RuntimeError("Die BBS läuft bereits.")
            if self.service():
                self._service_do("start")
                time.sleep(1.5)
                return self.status()
            busy = port_conflicts(cfg)
            if busy:
                raise RuntimeError("Diese Ports sind schon belegt: " + ", ".join("%s (%d)" % (n, p) for n, p in busy))
            logdir = self.base / "data" / "logs"
            logdir.mkdir(parents=True, exist_ok=True)
            open(logdir / "run.out", "wb").close()             # je Start leer, danach nur anhängen (damit Leeren wirkt)
            out = open(logdir / "run.out", "ab")
            env = dict(os.environ, PYTHONUNBUFFERED="1", PHOSPHOR_RUN_OUT="1", PYTHONPATH=str(Path(__file__).resolve().parent.parent))
            env.pop("PHOSPHOR_SYSOP_PASSWORD", None)
            kwargs: Dict[str, Any] = {}
            if os.name == "nt":
                kwargs["creationflags"] = 0x00000200 | 0x00000008          # NEW_PROCESS_GROUP | DETACHED_PROCESS
            else:
                kwargs["start_new_session"] = True
                kwargs["preexec_fn"] = lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)
            self.proc = subprocess.Popen([sys.executable, "-m", "phosphor", "run", "--dir", str(self.base)],
                                         stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                         env=env, cwd=str(self.base), **kwargs)
            out.close()
            self.pidfile.parent.mkdir(parents=True, exist_ok=True)
            self.pidfile.write_text(json.dumps({"pid": self.proc.pid, "since": int(time.time())}), encoding="utf-8")
            time.sleep(1.2)                       # kurz prüfen, ob sie sofort wieder ausgestiegen ist
            if self.proc.poll() is not None:
                code = self.proc.returncode
                self.proc = None
                raise RuntimeError("Die BBS ist sofort beendet (Code %s). Siehe Reiter Protokoll." % code)
            return self.status()

    def stop(self) -> Dict[str, Any]:
        with self.lock:
            st = self.status()
            if not st["running"]:
                return st
            pid = st["pid"]
            if st.get("service"):
                self._service_do("stop")
                end = time.time() + 10
                while time.time() < end and _pid_alive(pid):
                    time.sleep(0.2)
                return self.status()
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T"], capture_output=True)
            else:
                for sig, wait in ((signal.SIGINT, 8), (signal.SIGTERM, 4), (signal.SIGKILL, 2)):
                    try:
                        os.kill(pid, sig)
                    except ProcessLookupError:
                        break
                    end = time.time() + wait
                    while time.time() < end:
                        if self.proc is not None and self.proc.poll() is not None:
                            break
                        if self.proc is None and not _pid_alive(pid):
                            break
                        time.sleep(0.2)
                    else:
                        continue
                    break
            if self.proc is not None:
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
            self.proc = None
            try:
                self.pidfile.unlink()
            except OSError:
                pass
            return self.status()


def free_port(host: str, start: int = 8080, end: int = 8099) -> int:
    """Ersten freien Port im Bereich suchen (für das Web-Terminal, das sich nur lokal einschalten lässt)."""
    for port in range(start, end + 1):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((host if host not in ("", "0.0.0.0") else "127.0.0.1", port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError("Kein freier Port zwischen %d und %d für das Web-Terminal." % (start, end))


def wait_for_port(port: int, seconds: float = 6.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def port_conflicts(cfg: Config) -> List[Tuple[str, int]]:
    """Liefert Ports, die sich nicht belegen lassen (läuft schon etwas darauf?)."""
    busy = []
    hosts = {"port": cfg.host, "tls_port": cfg.host, "ssh_port": cfg.host, "web_port": cfg.web_host,
             "nntp_port": cfg.nntp_host, "smtp_port": cfg.smtp_host, "pop3_port": cfg.pop3_host, "ftp_port": cfg.ftp_host}
    for key in PORT_KEYS:
        port = getattr(cfg, key)
        if not port:
            continue
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((hosts[key], port))
            except OSError as exc:
                if getattr(exc, "errno", None) in (98, 48, 10048, 13):
                    busy.append((FIELDS[key][2], port))
        finally:
            s.close()
    return busy


LOG_FIXED = {"bbs": "bbs.log", "audit": "audit.log", "run": "run.out", "fidopoll": "fidopoll.log"}
LOG_SUFFIX = (".log", ".out")


def log_files(base: Path) -> Dict[str, Path]:
    """Alle Protokolldateien der Instanz: die festen vier, dazu jede *.log und *.out in data, config, logs und den Door-Ordnern.
    Der Schlüssel ist der Pfad relativ zur Instanz; nur was hier steht, darf gelesen werden."""
    out: Dict[str, Path] = {k: base / "data" / "logs" / v for k, v in LOG_FIXED.items()}
    fixed = {p.resolve() for p in out.values()}
    root = base.resolve()
    for sub, depth in (("data", 2), ("config", 1), ("logs", 1), ("doors", 4), ("", 0)):
        top = base / sub if sub else base
        if not top.is_dir():
            continue
        for dirpath, dirs, names in os.walk(top):
            level = len(Path(dirpath).relative_to(top).parts)
            dirs[:] = [] if level >= depth else [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            for n in sorted(names):
                p = Path(dirpath) / n
                if not n.lower().endswith(LOG_SUFFIX) or p.is_symlink():
                    continue
                try:
                    r = p.resolve()
                    r.relative_to(root)
                except (OSError, ValueError):
                    continue
                if r in fixed:
                    continue
                out[r.relative_to(root).as_posix()] = p
                fixed.add(r)
                if len(out) > 300:
                    return out
    return out


def tail(path: Path, lines: int = 200, max_bytes: int = 64 * 1024) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read()
    except OSError:
        return ""
    return "\n".join(data.decode("utf-8", "replace").splitlines()[-lines:])


def run_cli(base: Path, args: List[str], env_extra: Optional[Dict[str, str]] = None, timeout: int = 120) -> Tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent), PYTHONUNBUFFERED="1")
    env.update(env_extra or {})
    try:
        r = subprocess.run([sys.executable, "-m", "phosphor"] + args, capture_output=True, text=True, env=env,
                           stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 1, "Zeitüberschreitung."
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            path.with_suffix(path.suffix + ".bak").write_bytes(path.read_bytes())
        except OSError:
            pass
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def validate_ftn(text: str) -> str:
    from .ftn import FtnConfig
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError("Kein gültiges JSON: %s" % exc)
    if not isinstance(data, dict):
        raise ValueError("Die Datei muss ein JSON-Objekt sein ({ ... }).")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ftn.json"
        p.write_text(text, encoding="utf-8")
        try:
            FtnConfig.load(p)
        except Exception as exc:                           # Adressfehler, fehlende Felder usw.
            raise ValueError("Inhalt nicht lesbar (%s: %s). Prüfe address, links[].address und Zahlenfelder."
                             % (type(exc).__name__, exc))
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def validate_iplist(text: str) -> str:
    """Zeilen prüfen: Adresse oder Netz, optional mit Kommentar. Fehler nennen die Zeile."""
    from .iplists import MAX_ENTRIES, parse_entry
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    count = 0
    for n, line in enumerate(lines, 1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        count += 1
        if count > MAX_ENTRIES:
            raise ValueError("Mehr als %d Einträge." % MAX_ENTRIES)
        try:
            parse_entry(body)
        except ValueError:
            raise ValueError("Zeile %d: „%s“ ist keine gültige Adresse und kein gültiges Netz." % (n, body[:40]))
    return "\n".join(lines).rstrip("\n") + "\n"


def validate_banlist(text: str) -> str:
    """Muster prüfen (nicht leer, nicht nur `*`, höchstens 100 Zeichen); Fehler nennen die Zeile."""
    from .banlist import MAX_PATTERNS, parse_pattern
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    count = 0
    for n, line in enumerate(lines, 1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        count += 1
        if count > MAX_PATTERNS:
            raise ValueError("Mehr als %d Muster." % MAX_PATTERNS)
        try:
            parse_pattern(body)
        except ValueError as exc:
            raise ValueError("Zeile %d: „%s“ ist nicht brauchbar (%s)." % (n, body[:40], exc))
    return "\n".join(lines).rstrip("\n") + "\n"


def validate_doors(text: str) -> str:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError("Kein gültiges JSON: %s" % exc)
    if not isinstance(data, list):
        raise ValueError("Die Datei muss eine Liste sein ([ ... ]).")
    for i, d in enumerate(data, 1):
        if not isinstance(d, dict):
            raise ValueError("Eintrag %d ist kein Objekt." % i)
        if not str(d.get("key", "")).isalnum():
            raise ValueError("Eintrag %d: key muss aus Buchstaben/Ziffern bestehen." % i)
        if not d.get("name"):
            raise ValueError("Eintrag %d: name fehlt." % i)
        from .doors import door_problem
        if door_problem(d):
            raise ValueError("Eintrag %d: %s" % (i, door_problem(d)))
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# --- HTTP -----------------------------------------------------------------------------------------------------
class GuiState:
    def __init__(self, base: Path, token: str, port: int):
        self.base = Path(base).resolve()                      # absolut, siehe BBSProcess
        self.token = token
        self.port = port
        self.bbs = BBSProcess(self.base)
        self.data = Data(self.base)
        self.lock = threading.Lock()                 # serialisiert Konfigurationsänderungen
        self.checker = updatecheck.Checker(__version__, lambda: self.load_config().update_check)

    @property
    def cfg_path(self) -> Path:
        return self.base / "config" / "bbs.json"

    def initialised(self) -> bool:
        return self.cfg_path.exists()

    def load_config(self) -> Config:
        return Config.load(self.cfg_path) if self.initialised() else Config()


def make_handler(state: GuiState):
    class Handler(BaseHTTPRequestHandler):
        server_version = "PhosphorGUI"
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):                   # kein Zugriffsprotokoll auf der Konsole
            pass

        # -- Hilfen
        def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: Any, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in ("127.0.0.1:%d" % state.port, "localhost:%d" % state.port)

        def _authorised(self, query: Dict[str, List[str]]) -> bool:
            tok = self.headers.get("X-Token") or (query.get("t") or [""])[0]
            return bool(tok) and secrets.compare_digest(tok, state.token)

        def _body(self) -> Dict[str, Any]:
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                raise ValueError("JSON erwartet")
            n = int(self.headers.get("Content-Length") or 0)
            limit = 3 * 1024 * 1024 if self.path == "/api/op/plugin_install" else MAX_BODY
            if n > limit:
                raise ValueError("Anfrage zu groß")
            data = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("JSON-Objekt erwartet")
            return data

        def _guard(self, post: bool) -> Optional[Tuple[str, Dict[str, List[str]]]]:
            if not self._host_ok():
                self._json({"error": "Host nicht erlaubt"}, 403)
                return None
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if not self._authorised(q):
                self._json({"error": "Nicht angemeldet. Öffne die Adresse, die beim Start angezeigt wurde."}, 401)
                return None
            if post:
                origin = self.headers.get("Origin")
                if origin and origin not in ("http://127.0.0.1:%d" % state.port, "http://localhost:%d" % state.port):
                    self._json({"error": "Origin nicht erlaubt"}, 403)
                    return None
            return u.path, q

        # -- Zugriffe
        def do_GET(self) -> None:
            g = self._guard(False)
            if not g:
                return
            path, q = g
            try:
                if path == "/":
                    page = (STATIC / "index.html").read_bytes()
                    lang = saved_ui_lang(state.base)
                    if lang:        # die Wahl steckt in der Seite: ein App-Fenster behält nichts im Browserspeicher
                        page = page.replace(b'<html lang="de">', b'<html lang="de" data-uilang="%s">' % lang.encode(), 1)
                    self._send(200, page, "text/html; charset=utf-8")
                elif path in ("/i18n/en.json",):
                    self._send(200, (STATIC / "i18n" / "en.json").read_bytes(), "application/json; charset=utf-8")
                elif path == "/api/progress":
                    self._json(dict(state.data.progress))
                elif path == "/api/state":
                    self._json(self.api_state())
                elif path == "/api/file":
                    self._json(self.api_file_get((q.get("name") or [""])[0]))
                elif path == "/api/manual":
                    from . import manual
                    page_id, query, lang = ((q.get(k) or [""])[0] for k in ("page", "q", "lang"))
                    lang = lang or "de"
                    if page_id:
                        self._json({"id": page_id, "html": manual.to_html(manual.page(page_id, lang))})
                    else:
                        self._json({"pages": manual.search(query, lang) if query else manual.pages(lang)})
                elif path == "/api/backupinfo":
                    self._json(self.api_backupinfo())
                elif path == "/api/backup/download":
                    self._download((q.get("name") or [""])[0])
                elif path == "/api/loglist":
                    self._json(self.api_loglist())
                elif path == "/api/log":
                    self._json(self.api_log((q.get("name") or ["bbs"])[0], (q.get("q") or [""])[0],
                                            (q.get("lines") or ["200"])[0], (q.get("old") or ["0"])[0]))
                elif path.startswith("/api/q/"):
                    args = {k: v[0] for k, v in q.items() if k != "t"}
                    if "id" in args:
                        args["id"] = int(args["id"])
                    self._json(state.data.read(path[len("/api/q/"):], args))
                else:
                    self._json({"error": "Nicht gefunden"}, 404)
            except sqlite3.Error as exc:
                self._json({"error": "Datenbankfehler: %s" % exc}, 503)
            except (ValueError, OSError, TypeError) as exc:
                self._json({"error": str(exc) if not isinstance(exc, TypeError) else "Ungültige Anfrage"}, 400)

        def do_POST(self) -> None:
            g = self._guard(True)
            if not g:
                return
            path, _q = g
            try:
                data = self._body()
                if path.startswith("/api/op/"):
                    if not state.initialised():
                        raise ValueError("Die Instanz ist noch nicht eingerichtet.")
                    with state.lock:
                        self._json(state.data.write(path[len("/api/op/"):], data))
                    return
                handler = {"/api/start": self.api_start, "/api/stop": self.api_stop, "/api/restart": self.api_restart,
                           "/api/config": self.api_config, "/api/file": self.api_file_put, "/api/init": self.api_init,
                           "/api/backup": self.api_backup, "/api/backuptarget": self.api_backup_target, "/api/purge": self.api_purge, "/api/passwd": self.api_passwd,
                           "/api/cert": self.api_cert, "/api/local_login": self.api_local_login, "/api/lang": self.api_lang}.get(path)
                if handler is None:
                    self._json({"error": "Nicht gefunden"}, 404)
                    return
                self._json(handler(data))
            except ValidationError as exc:
                self._json({"error": "Bitte Eingaben prüfen.", "fields": exc.errors}, 422)
            except sqlite3.Error as exc:
                self._json({"error": "Datenbankfehler: %s" % exc}, 503)
            except TypeError:
                self._json({"error": "Ungültige Anfrage"}, 400)
            except (ValueError, RuntimeError) as exc:
                self._json({"error": str(exc)}, 400)
            except OSError as exc:
                self._json({"error": "Dateifehler: %s" % exc}, 500)

        # -- API
        def api_state(self) -> Dict[str, Any]:
            cfg = state.load_config()
            st = state.bbs.status() if state.initialised() else {"running": False, "pid": None, "since": None}
            values = asdict(cfg)
            groups = [{"title": t, "tabs": [[n, keys.split()] for n, keys in SUBTABS.get(t, [])], "fields": [{"key": k, "kind": kind, "label": lab, "help": h, "min": lo, "max": hi}
                                              for k, kind, lab, h, lo, hi in fs]} for t, fs in GROUPS]
            backups = []
            bdir = state.base / "data" / "backups"
            if bdir.is_dir():
                for p in sorted(bdir.glob("*.tar.gz"), reverse=True)[:10]:
                    backups.append({"name": p.name, "mb": round(p.stat().st_size / 1048576, 2), "time": int(p.stat().st_mtime)})
            ports = [{"name": FIELDS[k][2], "port": getattr(cfg, k), "key": k} for k in PORT_KEYS if getattr(cfg, k)]
            return {"version": __version__, "dir": str(state.base.resolve()), "initialised": state.initialised(),
                    "status": st, "values": values, "groups": groups, "languages": available_languages(state.base),
                    "ports": ports, "backups": backups, "now": int(time.time()), "choices": area_choices(state),
                    "python": "%d.%d.%d" % sys.version_info[:3], "has_openssl": bool(shutil_which("openssl")),
                    "has_asyncssh": _has("asyncssh"), "update": state.checker.poll()}

        def api_file_get(self, name: str) -> Dict[str, Any]:
            files = {"ftn": ("ftn.json", FTN_DEFAULT), "doors": ("doors.json", DOORS_DEFAULT),
                     "ipblack": ("ip_blacklist.txt", IP_DEFAULT_BLACK), "ipwhite": ("ip_whitelist.txt", IP_DEFAULT_WHITE),
                     "banname": ("banned_names.txt", BAN_DEFAULT_NAMES), "banmail": ("banned_emails.txt", BAN_DEFAULT_EMAILS),
                     "taglines": ("taglines.txt", TAGLINE_DEFAULT),
                     "events": ("events.json", EVENTS_DEFAULT)}
            if re.fullmatch(r"taglines\.[a-z]{2,8}", name):          # eigene Sprüche je Sprache
                files[name] = (name + ".txt", "")
            if name not in files:
                raise ValueError("Unbekannte Datei")
            fn, default = files[name]
            p = state.base / "config" / fn
            exists = p.exists()
            out = {"name": name, "file": fn, "exists": exists, "text": p.read_text(encoding="utf-8") if exists else default}
            if name == "doors":
                out["warnings"] = self._door_warnings()
            return out

        def _door_warnings(self) -> List[str]:
            from .gui_menus import MenuStore
            try:
                return MenuStore(state.base).door_warnings()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):      # ein kaputtes Menü darf die Door-Seite nicht sperren
                log.exception("Door-Warnungen nicht ermittelbar")
                return []

        def api_backupinfo(self) -> Dict[str, Any]:
            cfg = state.load_config()
            items = [{"name": p.name, "size": p.stat().st_size, "time": int(p.stat().st_mtime)}
                     for p in reversed(backup.list_backups(state.base))]
            target = cfg.backup_target
            return {"list": items, "status": backup.read_status(state.base), "time": cfg.backup_time, "keep": cfg.backup_keep,
                    "files": cfg.backup_files, "target": target, "mirror": cfg.backup_mirror, "command": cfg.backup_command,
                    "reachable": bool(target) and (Path(target) / backup.MARKER).is_file()}

        def api_backup_target(self, data: Dict[str, Any]) -> Dict[str, Any]:
            if not state.initialised():
                raise ValueError("Die Instanz ist noch nicht eingerichtet.")
            values = {k: data[k] for k in ("backup_time", "backup_keep", "backup_files", "backup_target", "backup_mirror", "backup_command") if k in data}
            with state.lock:
                if "backup_target" in values:
                    try:
                        values["backup_target"] = backup.set_target(state.base, values["backup_target"])
                    except backup.BackupError as exc:
                        raise ValueError(str(exc))
                validate_config(values, state.load_config(), state.base).save(state.cfg_path)
            running = state.bbs.status()["running"]
            return {"ok": True, "message": "Gespeichert." + (" Zum Übernehmen die BBS neu starten." if running else "")}

        def _download(self, name: str) -> None:
            path = next((p for p in backup.list_backups(state.base) if p.name == name), None)
            if path is None:
                self._json({"error": "Nicht gefunden"}, 404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/gzip")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % path.name)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(1 << 16)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        def api_loglist(self) -> Dict[str, Any]:
            out = []
            for key, p in log_files(state.base).items():
                try:
                    st = p.stat()
                    out.append({"name": key, "fixed": key in LOG_FIXED, "size": st.st_size, "mtime": int(st.st_mtime)})
                except OSError:
                    out.append({"name": key, "fixed": key in LOG_FIXED, "size": 0, "mtime": 0})
            return {"logs": out}

        def api_log(self, name: str, query: str = "", lines: Any = 200, old: Any = 0) -> Dict[str, Any]:
            known = log_files(state.base)
            if name not in known:
                raise ValueError("Unbekanntes Protokoll")
            try:
                lines, old = max(10, min(5000, int(lines))), max(0, min(50, int(old)))
            except (TypeError, ValueError):
                lines, old = 200, 0
            path = known[name]
            older = len([1 for i in range(1, 51) if path.with_name("%s.%d" % (path.name, i)).exists()])
            if old:
                path = path.with_name("%s.%d" % (path.name, old))
            query = (query or "").strip().lower()[:100]
            if query:   # suchen, dann die letzten Treffer zeigen (die Datei ist durch log_max_kb begrenzt)
                text = tail(path, 100000, 8 * 1024 * 1024)
                hits = [l for l in text.splitlines() if query in l.lower()]
                text = "\n".join(hits[-lines:])
            else:
                text = tail(path, lines, max(64 * 1024, lines * 400))
            return {"name": name, "text": text, "older": older, "old": old}

        def api_config(self, data: Dict[str, Any]) -> Dict[str, Any]:
            if not state.initialised():
                raise ValueError("Die Instanz ist noch nicht eingerichtet.")
            values = data.get("values")
            if not isinstance(values, dict):
                raise ValueError("values fehlt")
            with state.lock:
                new = validate_config(values, state.load_config(), state.base)
                new.save(state.cfg_path)
            running = state.bbs.status()["running"]
            return {"ok": True, "restart_needed": running,
                    "message": "Gespeichert." + (" Zum Übernehmen die BBS neu starten." if running else "")}

        def api_file_put(self, data: Dict[str, Any]) -> Dict[str, Any]:
            name, text = data.get("name"), data.get("text")
            if not isinstance(text, str) or len(text) > MAX_BODY:
                raise ValueError("Text fehlt oder ist zu groß")
            if name == "ftn":
                clean, fn = validate_ftn(text), "ftn.json"
            elif name == "doors":
                clean, fn = validate_doors(text), "doors.json"
            elif name in ("ipblack", "ipwhite"):
                clean, fn = validate_iplist(text), "ip_blacklist.txt" if name == "ipblack" else "ip_whitelist.txt"
            elif name in ("banname", "banmail"):
                clean, fn = validate_banlist(text), "banned_names.txt" if name == "banname" else "banned_emails.txt"
            elif name == "events":
                from .events import parse
                clean, fn = json.dumps(parse(text), indent=2, ensure_ascii=False) + "\n", "events.json"
            elif isinstance(name, str) and re.fullmatch(r"taglines(\.[a-z]{2,8})?", name):
                clean, fn = text.replace("\r\n", "\n").rstrip("\n") + "\n", name + ".txt"
            else:
                raise ValueError("Unbekannte Datei")
            with state.lock:
                atomic_write(state.base / "config" / fn, clean)
            running = state.bbs.status()["running"]
            return {"ok": True, "text": clean, "warnings": self._door_warnings() if name == "doors" else [],
                    "message": "%s gespeichert (Vorversion als %s.bak)." % (fn, fn)
                    + (" Zum Übernehmen die BBS neu starten." if running else "")}

        def api_start(self, _d: Dict[str, Any]) -> Dict[str, Any]:
            if not state.initialised():
                raise ValueError("Zuerst die Instanz einrichten.")
            st = state.bbs.start(state.load_config())
            return {"ok": True, "status": st, "message": "BBS gestartet."}

        def api_local_login(self, data: Dict[str, Any]) -> Dict[str, Any]:
            """Ticket für einen Anruf im Browser anlegen. Braucht die laufende BBS und das Web-Terminal."""
            if not state.initialised():
                raise ValueError("Zuerst die Instanz einrichten.")
            cfg = state.load_config()
            if not cfg.local_login:
                raise ValueError("Der lokale Login ist in den Einstellungen (Zugänge) abgeschaltet.")
            if not cfg.web_terminal:
                raise ValueError("Das Web-Terminal ist abgeschaltet (web_terminal in bbs.json).")
            if not state.bbs.status()["running"]:
                raise ValueError("Die BBS läuft nicht. Starte sie zuerst.")
            if not cfg.web_port:
                if data.get("enable_web") is not True:
                    return {"ok": False, "needs_web": True,
                            "message": "Das Web-Terminal ist ausgeschaltet. Es lässt sich nur für diesen Rechner einschalten."}
                with state.lock:
                    cfg = state.load_config()
                    cfg.web_port = free_port(cfg.web_host)
                    cfg.save(state.cfg_path)
                state.bbs.restart(cfg)
                if not wait_for_port(cfg.web_port):
                    raise RuntimeError("Das Web-Terminal antwortet nicht. Siehe Reiter Protokoll.")
            db = Database(state.base / "data" / "bbs.db")
            try:
                account = localtickets.pick_user(db, cfg)
                if account is None:
                    raise ValueError("Kein Sysop-Konto gefunden.")
                token = localtickets.create(state.base, account["id"])
            finally:
                db.close()
            scheme = "https" if cfg.web_tls else "http"
            return {"ok": True, "user": account["handle"], "url": "%s://127.0.0.1:%d/terminal#local=%s" % (scheme, cfg.web_port, token),
                    "message": "Anruf als %s geöffnet." % account["handle"]}

        def api_stop(self, _d: Dict[str, Any]) -> Dict[str, Any]:
            st = state.bbs.stop()
            return {"ok": True, "status": st, "message": "BBS gestoppt."}

        def api_restart(self, _d: Dict[str, Any]) -> Dict[str, Any]:
            st = state.bbs.restart(state.load_config())
            return {"ok": True, "status": st, "message": "BBS neu gestartet."}

        def api_init(self, data: Dict[str, Any]) -> Dict[str, Any]:
            if state.initialised():
                raise ValueError("Die Instanz ist schon eingerichtet.")
            name = str(data.get("bbs_name", "")).strip() or "Phosphor BBS"
            sysop = str(data.get("sysop_name", "")).strip() or "Sysop"
            pw = data.get("password")
            if not isinstance(pw, str) or len(pw) < 6:
                raise ValueError("Das Sysop-Passwort braucht mindestens 6 Zeichen.")
            if any(ord(c) < 32 for c in name + sysop) or len(name) > 60 or len(sysop) > 30:
                raise ValueError("Name oder Sysop ungültig (Steuerzeichen oder zu lang).")
            code, out = run_cli(state.base, ["init", "--dir", str(state.base), "--name", name, "--sysop", sysop],
                                {"PHOSPHOR_SYSOP_PASSWORD": pw})
            if code != 0:
                raise RuntimeError(out or "Einrichtung fehlgeschlagen.")
            return {"ok": True, "message": "Eingerichtet. Das Sysop-Konto ist angelegt."}

        def api_backup(self, _d: Dict[str, Any]) -> Dict[str, Any]:
            code, out = run_cli(state.base, ["backup", "--dir", str(state.base)])
            if code != 0:
                raise RuntimeError(out or "Sicherung fehlgeschlagen.")
            return {"ok": True, "message": out.splitlines()[-1] if out else "Sicherung erstellt."}

        def api_purge(self, _d: Dict[str, Any]) -> Dict[str, Any]:
            if not state.initialised():
                raise ValueError("Die Instanz ist noch nicht eingerichtet.")
            code, out = run_cli(state.base, ["purge", "--dir", str(state.base)])
            if code != 0:
                raise RuntimeError(out or "Bereinigung fehlgeschlagen.")
            return {"ok": True, "message": out.splitlines()[-1] if out else "Bereinigt."}

        def api_cert(self, data: Dict[str, Any]) -> Dict[str, Any]:
            host = str(data.get("host", "localhost")).strip()
            if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", host):
                raise ValueError("Ungültiger Hostname")
            args = ["cert", "--dir", str(state.base), "--host", host] + (["--force"] if data.get("force") else [])
            code, out = run_cli(state.base, args)
            if code != 0:
                raise RuntimeError(out or "Zertifikat konnte nicht erzeugt werden.")
            return {"ok": True, "message": out.splitlines()[0] if out else "Zertifikat erzeugt."}

        def api_lang(self, data: Dict[str, Any]) -> Dict[str, Any]:
            lang = data.get("lang")
            if lang not in UI_LANGS:
                raise ValueError("Unbekannte Sprache")
            path = state.base / "data" / "gui.lang"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(lang, encoding="utf-8")
            return {"ok": True}

        def api_passwd(self, data: Dict[str, Any]) -> Dict[str, Any]:
            handle, pw = data.get("handle"), data.get("password")
            if not isinstance(handle, str) or not handle.strip() or not isinstance(pw, str):
                raise ValueError("Benutzer und neues Passwort angeben.")
            if state.bbs.status()["running"]:
                raise ValueError("Bitte zuerst die BBS stoppen (die Datenbank wird sonst gleichzeitig geändert). "
                                 "Alternativ im Sysop-Menü der BBS.")
            code, out = run_cli(state.base, ["passwd", handle.strip(), "--dir", str(state.base)], {"PHOSPHOR_PASSWORD": pw})
            if code != 0:
                raise RuntimeError(out or "Fehlgeschlagen.")
            return {"ok": True, "message": out}

    return Handler


def shutil_which(name: str) -> Optional[str]:
    import shutil
    return shutil.which(name)


def _has(mod: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(mod) is not None


def preferred_port(base: Path) -> int:
    """Pro Instanz ein fester Port (20000–59999, aus dem Pfad abgeleitet). So bleibt der Ursprung der Seite gleich und die Seite
    kann ihre Einstellungen (zum Beispiel Hell/Dunkel) über Neustarts hinweg behalten."""
    import hashlib
    h = int(hashlib.sha256(str(Path(base).resolve()).encode("utf-8")).hexdigest()[:8], 16)
    return 20000 + h % 40000


def make_server(base: Path, port: int = 0) -> Tuple[ThreadingHTTPServer, GuiState, str]:
    """Server anlegen (ohne ihn zu starten): gibt (Server, Zustand, Adresse mit Token) zurück. Port 0 = der feste Port dieser
    Instanz, ist er belegt, ein beliebiger freier."""
    token = secrets.token_urlsafe(24)
    state = GuiState(base, token, 0)
    httpd = None
    for p in ([port] if port else [preferred_port(base), 0]):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", p), lambda *a, **k: None)   # nur um den Port zu bekommen
            break
        except OSError:
            if p == 0 or port:
                raise
    assert httpd is not None
    state.port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(state)
    httpd.daemon_threads = True
    return httpd, state, "http://127.0.0.1:%d/?t=%s" % (state.port, token)


def serve(base: Path, port: int = 0, open_browser: bool = True) -> int:
    httpd, state, url = make_server(base, port)
    print("Phosphor BBS – Steuerung\n  Instanz: %s\n  Adresse: %s\n  Beenden mit Strg-C (eine laufende BBS bleibt dabei an)." % (base.resolve(), url), flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nSteuerung beendet.")
    finally:
        httpd.server_close()
    return 0
