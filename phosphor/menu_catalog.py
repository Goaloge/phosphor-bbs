"""Katalog der Menü-Aktionen für die Menü-Werkstatt: Gruppe, Beschreibung, Parameter und das Mystic-Kürzel dazu.

Die Aktionen selbst stehen in menus.ACTIONS; hier steht nur, wie die Oberfläche sie anbietet. Ein Test sorgt dafür,
dass keine Aktion ohne Eintrag bleibt."""
from __future__ import annotations

from typing import Any, Dict, List

# Aktion: (Gruppe, Beschreibung, Parameter, Art des Parameters)  – Art: "menu", "text" oder "" (kein Parameter)
G_MENU, G_MSG, G_POST, G_FILES, G_QWK, G_ONLINE, G_PLAY, G_ME, G_SYSOP = (
    "Menü und Anzeige", "Nachrichten", "Post und Netz", "Dateien", "Offline-Post (QWK)", "Gespräch und Online",
    "Spiele und Listen", "Mein Konto", "Sysop")

CATALOG: Dict[str, tuple] = {
    "goto": (G_MENU, "Ein anderes Menü öffnen. „Zurück“ führt hierher zurück.", "Menü", "menu"),
    "gosub": (G_MENU, "Wie goto: ein anderes Menü öffnen und mit „Zurück“ wieder hierher kommen.", "Menü", "menu"),
    "ask": (G_MENU, "Ja/Nein-Frage, Vorgabe Ja. Spätere Befehle der Kette mit [y] davor laufen nur bei Ja, mit [!y] nur bei Nein.", "Frage", "text"),
    "askno": (G_MENU, "Wie ask, aber Vorgabe Nein.", "Frage", "text"),
    "askpw": (G_MENU, "Kennwort abfragen; richtig zählt wie Ja. Das Kennwort steht im Klartext in menus.json.", "Kennwort,Frage", "text"),
    "break": (G_MENU, "Die Befehlskette hier abbrechen, zum Beispiel [!y]break.", "", ""),
    "text": (G_MENU, "Eine Zeile Text ausgeben (Farbcodes wie |15 gehen).", "Text", "text"),
    "pause": (G_MENU, "Auf einen Tastendruck warten.", "", ""),
    "back": (G_MENU, "Dieses Menü verlassen und zum vorigen zurückkehren.", "", ""),
    "return": (G_MENU, "Wie back: zum vorigen Menü zurückkehren.", "", ""),
    "semaphore": (G_MENU, "Ein Signal setzen, auf das ein Ereignis wartet (Werkzeuge → Ereignisse). Nur für vertraute Stufen ins Menü legen.", "Signalname", "text"),
    "editcmd": (G_MENU, "Nur im Menü „edit“ (Esc im Editor): ein Editor-Befehl. save, park, abort, spell, delline, cut, paste, reflow; leer = zurück zum Text.", "Befehl", "text"),
    "show": (G_MENU, "Eine Anzeigedatei aus screens/ zeigen. Mit „,nopause“ ohne Tastendruck am Ende.", "Anzeige[,nopause]", "text"),
    "logout": (G_MENU, "Die Verbindung beenden (Auflegen).", "", ""),
    "stub": (G_MENU, "Platzhalter: zeigt nur „stub“.", "", ""),
    "gallery": (G_MENU, "ANSI-Galerie: Bilder durchblättern.", "", ""),
    "help_manual": (G_MENU, "Das Handbuch in der BBS. Anrufer sehen die Anrufer-Kapitel, der Sysop alles.", "", ""),
    "msg_areas": (G_MSG, "Nachrichtenbereiche wählen, lesen und schreiben.", "", ""),
    "msg_board": (G_MSG, "Genau ein Brett öffnen.", "Kürzel des Bretts", "text"),
    "msg_post": (G_MSG, "Eine Nachricht in ein festes Brett schreiben, wahlweise mit festem Betreff.", "Kürzel[,Betreff]", "text"),
    "msg_newscan": (G_MSG, "Nach neuen Nachrichten suchen.", "", ""),
    "msg_quickscan": (G_MSG, "Kurzübersicht aller neuen Nachrichten; gelesen wird nur, was man auswählt.", "", ""),
    "msg_search": (G_MSG, "Volltextsuche in allen Bereichen, die man lesen darf.", "", ""),
    "msg_scan_areas": (G_MSG, "Bereiche wählen, die die Suche nach Neuem und der Quick-Scan durchsehen.", "", ""),
    "msg_pointers": (G_MSG, "Lesezeiger setzen: alles als gelesen oder ab einem Datum wieder als neu.", "", ""),
    "mail": (G_POST, "Private Post lesen und beantworten (Netmail ist mit [NET] gekennzeichnet).", "", ""),
    "email_send": (G_POST, "Eine Internet-E-Mail senden.", "", ""),
    "netmail": (G_POST, "FidoNet-Netmail senden.", "", ""),
    "nodelist": (G_POST, "Die FidoNet-Nodelist durchsuchen.", "", ""),
    "oneliners": (G_POST, "Die One-Liner-Wand.", "", ""),
    "twit_list": (G_POST, "Absender ignorieren: ihre Nachrichten und Post werden nicht mehr gezeigt.", "", ""),
    "file_areas": (G_FILES, "Dateibereiche wählen, Dateien ansehen, laden und hochladen.", "", ""),
    "file_newscan": (G_FILES, "Neue Dateien seit dem letzten Besuch.", "", ""),
    "file_search": (G_FILES, "Dateien nach Name oder Beschreibung suchen.", "", ""),
    "file_master": (G_FILES, "Alle Dateien aller sichtbaren Bereiche in einer Liste, sortierbar.", "", ""),
    "file_queue": (G_FILES, "Die Download-Warteschlange anzeigen und abarbeiten.", "", ""),
    "file_list_get": (G_FILES, "FILES.ZIP mit je einer Liste pro Dateibrett zum Herunterladen.", "", ""),
    "qwk_download": (G_QWK, "Offline-Post (QWK-Paket) laden.", "", ""),
    "qwk_upload": (G_QWK, "Antworten (REP-Paket) hochladen.", "", ""),
    "qwk_areas": (G_QWK, "Bereiche für das QWK-Paket wählen.", "", ""),
    "chat": (G_ONLINE, "Chat mit anderen Anrufern und dem Sysop.", "", ""),
    "sysopchat": (G_ONLINE, "Sysop-Chat: Anrufer rufen den Sysop, Sysops nehmen den Ruf an.", "", ""),
    "node_msg": (G_ONLINE, "Kurze Nachricht an jemanden, der gerade online ist.", "", ""),
    "who": (G_ONLINE, "Wer ist gerade online.", "", ""),
    "callers": (G_ONLINE, "Die letzten Anrufer; ohne Angabe 10, mit Zahl 1 bis 99.", "Anzahl", "text"),
    "userlist": (G_ONLINE, "Die Benutzerliste.", "", ""),
    "telnet": (G_ONLINE, "Von der BBS aus zu einem anderen System verbinden (Telnet).", "", ""),
    "doors": (G_PLAY, "Die Liste aller Doors und Spiele.", "", ""),
    "door": (G_PLAY, "Ein bestimmtes Door direkt starten, ohne Liste. Die Kennung steht bei „Doors“.", "Door-Kennung", "text"),
    "poll": (G_PLAY, "Umfragen (Voting Booth): abstimmen und Ergebnisse ansehen.", "", ""),
    "bbslist": (G_PLAY, "Die BBS-Liste.", "", ""),
    "dialout": (G_PLAY, "Anruf-Bildschirm beim Abmelden: eine BBS aus der Liste anrufen.", "", ""),
    "toplists": (G_PLAY, "Top-Listen. Ohne Angabe alle, sonst eine: anrufe, nachrichten, uploads, dateien, downloads, schnitt.", "Liste", "text"),
    "usage": (G_PLAY, "Balken: Anrufe nach Uhrzeit.", "Tage", "text"),
    "daystats": (G_PLAY, "Anrufe, Nachrichten und neue Benutzer je Tag.", "Tage", "text"),
    "msgstats": (G_PLAY, "Nachrichtenaufkommen je Brett.", "Tage", "text"),
    "yearstats": (G_PLAY, "Ein Jahr, Monat für Monat.", "Jahr", "text"),
    "sysinfo": (G_PLAY, "Angaben zur BBS: Name, Software, Laufzeit, Zahlen.", "", ""),
    "levels": (G_PLAY, "Übersicht der Stufen und ihrer Grenzen.", "", ""),
    "lastuploads": (G_FILES, "Die zuletzt hochgeladenen Dateien.", "Anzahl", "text"),
    "profile_info": (G_ME, "Die eigenen Daten anzeigen.", "", ""),
    "infotexts": (G_ME, "Die Info-Texte noch einmal lesen.", "", ""),
    "netjoin": (G_ME, "Antrag auf eine Adresse in deinem eigenen Netz.", "Kurzname des Netzes", ""),
    "ranks": (G_ME, "Rangtabelle: Aufstieg, Bedingungen und Vorteile.", "", ""),
    "edit_profile": (G_ME, "Name, E-Mail und Wohnort ändern.", "", ""),
    "change_password": (G_ME, "Das Passwort ändern.", "", ""),
    "edit_signature": (G_ME, "Die Signatur ändern.", "", ""),
    "verify_email": (G_ME, "Die E-Mail-Adresse bestätigen (Code anfordern und eingeben).", "", ""),
    "toggle_lang": (G_ME, "Die Sprache wechseln.", "", ""),
    "set_theme": (G_ME, "Das Design aus einer Liste wählen.", "", ""),
    "set_menu_mode": (G_ME, "Menü-Bedienung wechseln: Lightbar und Hotkeys, nur Hotkeys, Taste und Enter.", "", ""),
    "set_screen_size": (G_ME, "Eigene Bildschirmgröße festlegen (0 = automatisch).", "", ""),
    "set_protocol": (G_ME, "Standard-Übertragungsprotokoll wechseln.", "", ""),
    "set_tagline": (G_ME, "Zufällige Tagline unter eigenen Nachrichten ein- oder ausschalten.", "", ""),
    "timebank": (G_ME, "Time Bank: Tagesminuten einzahlen und später abheben.", "", ""),
    "toggle_invisible": (G_ME, "Sysop: in der Online-Liste unsichtbar werden oder wieder sichtbar.", "", ""),
    "adm_users": (G_SYSOP, "Benutzerliste verwalten.", "", ""),
    "adm_areas": (G_SYSOP, "Bereiche verwalten: Parameter m = Nachrichten, f = Dateien.", "m oder f", "text"),
    "adm_nodes": (G_SYSOP, "Nodes ansehen, trennen, Durchsage senden.", "", ""),
    "adm_config": (G_SYSOP, "Einstellungen der BBS.", "", ""),
    "adm_stats": (G_SYSOP, "Statistik.", "", ""),
    "adm_log": (G_SYSOP, "Protokolle ansehen.", "", ""),
    "adm_system": (G_SYSOP, "Sicherung und Wartung.", "", ""),
    "adm_plugins": (G_SYSOP, "Plugins.", "", ""),
    "adm_ftn": (G_SYSOP, "FidoNet und Netzwerk.", "", ""),
    "adm_groups": (G_SYSOP, "Gruppen verwalten.", "", ""),
    "adm_acs": (G_SYSOP, "Zugriffs-Ausdrücke (ACS) testen.", "", ""),
    "adm_iplists": (G_SYSOP, "IP-Blacklist und -Whitelist.", "", ""),
    "adm_polls": (G_SYSOP, "Umfragen verwalten.", "", ""),
    "adm_bbslist": (G_SYSOP, "BBS-Liste verwalten.", "", ""),
    "file_approve": (G_SYSOP, "Hochgeladene Dateien freigeben.", "", ""),
    "file_import": (G_SYSOP, "Dateien aus import/ in die Dateibereiche übernehmen.", "", ""),
    "file_massupload": (G_SYSOP, "Neue Dateien aus den Bereichsordnern eintragen (mit Vorschau).", "", ""),
    "filearea_add": (G_SYSOP, "Einen Dateibereich anlegen.", "", ""),
    "area_add": (G_SYSOP, "Einen Nachrichtenbereich anlegen.", "", ""),
}

G_PLUGINS = "Plugins"
GROUPS = [G_MENU, G_MSG, G_POST, G_FILES, G_QWK, G_ONLINE, G_PLAY, G_ME, G_PLUGINS, G_SYSOP]


def entries(plugins: Dict[str, str] = {}) -> List[Dict[str, Any]]:
    """Alle Aktionen der BBS mit Gruppe, Beschreibung, Parameter und Mystic-Kürzeln, nach Gruppe geordnet."""
    from . import session  # noqa: F401  (registriert alle Aktionen)
    from .menus import ACTIONS, MYSTIC
    codes: Dict[str, List[str]] = {}
    for code, target in MYSTIC.items():
        codes.setdefault(target, []).append(code)
    out = []
    for name in ACTIONS:
        group, text, param, kind = CATALOG.get(name, (G_PLUGINS if "." in name else G_SYSOP, "", "", ""))
        out.append({"name": name, "group": group, "text": text, "param": param, "kind": kind, "mystic": sorted(codes.get(name, []))})
    for name, title in plugins.items():                 # Aktion -> Titel des Plugins
        if name not in ACTIONS:
            out.append({"name": name, "group": G_PLUGINS, "text": "Plugin „%s“." % title, "param": "", "kind": "", "mystic": []})
    out.sort(key=lambda e: (GROUPS.index(e["group"]), e["name"]))
    return out
