# Signatur, Suche, Umfragen, BBS-Liste

- **Auto-Signatur** (Profil → `S`): bis zu `signature_lines` (Standard 3, 0 = aus) Zeilen mit je höchstens 70 Zeichen. Sie wird als `-- ` und die Zeilen an Nachrichten und private Post angehängt, die im Editor geschrieben werden (nicht an QWK-, NNTP- und Netmail-Beiträge). Leer lassen und bestätigen entfernt sie. Steuerzeichen und `|` werden bereinigt.
- **Gesendete Post** (Post → `S`): Liste mit Empfänger, Betreff und Status (gelesen, ungelesen, beim Empfänger gelöscht). Eine Post lesen, aus der eigenen Liste entfernen (`D` oder `d3`) oder **zurückziehen**, solange der Empfänger sie nicht gelesen hat. Sie verschwindet dann auch aus seinem Postfach. Bereits gelesene Post bleibt beim Empfänger. Zeigt die neuesten 100.
- **Time Bank** (Profil → `T`): Wer nicht die ganze Tageszeit braucht, zahlt Minuten ein und hebt sie an einem anderen Tag wieder ab. Das Guthaben ist auf `timebank_max_minutes` begrenzt (Standard 120, 0 = aus). Einzahlen geht nur mit der Zeit, die heute übrig ist, mindestens eine Minute bleibt stehen. Wer unbegrenzte Zeit hat, braucht die Time Bank nicht. Der Sysop kann das Guthaben in der GUI am Benutzer ändern.
- **Nachrichtensuche** (Nachrichten → `F`): Text in Betreff, Nachricht und Absender, ohne Rücksicht auf Groß-/Kleinschreibung (auch bei Umlauten). Es werden nur Bereiche durchsucht, die der Benutzer sehen darf (Stufe, Gruppen, ACS, Ordner). Höchstens 100 Treffer, neueste zuerst, durchsucht werden die letzten 20000 Nachrichten dieser Bereiche. Treffer lassen sich lesen und beantworten. Lesezeiger ändern sich dabei nicht.

- **Voting Booth** (Hauptmenü → `V`): Umfragen mit 2 bis 10 Antworten, eine Stimme pro Benutzer, anonym. Das Ergebnis (Balken und Prozent) sieht man nach der eigenen Stimme, bei geschlossenen Umfragen oder mit `0` („nur Ergebnis“). Beim Anmelden steht ein Hinweis, wenn es offene Umfragen ohne deine Stimme gibt. Der Sysop legt Umfragen im Sysop-Menü unter `V` an (Frage, Antworten, Mindeststufe), schließt oder öffnet sie (`C1`), sieht Ergebnisse (`R1`) und löscht sie samt Stimmen (`D1`). Höchstens 50 offene Umfragen gleichzeitig.
- **BBS-Liste** (Hauptmenü → `B`): Verzeichnis anderer BBSen mit Name, Adresse, Port, Sysop, Software und Beschreibung. Mit ANSI steht die Liste als Lightbar in einem Rahmen: Pfeile und Bild auf/ab bewegen den Balken, Enter öffnet die Karte des Eintrags, `A` schlägt vor, `S` sucht, `C` löscht die Suche, `Q` geht zurück. Der Kopf darüber (`head_bbslist`) und die Karte (`bbs_detail`) sind Bilder des Themes und im ANSI-Editor änderbar; in `bbs_detail` setzt die BBS `|XN` Name, `|XH` Adresse, `|XP` Port, `|XS` Sysop, `|XW` Software, `|XD` Info und `|XA` eingetragen von ein. Ohne ANSI bleibt die klassische Liste. Dort blättert man (`N`/`P`), sucht (`S text`, ohne Rücksicht auf Groß-/Kleinschreibung und Umlaute) und öffnet mit der Nummer die Details. Vorschlagen (`A`) dürfen Benutzer ab `bbslist_level` (Standard 10, 255 = nur Sysops), höchstens 5 wartende Vorschläge pro Benutzer. Mit `bbslist_approval` (Standard an) erscheinen sie erst nach Freigabe: im Sysop-Menü unter `K` (`V` wechselt zwischen wartend und freigegeben, `A1` gibt frei, `D1` löscht, `I1` zeigt Details). Sysops tragen direkt ein, und beim Anmelden weist die BBS Sysops auf wartende Vorschläge hin. Adressen werden geprüft (Hostname oder IP, Port 1–65535) und doppelte Adressen abgelehnt. Die BBS ruft die Adressen **nie von sich aus** an. **Anwählen** (`D` in der Lightbar, `D<Nr>` in der klassischen Liste) ist nur mit `bbslist_dial` (Standard: aus) und ab der Stufe `bbslist_dial_level` möglich: Die BBS fragt nach, schaltet den Anrufer dann per Telnet durch und holt ihn mit Strg-] zurück. Nur öffentliche Adressen werden angewählt; Hostnamen, die auf interne Adressen zeigen (192.168.x.x, 10.x, localhost und so weiter), sind gesperrt, damit die Liste kein Sprungbrett ins Heimnetz wird. Die Verbindung kommt von der Adresse deiner BBS; SSH-Ziele gehen nicht. Jeder Anruf steht im Verwaltungsprotokoll.

- **Persönliche Einstellungen** (Profil `M`, `G`, `R`, sichtbar in „Meine Daten“; der Sysop kann sie in der GUI am Benutzer setzen):
  - **Menü-Bedienung** (`M`, wechselt der Reihe nach): „Lightbar + Hotkeys“ (Standard), „nur Hotkeys“ (Liste ohne Balken, Pfeiltasten und Enter tun nichts, hilft bei Bildschirmlesern und langsamen Verbindungen) und „Taste + Enter“ (Buchstaben tippen und Enter drücken, schützt vor versehentlichen Tasten und passt zu verzögerten Verbindungen). In diesem Modus erscheint die Zeile „Befehl:“. Es gilt für alle Menüs, auch das Sysop-Menü.
  - **Balkenfarbe** (`C`, wechselt der Reihe nach): Farbe des Auswahlbalkens in allen Menüs, Listen und Spielelisten. Zur Wahl stehen blau (Standard), türkis, grün, rot, violett, braun, grau und schwarz. Deine Wahl geht allen Vorgaben des Sysops und des Themes vor; „Standard“ nimmt wieder deren Farbe.
  - **Bildschirmgröße** (`G`): eigene Breite (40–200) und Höhe (10–100), je 0 = automatisch vom Terminal. Sie gilt für Seitenumbrüche, Doors und die Wahl der Anzeigedatei (`.w<Breite>`). Menüs und Texte bleiben für höchstens 80 Spalten gebaut.
  - **Standard-Protokoll** (`R`, wechselt der Reihe nach): Zmodem (nur wenn `sz`/`rz` auf dem Server sind), Ymodem-Batch, Xmodem-1K, Xmodem-CRC oder „jedes Mal fragen“ (Standard). Ein festes Protokoll startet die Übertragung ohne Nachfrage, mit dem Hinweis „im Profil änderbar“. Ist es nicht verfügbar, fragt die BBS wie sonst.

## Taglines

Eine Tagline ist ein kurzer Spruch unter einer Nachricht, zum Beispiel `... Festplatte voll, Kaffee leer.`

**Für Anrufer:** Profil → `Z` schaltet sie ein oder aus. Jede neue Nachricht und Post aus dem Editor bekommt dann einen zufälligen Spruch, nach der Signatur.

**Für den Sysop:** Die Sprüche stehen in `config/taglines.txt`, einer pro Zeile, höchstens 70 Zeichen, `#` beginnt einen Kommentar. Bearbeiten in der Oberfläche unter Werkzeuge → Taglines. Ab Werk ist die Liste leer. Änderungen gelten sofort. Eigene `menus.json` brauchen den Punkt `set_tagline`.

## Top-Listen als Datei

```
python3 -m phosphor toplists --dir instance
```

Schreibt die Listen nach `themes/<theme>/screens/toplists.ans` (oder nach `--out`), mit `--lang de|en`. Zeigen kannst du sie mit der Menüaktion `show:toplists`. Sie enthalten nur, was ein neuer Benutzer sehen darf, und ändern sich erst beim nächsten Aufruf; für Aktualität rufe den Befehl regelmäßig auf, etwa per cron.

## Maus

Mit `mouse` = an (Standard: aus) lassen sich Menüpunkte anklicken, wenn das Terminal die xterm-Maus meldet. Nur im Menü aktiv; zum Markieren von Text die Umschalttaste halten.

## Rechtschreibprüfung

Im Vollbild-Editor `ESC`, dann `P`, oder `Strg-P`: Der Cursor springt zum nächsten unbekannten Wort. Die Wortliste liegt in `config/words.de.txt` bzw. `words.en.txt` (ein Wort je Zeile, UTF-8). Für Englisch wird ersatzweise `/usr/share/dict/words` genommen. Für Deutsch liegt keine Liste bei. Es gibt keine Korrekturvorschläge.

## Neue Post beim Login

Wartet ungelesene private Post, fragt die BBS nach der Zusammenfassung, ob du sie gleich lesen möchtest. Mit Enter oder `J` werden die neuen Nachrichten nacheinander gezeigt, die älteste zuerst; `N` überspringt das, die Post bleibt ungelesen.
