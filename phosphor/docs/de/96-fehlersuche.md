# Fehlersuche

## Die BBS startet nicht
- Läuft schon eine auf demselben Port? Ändere `port` oder beende die andere.
- Meldet sie eine kaputte Datei (`bbs.json`, `ftn.json`)? Die Oberfläche zeigt das Protokoll; die vorige Fassung liegt als `.bak` daneben.

## Niemand kann sich von außen verbinden
`host` muss die richtige Schnittstelle sein, der Port in Router und Firewall freigegeben. Prüfe zuerst lokal mit `localhost`.

## Umlaute oder Rahmen sehen falsch aus
Der Zeichensatz passt nicht. Schalte `detect_terminal` aus und wähle von Hand: SyncTERM und NetRunner meist CP437, moderne Terminals UTF-8.

## Die Anmeldung wartet eine Sekunde
Das Terminal antwortet nicht auf die Erkennungsabfrage. Das ist harmlos.

## Ein neuer Menüpunkt fehlt
Du hast eine eigene `menus.json` im Instanz-Theme. Trage die Aktion dort nach (siehe „Menü-Referenz“) und prüfe mit `python3 -m phosphor menucheck`.

## Zmodem geht nicht
`sz` und `rz` (lrzsz) müssen installiert sein. Sonst Ymodem verwenden.

## Ein Door startet nicht
Protokoll ansehen. Bei DOS-Doors: Pfad zu DOSBox-X, Startbefehl und FOSSIL-Treiber prüfen, „Fenster zeigen“ einschalten.

## Ich habe mich ausgesperrt
`python3 -m phosphor passwd <Sysop>`. Bei IP-Sperre die Adresse in `config/ip_whitelist.txt` eintragen.

## Änderungen an Einstellungen wirken nicht
`bbs.json` wird beim Start gelesen: BBS neu starten. Texte, Menüs und Bilder lädt die BBS selbst neu.

## Zusatzpakete
| Zeichen | Wo weiterlesen |
|---|---|
| ZModem oder SSH fehlt | Seite „Zusatzpakete: SSH und ZModem“ |

## Protokolle und Zeitgrenzen einstellen (ab 0.41.0)

- **Protokolle** (`bbs.log`, `audit.log`): `log_level` (`warning`, `info` oder `debug`), `log_max_kb` (Größe je Datei, Standard 1000) und `log_keep` (wie viele alte Dateien, Standard 5). Sie stehen unter Einstellungen → „Sicherung & Wartung“ und gelten nach einem Neustart. Mit `warning` bleibt nur Wichtiges übrig, mit `debug` steht viel mehr drin (für die Fehlersuche). Auf einem Raspberry Pi mit kleiner SD-Karte lieber wenige und kleine Dateien.
- **BinkP-Zeiten** (Netzpost): `binkp_timeout` (Sekunden ohne Daten bis zum Abbruch, Standard 60, 10 bis 600) und `binkp_session_minutes` (längste Sitzung, Standard 15). Wer langsame Gegenstellen hat, erhöht die erste. Sie stehen unter „Zugänge“.
- **Ort der BBS** (`bbs_location`): Themes können ihn mit `|BL` anzeigen.
- **Erreichbarkeit:** Auf der Übersicht zeigt die Karte „Erreichbar unter“ zu jedem eingestellten Port, ob er auf diesem Rechner gerade antwortet (✓ oder ✗). Es wird nur kurz verbunden und nichts gesendet. Das sagt nichts über die Erreichbarkeit aus dem Internet; dafür siehe „Die BBS online stellen“.
