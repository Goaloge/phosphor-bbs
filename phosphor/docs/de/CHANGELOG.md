# Änderungen nach Version

## 1.0.60 (2027-01-02)
- Nachrichtenliste: Laufschrift wieder je Spalte (Betreff, Von, An), mit mehr Abstand dazwischen; Fehler aus 1.0.59 behoben

## 1.0.59 (2027-01-02)
- Nachrichtenliste: in der gewählten Zeile laufen Betreff, Absender und Empfänger zusammen als eine Laufschrift; die Trennlinie ist wieder weg

## 1.0.58 (2027-01-02)
- Nachrichtenliste: Trennlinie zwischen Betreff und Absender, damit die Laufschrift sich abhebt

## 1.0.57 (2027-01-02)
- Nachrichtenliste: Antworten tragen „Re:“
- Nachrichtenliste: Spalten „Von“ und „An“, lange Einträge als Laufschrift
- Zeichen für ungelesene Nachrichten im Backend einstellbar

## 1.0.56 (2027-01-02)
- Backend, Texte: die Anruf-Texte haben jetzt einen Gruppennamen
- Bretterbeschreibungen: Statusmeldungen des AreaFix („....... already linked“) werden nicht mehr als Beschreibung übernommen

## 1.0.55 (2027-01-02)
- Anrufen einer anderen BBS: die Rückfrage bricht nicht mehr mitten im Wort um

## 1.0.54 (2027-01-02)
- Anruf-Bildschirm beim Abmelden (Befehl `dialout` im Menü `logoff`): BBS aus der Liste anrufen, auflegen oder zurückgehen

## 1.0.53 (2027-01-02)
- Wer angemeldet ist, erfährt, wenn sich jemand anderes anmeldet
- Listen: Pfeil rechts/links blättert seitenweise (Öffnen mit Enter, zurück mit Q oder Esc)

## 1.0.52 (2027-01-02)
- Listen: lange Namen und Texte laufen in der ausgewählten Zeile als Laufschrift, sonst werden sie sauber gekürzt
- Nodelist-Suche: hinter jedem Treffer steht das Netz
- Bereichslisten: fünfstellige Zähler verschieben die Zeile nicht mehr

## 1.0.51 (2027-01-01)
- Dateibeschreibungen aus TIC: DOS-Textgrafik wird richtig gelesen, Zeilen bleiben erhalten, FILE_ID.DIZ aus dem Archiv geht vor
- Listen: lange Tastenzeilen werden umbrochen, kein blinkender Cursor mehr

## 1.0.50 (2027-01-01)
- Werbetext: ANSI-Bild direkt im Backend hochladen

## 1.0.49 (2027-01-01)
- Backend: Auswahllisten mit langen Namen bleiben lesbar, die Werbetext-Seite ist aufgeräumt, das Textfeld bricht Textgrafik nicht mehr um

## 1.0.48 (2027-01-01)
- Werbetext: wahlweise mit ANSI-Bild, getrennt einstellbar, welche Bretter das Bild bekommen

## 1.0.47 (2027-01-01)

- **Behoben:** Im Backend zeigt „Texte“ unter „Alle Bereiche“ jetzt alle Texte, nicht nur die ersten 300. Alle Bereiche im Auswahlmenü haben verständliche Namen (z. B. „Bereichsliste & Trennzeilen“).

## 1.0.46 (2027-01-01)

- **Behoben:** Die Suchhilfe im Nodelist-Browser brach um; bei mehreren Listen steht jetzt ihre Anzahl im Titel.

## 1.0.45 (2027-01-01)

- **Neu:** Der Nodelist-Browser blättert durch alle Treffer und erklärt die Suche samt Platzhaltern.

## 1.0.44 (2027-01-01)

- **Neu:** Nodelisten, die nach dem Netz heißen (z. B. `CNET.z01`, `FSXNET.Z01`, `MICRONET.001`) und per TIC kommen, werden selbst übernommen.

## 1.0.43 (2027-01-01)

- **Behoben:** Die Zuordnung der TIC-Dateien aus 1.0.42 griff nach einem Anruf nicht.

## 1.0.42 (2027-01-01)

- **Behoben:** Schickt ein Hub Dateien mehrerer Netze in einer Sitzung, wurden die der anderen Netze als „unknown node“ abgelehnt. Sie kommen jetzt beim richtigen Netz an.
- **Behoben:** Listen von MBSE-Hubs (z. B. AgoraNet): Dateibereiche fehlten in der Auswahl, und der Gruppenname erschien als Bereich.

## 1.0.41 (2027-01-01)

- **Behoben:** Im Kasten „Netz-Adressen“ waren Teile des Rahmens grau.
- **Behoben:** In der Gemäldesammlung gingen Farben verloren, die über mehrere Zeilen liefen.

## 1.0.40 (2026-12-31)

- **Neu:** Die Netz-Adressen lassen sich im ANSI-Editor gestalten und von Sysop oder Anrufer abschalten. Echte Namen stehen immer ausgeschrieben.

## 1.0.39 (2026-12-31)

- **Neu:** Das Nachrichtenmenü zeigt je Netz deine Adresse (Name@Nummer).
- **Neu:** Eine Zeile `[ANSI]` in einer Brettnachricht setzt dort ein ANSI-Bild ein (Sysops; für Benutzer per Einstellung).
- **Behoben:** Auf den Seiten „Bretter“ und „Dateien“ stand über dem Speichern-Knopf „null“.

## 1.0.38 (2026-12-31)

- **Neu:** Jedes Netz hat seinen eigenen Schalter „Netz eingeschaltet“. Jede Netzkarte hat das Feld „Name des Netzes“ und heißt so, wie du dein Netz nennst; die BinkP-Ports stehen unter „Für alle Netze“.
- **Neu:** AreaFix und FileFix haben eine Befehlsauswahl statt einzelner Knöpfe, auch mit `%ALL`, `%-ALL`, `%HELP` und bei Dateien `%RESEND`, `%PAUSE`, `%RESUME`.

## 1.0.37 (2026-12-31)

- **Behoben:** Listen von hpt/htick-Hubs (z. B. fsxNet) werden gelesen; der Stern für „bei dir bestellt“ erscheint in der Auswahlliste als bestellt.

## 1.0.36 (2026-12-31)

- **Entfernt:** „Tage Rückblick anfordern“ für Dateibereiche (FileFix); die Hubs kennen den Befehl nicht.

## 1.0.35 (2026-12-31)

- **Behoben:** Beim Schreiben von Netmail, Internet-E-Mail und Rundmail zeigt der Editorkopf Betreff und Empfänger.

## 1.0.34 (2026-12-31)

- **Behoben:** Schickt ein Hub Bretter- und Dateiliste in einer Antwort (BBBS), werden sie getrennt ausgewertet; die Dateiliste überschreibt keine Brettbeschreibungen mehr.

## 1.0.33 (2026-12-30)

- **Behoben:** Antworten von AreaFix und FileFix kommen auch dann ins Postfach, wenn sie wortgleich mit einer früheren sind.
- **Behoben:** Eine neue vollständige Liste ersetzt die gemerkte; weggefallene Bereiche verschwinden.

## 1.0.32 (2026-12-30)

- **Behoben:** Die Bretterliste von BBBS-Hubs wird auch ausgewertet, wenn der Absender die Adresse enthält („BRoboCop 618:500/1“).

## 1.0.31 (2026-12-30)

- **Neu:** „Tage Rückblick anfordern“ gibt es jetzt auch für FileFix (Dateibereiche).

## 1.0.30 (2026-12-30)

- **Neu:** Die Übersicht zeigt je Uplink, wann zuletzt abgerufen wurde, und zählt bis zum nächsten Abruf herunter.

## 1.0.29 (2026-12-30)

- **Neu:** Bild `msg_empty` für leere Bretter, im ANSI-Editor bearbeitbar (`|XN` = Brettname).
- **Neu:** Die Bilderliste im ANSI-Editor ist nach Themen geordnet.

## 1.0.28 (2026-12-30)

- **Neu:** `W` schreibt jetzt direkt aus der Brettliste und der Nachrichtenliste, und die Hinweiszeile nennt die Taste.
- **Behoben:** Die Meldung bei einem leeren Brett klebte an der Hinweiszeile.

## 1.0.27 (2026-12-30)

- **Behoben:** Eine neu angeforderte Bretterliste wird auch ausgewertet, wenn sie wortgleich mit der vorigen ist.

## 1.0.26 (2026-12-30)

- **Behoben:** Die Bretterliste von BBBS-Hubs (Robot „BRoboCop“) wird erkannt und erscheint zum Ankreuzen.

## 1.0.25 (2026-12-30)

- **Neu:** Echos lassen sich bei AreaFix jetzt auch von Hand bestellen und abbestellen, wie bei FileFix.

## 1.0.24 (2026-12-29)

- **Behoben:** In Socket-Doors (zum Beispiel uMRC) kam Enter erst beim nächsten Tastendruck an; dadurch schloss sich der MRC-Verlauf beim ersten Pfeildruck.

## 1.0.23 (2026-12-29)

- **Neu:** Übersicht mit Leitungsfenster (eine Zeile je Node) und Reiter „Monitor“: Verbindungen, Anmeldungen, abgewiesene Anrufer, Empfang je Netz, meistgeladene Dateien, Nodelisten, letzte Sitzungen.

## 1.0.22 (2026-12-29)

- **Neu:** „Übernehmen“ nach dem Probelauf liest unveränderte Dateien nicht noch einmal ganz.

## 1.0.21 (2026-12-29)

- **Neu:** Läuft „Neue Dateien einlesen“ noch, zeigt das Backend nach einem Neuladen wieder den Fortschrittsbalken.

## 1.0.20 (2026-12-29)

- **Neu:** Die vollständige ZIP-Prüfung beim Massenupload ist abschaltbar (`import_check_zip`), damit große Archive schneller eingelesen werden.

## 1.0.19 (2026-12-29)

- **Neu:** Beim Start beendet die BBS übrig gebliebene DOSBox-Prozesse ihrer DOS-Doors (macOS/Linux). Anderes DOSBox bleibt unberührt.

## 1.0.18 (2026-12-29)

- **Neu:** Farbige Dateibeschreibungen aus `FILE_ID.DIZ` (ANSI, PCBoard, Synchronet) und mit Farbcodes (`desc_colors`).

## 1.0.17 (2026-12-29)

- **Behoben:** Nach „weiter“ in Textdateien, Listen und Gemälden blieb die Schrift dunkelgrau (Fehler aus 1.0.15).

## 1.0.16 (2026-12-29)

- **Neu:** Bildfolgen und Blinken in Texten (`|AN[…]`, `|BL[…]`) und im ANSI-Editor.

## 1.0.15 (2026-12-29)

- **Behoben:** Beim Weiterblättern in Textdateien, Listen und Gemälden bleibt die „weiter“-Zeile nicht mehr stehen.

## 1.0.14 (2026-12-28)

- **Geändert:** Der Hinweis auf Antworten steht ausformuliert im Nachrichtenkopf, über der Trennlinie.
- **Neu:** Farbige Linie zwischen Nachricht und Befehlszeile, unter Texte änderbar (`msg.rule`; nur ein Leerzeichen blendet sie aus).

## 1.0.13 (2026-12-28)

- **Behoben:** Nach „weiter“ blieb der Rest einer langen Nachricht dunkelgrau.

## 1.0.12 (2026-12-28)

- **Behoben:** ANSI-Bilder in Netzbrettern erscheinen als Bild statt als Zeichensalat; bereits gespeicherte Nachrichten werden beim Anzeigen wiederhergestellt.

## 1.0.11 (2026-12-28)

- **Neu:** Push-Meldungen aufs Handy über ntfy (`ntfy_url`): Login, neue Anmeldung, Sysop-Ruf.

## 1.0.10 (2026-12-28)

- **Neu:** E-Mail an den Sysop bei jeder neuen Anmeldung (`notify_email_new_user`) und Statistik per E-Mail, etwa wöchentlich (`report_days`), an `report_email`.

## 1.0.9 (2026-12-27)

- **Neu:** Uploads lassen immer einen Mindestplatz frei (`upload_min_free_mb`, Voreinstellung 500 MB).
- **Neu:** Der Nodelist-Browser durchsucht die Listen aller Netze zusammen; beim Aufräumen bleiben je Liste die letzten vier.

## 1.0.8 (2026-12-27)

- **Behoben:** Lange Namen von Bereichen und Ordnern werden in der Liste nicht mehr nach 22 Zeichen abgeschnitten; die Fußzeile passt in 80 Spalten.
- **Neu:** Das CD-Laufwerk liest die Dateidatenbank `FILES.DAT` (Night-Owl-CDs) und kann die Beschreibungen einer eingelegten CD nachladen.

## 1.0.7 (2026-12-27)

- **Behoben:** „DOSBox zum Einrichten öffnen“ zeigt das Fenster auch dann auf dem Desktop des BBS-Rechners, wenn das Backend über SSH läuft, und meldet, wenn keins aufgehen kann.

## 1.0.6 (2026-12-27)

- **Neu:** CD-Laufwerk (Bereiche → CD-Laufwerk): ISO-Dateien und kopierte BBS-CDs werden zu Dateibereichen, nur zum Herunterladen. Siehe „BBS-CDs einbinden“.

## 1.0.5 (2026-12-27)

- **Neu:** Die Homepage kann das Browser-Terminal direkt in der Seite zeigen (Haken „Terminal in der Seite anzeigen“), mit Rahmen im Stil des Themes (`term_top`, `term_bottom`, im ANSI-Editor änderbar).
- **Behoben:** Die Erklärung der Codes steht im Texteditor unten, damit die Vorschau beim Textfeld sichtbar bleibt.

## 1.0.4 (2026-12-27)

- **Behoben:** Unter „Texte“ war eine angeklickte Farbe oft nicht in der Vorschau zu sehen. Sie färbt jetzt den markierten Text oder ersetzt den vorhandenen Farbcode.
- **Neu:** Unter „Texte“ sind alle Codes und Platzhalter im Editor erklärt.

## 1.0.3 (2026-12-27)

- **Neu:** Taglines je Sprache (`config/taglines.de.txt`, `taglines.en.txt`).
- **Geändert:** Die Farbe des Auswahlbalkens ist kein Menüpunkt für Anrufer mehr. Sie wird nur im Backend eingestellt; frühere eigene Wahlen gelten nicht mehr.
- **Geändert:** Übertragungsprotokoll, Bedienung, Sprache, Theme und die eigenen Angaben wählt man jetzt aus einer Liste, statt reihum zu schalten.

## 1.0.2 (2026-12-27)

- **Geändert:** Echter Name und Geburtsdatum lassen sich im Profil nur eintragen, solange sie leer sind. Danach ändert sie nur der Sysop.
- **Behoben:** „Sprache wechseln“ trennte die Verbindung.

## 1.0.1 (2026-12-27)

- **Behoben:** In der Nachrichtenliste stieß ein langer Betreff an den Namen. Die Spalten haben jetzt Abstand, der Betreff nutzt die freie Breite.
- **Behoben:** Beim Lesen kam die Seitenpause zu früh und ließ unten Zeilen frei.
- Die Zeile „weiter“ verschwindet nach dem Tastendruck und zerschneidet Text und Bilder nicht mehr.

## 1.0.0 (2026-12-27)

**Die erste fertige Version.** Phosphor läuft im echten Betrieb: Anrufer über Telnet, SSH und Browser, Nachrichten und Dateien aus mehreren FidoNet-artigen Netzen, lokale Doors und Spiele auf DoorParty, verwaltet über die Steuer-Oberfläche, mit Handbuch auf Deutsch und Englisch.

- Gegenüber 0.100.0 nur Verbesserungen an den Tests.

## 0.100.0 (2026-12-27)

- **Werbetext verteilen:** Ein eigener Text deiner BBS geht in einstellbarem Abstand in die gewählten Bretter (Einstellungen → Grundlagen → Werbetext).

## 0.99.4 (2026-12-27)

- Die Listen des Hubs sind jetzt in **Nicht bestellt**, **Bestellt** und **Eingerichtet** gegliedert.

## 0.99.3 (2026-12-27)

- Die Liste des Hubs zeigt neben jedem Brett und Dateibereich, ob es **bestellt** oder schon **eingerichtet** ist.

## 0.99.2 (2026-12-27)

- Bereichslisten: Die Beschreibung reicht jetzt bis an den Rahmen und wird nicht mehr nach 30 Zeichen abgeschnitten.

## 0.99.1 (2026-12-27)

- **Behoben:** Die BBS sperrte sich bei aktiver Verbindungssperre selbst (`127.0.0.1`), weil die Statusprüfung der Steuerung mitgezählt wurde.

## 0.99.0 (2026-12-27)

- **RLogin-Doors (DoorParty):** Neue Door-Art „Anderer Server“ reicht Anrufer an einen Spieleserver weiter, wahlweise durch einen eingebauten SSH-Tunnel. Beispiel unter Doors im Handbuch.

## 0.98.0 (2026-12-27)

- **Hinweise zum Door-Menü:** System → Doors sagt jetzt, warum ein Spiel im Menü „doors“ fehlt (Taste belegt, fester Menüpunkt fehlt, mehr Spiele als Plätze im Bild) und welche Menüpunkte auf ein Door zeigen, das es nicht gibt.

## 0.97.1 (2026-12-27)

- Download-Pakete: Jedes hat eine eigene `FILE_ID.DIZ` mit System und Installationsschritt.

## 0.97.0 (2026-12-27)

- Beim Lesen von Nachrichten und Post steht eine ANSI-Kopfgrafik (`head_read`, im ANSI-Editor änderbar). Neuer Willkommenstext für neue Benutzer.
- Nachrichten und Post: Lange Zeilen werden an Wortgrenzen umgebrochen statt mitten im Wort.

## 0.96.2 (2026-12-27)

- Registrierung: Passt das Passwort nicht, wird nur das Passwort neu gefragt; Handle und Anfang bleiben erhalten. Vor jeder neuen Passworteingabe steht, was das Passwort braucht.

## 0.96.1 (2026-12-27)

- Backend: Auf der Seite „Bereiche“ stehen Nachrichten- und Dateibereiche jetzt in zwei Reitern.

## 0.96.0 (2026-12-26)

- Bilder von Plugins lassen sich im ANSI-Editor ändern (`<plugin>-<name>.ans`); die Fassung im Theme hat Vorrang.

## 0.95.1 (2026-12-26)

- Dateilisten: Passt die nächste Datei nicht ganz auf den Bildschirm, erscheint sie angeschnitten statt gar nicht.

## 0.95.0 (2026-12-26)

- Die Gemäldesammlung (ANSI-Galerie) hat jetzt eine Lightbar.

## 0.94.1 (2026-12-26)

- Nach „Liste anfordern“ und dem Abruf zeigt das Backend das Angebot des Hubs zum Ankreuzen (AreaFix und FileFix).
- Die FileFix-Knöpfe (Liste, Meine Bereiche, Bestellen, Abbestellen) stehen jetzt auf der Seite **Dateien (TIC)**.

## 0.94.0 (2026-12-26)

- Die Dateiliste und die Einzelansicht zeigen, wer eine Datei hochgeladen hat.
- Anordnen: Die obersten Ordner lassen sich sortieren und mit Trennzeilen versehen.
- Terminals mit DOS-Zeichensatz zeigen statt „??“ wieder lesbare Zeichen für Pfeile und Anführungszeichen.

## 0.93.1 (2026-12-26)

- Rückblick beim Uplink: statt zwei fester Knöpfe ein Feld für die Tage (1 bis 365).
- Netz-Ordner beschreiben sich mit ihrem eigenen Netznamen statt überall mit „FidoNet“.
- Backend: Der Kasten „Verworfene Post“ zeigt nur noch Echos, die kein Brett haben.
- Backend: Auf den Netzseiten stand „null“ zwischen den Kästen, wenn es keine zurückgehaltene Post gab.

## 0.93.0 (2026-12-26)

- Einstellungen im Backend in Reiter mit höchstens zwölf Feldern aufgeteilt, mit sichtbarem Suchfeld.

## 0.92.0 (2026-12-26)

- Neue Dateien melden: in einstellbarem Abstand eine Nachricht mit den neuesten Dateien in ausgewählte Bretter, auch übers Netz.
- „Gesamtliste laden“ liefert jetzt `FILES.ZIP` mit einer Textdatei je Dateibrett.

## 0.91.0 (2026-12-26)

- Posteingang mit Lightbar: Nachrichten mit den Pfeiltasten auswählen, Enter liest, `D` löscht mit Rückfrage.

## 0.90.5 (2026-12-26)

- Brettbeschreibungen: Listen mit gemischter Schreibweise (etwa `BlackICEbbs`) werden jetzt ausgewertet. Die Standardzeile nennt den Namen des Netzes statt „FidoNet“.

## 0.90.4 (2026-12-26)

- Nodelisten und Nodediffs, die per TIC ankommen, landen jetzt auch im Nodelist-Browser (Einstellung „Neue Nodelisten automatisch übernehmen“).

## 0.90.3 (2026-12-26)

- Netzbretter, die du im Backend von Hand anlegst, landen jetzt wie die automatisch angelegten im Ordner ihres Netzes.

## 0.90.2 (2026-12-26)

- Echos mit Sonderzeichen im Namen (etwa `ESP.S&F`) bekommen jetzt automatisch ein Brett. Zurückgehaltene Post dafür wird beim nächsten Einsortieren nachgeholt.

## 0.90.1 (2026-12-26)

- Die Vorlage für neue Plugins und das Beispiel im Handbuch nutzen die Taste `Z`. `Y` gehört seit 0.85.0 dem Sysop-Chat, neue Plugins ließen sich deshalb nicht laden. Eigene Plugins, die `Y` belegen, müssen auf eine freie Taste geändert werden.

## 0.90.0 (2026-12-26)

- Feiertagsbilder: Beim ersten Anruf eines Feiertags zeigt die BBS ein passendes ANSI-Bild (Neujahr, Ostern, Advent, Weihnachten, Silvester und weitere). Eigene Tage mit `holiday_days`, abschalten mit `holiday_screens`.
- Handbuch: Der veraltete Satz, es gebe keine Ländersperren, ist berichtigt.

## 0.89.0 (2026-12-22)

- Antwortverfolgung im Nachrichtenleser: Über einer Antwort steht, worauf sie antwortet. `O` springt zur Vorlage, `E` zur ersten Antwort, `X` zur nächsten Antwort auf dieselbe Vorlage. Bei Netzbrettern kommt die Verknüpfung aus der `REPLY`-Zeile.
- BBS-Liste: Mit `D` eine andere BBS per Telnet anwählen. Einstellungen `bbslist_dial` (Standard: aus) und `bbslist_dial_level`; nur öffentliche Adressen, interne sind gesperrt.

## 0.88.0 (2026-12-22)

- Kopfbilder für die einfachen Seiten: Ruhmeshalle, Wer ist online, Letzte Anrufer, Benutzerliste, One-Liner, Umfragen, Meine Akte, Nodelist, Private Post, Statistiken, Systeminformation, Zeitbank, Handbuch, ANSI-Galerie, Sysop-Bereich, Chat, Türen und Ränge. Mit ANSI ersetzen sie die Titelzeile; sie sind Bilder des Themes (`head_toplists`, `head_who` …) und im ANSI-Editor änderbar. Standard-Theme und Gehirn bringen eigene mit.

## 0.87.0 (2026-12-22)

- Sysop-Chat: Wer den Sysop ruft, sieht zuerst ein Ruf-Fenster („Der Sysop wird gerufen“, mit laufender Anzeige, Wartezeit und Esc zum Abbrechen). Erst wenn der Sysop annimmt, wird daraus der geteilte Bildschirm.
- BBS-Liste mit ANSI: Lightbar im Rahmen mit Kopfbild (`head_bbslist`) und Karte je Eintrag (`bbs_detail`), beides Bilder des Themes und im ANSI-Editor änderbar; Standard und Gehirn bringen eigene mit.
- Beide Fenster (`sysopchat_ring`, `sysopchat_split`) sind Bilder des Themes und lassen sich im ANSI-Editor ändern; Standard und Gehirn bringen eigene mit.
- Im Backend läuft der Chat jetzt auch als geteilter Bildschirm: oben der Sysop mit der Eingabezeile, unten der Anrufer, dessen halbfertige Zeile man live mitlesen kann.

## 0.86.0 (2026-12-22)

- Der Sysop-Ruf erreicht dich auch im Backend: Solange es im Browser offen ist, kann man den Sysop rufen, auch wenn niemand im Terminal angemeldet ist. Unten rechts erscheint ein Banner „alice ruft den Sysop“ mit Ton (alle 20 Sekunden) und dem Knopf „Annehmen“; danach läuft der Chat als Fenster im Backend. Die Seite der Anrufer ist unverändert der geteilte Bildschirm.

## 0.85.0 (2026-12-22)

- Neuer Sysop-Chat: Wer den Sysop ruft (Hauptmenü `Y` oder `/page` im Chat), landet in einem Fenster mit geteiltem Bildschirm; oben schreibt der Sysop, unten der Anrufer, jede Taste kommt sofort an. Ohne ANSI gibt es eine einfache Zeilenansicht.
- Der Sysop wird sofort benachrichtigt: Banner in der obersten Bildschirmzeile und Glockenton, alle 20 Sekunden erneut (nicht in Spielen und Dateiübertragungen, dort bleibt die Durchsage fürs nächste Menü). Neue Einstellungen `page_bell` und `page_wait_minutes`.
- Default- und Gehirn-Theme haben ein eigenes Kopfbild (`head_sysopchat`).

## 0.84.0 (2026-12-21)

- Neuer Bereich „Sicherung“ im Steuer-Fenster: Stand und Warnungen, Zeitplan, zweites Ziel (USB-Stick, Netzlaufwerk, Cloud-Ordner) mit Dateiabgleich, eigener Befehl, Herunterladen.

## 0.83.1 (2026-12-21)

- Sicherungen (`data/backups`) werden nur noch für den Besitzer lesbar angelegt (Ordner 700, Dateien 600).

## 0.83.0 (2026-12-21)

- Netzbretter: Legt die BBS ein Brett oder einen Dateibereich ohne Beschreibung an, bestellt sie beim Hub selbst die Liste (%LIST an AreaFix bzw. FileFix, höchstens einmal pro Woche) und trägt die Beschreibungen ein.

## 0.82.2 (2026-12-21)

- Brettliste: Rückfrage und Suchwort stehen in einer eigenen Zeile statt hinter der Tastenzeile.
- Bretter und Dateibereiche anderer Netze heißen in der Beschreibung nicht mehr „FidoNet“, sondern tragen den Netznamen.

## 0.82.1 (2026-12-21)

- Die Konfiguration `bbs.json` (mit Relay- und Uplink-Passwörtern) wird nur noch für den Besitzer lesbar geschrieben (Rechte 600).

## 0.82.0 (2026-12-20)

- Protokoll (System → Protokoll): Suchfilter, 200 bis 5000 Zeilen, ältere (rotierte) Dateien ansehen und Anzeige anhalten.
- Protokoll: Unter „Weitere Protokolle“ stehen alle weiteren `*.log` und `*.out` der Instanz (Door-, Netz- und Web-Protokolle) zur Auswahl.

## 0.81.0 (2026-12-20)

- Im Steuer-Fenster (Bereiche): Ordner ein-/ausklappen, Suche, Rechtsklick-Menü und Bereiche kopieren.
- Bretter abonnieren direkt in der Brettliste (S, F, /, A, N); die Meldung beim Login nennt die neuen Beiträge in abonnierten Brettern und die private Post getrennt. Neue Netzbretter und neue Benutzer starten ohne abonnierte Netzbretter (Einstellung `echo_subscribed`).

## 0.80.1 (2026-12-20)

- Dateilisten: Die Namensspalte nutzt die Fensterbreite; lange Namen werden in der Mitte gekürzt, Anfang und Ende bleiben lesbar.

## 0.80.0 (2026-12-20)

- Beim Login fragt die BBS, ob neue private Post gleich gelesen werden soll.

## 0.79.2 (2026-12-20)

- „Neue Dateien einlesen“ hört nicht mehr bei 2000 Dateien auf und läuft im Hintergrund.

## 0.79.1 (2026-12-20)

- „Neue Dateien einlesen“: Die Dateiliste ist eingeklappt und wird erst auf Wunsch angezeigt.

## 0.79.0 (2026-12-20)

- Dateibeschreibungen aus Audio-Metadaten (MP3, WAV, FLAC, OGG, M4A, Tracker-Module), bei ZIP als Titelliste.
- „Neue Dateien einlesen“ zeigt einen Fortschrittsbalken.
- Kürzel neuer Bereiche dürfen 40 statt 16 Zeichen haben.

## 0.78.2 (2026-12-20)

- Sprachwahl der Steuer-Oberfläche wird in der BBS gespeichert: Im App-Fenster (Desktop-Verknüpfung) sprang sie auf Deutsch zurück.

## 0.78.1 (2026-12-20)

- Sprache der Steuer-Oberfläche: zwei Knöpfe statt Aufklappmenü (die Auswahl kam nicht in jedem Browser an).
- Übersicht: Die Laufzeit stimmt auch, wenn die BBS als Dienst läuft, und läuft mit.
- Übersicht: „läuft seit“ zeigt Jahre, Monate, Tage, Stunden und Minuten.

## 0.78.0 (2026-12-20)

- Steuer-Oberfläche auf Englisch: automatische Sprachwahl, Umschalter, Frage bei der Einrichtung.

## 0.77.0 (2026-12-20)

- Info-Texte beim Login: Text oder ANSI-Datei, an/aus, Häufigkeit, Mindeststufe, Zeitraum, Menübefehl infotexts.

## 0.76.0 (2026-12-20)

- Eigenes Netz verwalten: Aufnahmeantrag (netjoin), Adress- und Passwortvergabe, Infopaket, Nodelist.

## 0.75.0 (2026-12-20)

- Neue Benutzer kommen wahlweise in feste Gruppen.
- Aufstieg durch Nutzung mit einstellbarer Obergrenze, Nachricht an den Benutzer und Rangtabelle (Menübefehl ranks).
- Punktesystem: einstellbare Punkte für Aktionen, Tagesgrenze, Aufstieg ab Punkten.

## 0.74.0 (2026-12-20)

- Registrierung: Vor- und Nachname getrennt; Fragen und Pflichtfelder als Tabelle zum Anhaken.
- Neue Angaben (Postleitzahl, Mobiltelefon, Über dich) und Einstellungen (Datumsformat, Editor, Betreffliste).

## 0.73.2 (2026-12-20)

- Menübilder, die höher sind als das Terminal (25 Zeilen bei 24 sichtbaren), rollen oben nicht mehr weg.
- ANSI-Editor: Die Hilfslinie steht jetzt nach Zeile 24, und der Rahmen um die Zeichenfläche endet genau am Bildrand.
- Menü-Editor: Feld „Tastenfarbe“; neue Punkte übernehmen die Farben der vorhandenen.
- Menü-Editor: „Aussehen der Taste“ legt Klammern und Farben je Menü fest.
- Anmeldung neuer Benutzer: Der Name wird in einer eigenen Zeile eingegeben; lange eigene Fragen brechen vor der Eingabe um.

## 0.73.1 (2026-12-20)
- Handbuch: die Homepage verschlüsselt ins Internet bringen, mit und ohne NAS.

## 0.73.0 (2026-12-20)
- Neu: **Homepage** im Webserver mit Themes, eingerichtet unter „Aussehen → Homepage“. Das Browser-Terminal liegt dann unter `/terminal`.

## 0.72.1 (2026-12-20)
- Behoben: Anzeigen über die **volle Breite** (80 Spalten, etwa Rahmen) hatten in manchen Terminals nach jeder Zeile eine Leerzeile.
- Behoben: Im **ANSI-Editor** zeigte die Vorschau senkrechte Linien (Rahmen) mit Lücken.

## 0.72.0 (2026-12-20)
- Neu: **Lauftexte**, im ANSI-Editor zu setzen oder im Text mit `|TK[Text]`.

## 0.71.4 (2026-12-19)
- Behoben: **ESC** führt aus jedem Untermenü ins vorherige Menü zurück, auch wenn das Menü keinen Punkt „Zurück“ hat.

## 0.71.3 (2026-12-19)
- Behoben: Im Retro-Aussehen der Oberfläche war die **Beschriftung von Knöpfen** in markierten Tabellenzeilen unsichtbar.
- Behoben: Der **Menü-Editor** bietet jetzt die Aktionen eingeschalteter Plugins an (Gruppe „Plugins“) und speichert sie; `menucheck` kennt sie auch. Legst du eine selbst in ein Menü, entfällt der automatische Menüpunkt.

## 0.71.2 (2026-12-19)
- Handbuch: externe Festplatte beim Start einbinden.

## 0.71.1 (2026-12-19)
- Neu: Ordner (z. B. auf einer externen Festplatte) direkt im Auswahlfenster **freigeben**.

## 0.71.0 (2026-12-19)
- Neu: **Plugin-Schnittstelle API 1** für fremde Entwickler: Pakete mit `plugin.json`, Werkzeuge `plugin new/check/test/pack`, Seite **Erweiterungen**, neue Ereignisse.

## 0.70.1 (2026-12-19)
- Behoben: Nach einem Neustart konnte der **SSH-Port** bis zu einer Minute belegt bleiben; so lange startete die BBS nicht.

## 0.70.0 (2026-12-19)
- Neu: **Theme-Verwaltung** (anlegen, kopieren, bearbeiten, aktivieren, löschen) und **eigene Sprachen**.

## 0.69.1 (2026-12-19)
- Neu: **Trennzeile und Brettzeilen** sind unter „Texte“ in Farbe und Aufbau anpassbar.

## 0.69.0 (2026-12-19)
- Neu: **Trennzeilen** in den Listen der Nachrichten- und Dateibereiche und in der Oberfläche **Anordnen** mit Ziehen und Ablegen.

## 0.68.2 (2026-12-19)
- `run.out` wird im Betrieb auf `log_max_kb` begrenzt; Handbuch erklärt die Protokollgrößen.

## 0.68.1 (2026-12-19)
- Neu: Im Auswahlfenster für Ordner kannst du **einen neuen Ordner anlegen**.

## 0.68.0 (2026-12-19)
- Neu für Menüs: **Statistik-Befehle** (`usage`, `daystats`, `msgstats`, `yearstats`, `sysinfo`, `levels`, `lastuploads`) und **einzelne Top-Listen**, dazu „meiste Downloads“ und „Nachrichten je Anruf“.

## 0.67.1 (2026-12-19)
- Handbuch: Bedingung `y` bei den Zugriffs-Ausdrücken ergänzt, Mystic-Vergleich zu Echtnamen berichtigt.

## 0.67.0 (2026-12-19)
- Neu in Menüs: **Pfeiltasten je Punkt frei verdrahten** (Grid) und die Befehle **`msg_board`** und **`msg_post`** für ein festes Brett.

## 0.66.0 (2026-12-19)
- Neu in Menüs: **Zugriffsschutz je Menü mit Ausweichmenü**, **globale Punkte** und eine Befehlskette **nach jedem Punkt**.

## 0.65.0 (2026-12-19)
- Neu in Menüs: **Ja/Nein- und Kennwortfragen**, eine **Bedingung je Befehl**, `break`, `text`, `pause`, `callers:Anzahl`.
- Neu: Die Menüs **`login`** und **`logoff`** laufen von selbst.

## 0.64.0 (2026-12-19)
- Neu: Die BBS **beantwortet PING-Netmails**, kennzeichnet ausgehende Post mit der **Zeitzone** und weist beim Schreiben darauf hin, dass Netmail nicht sicher privat ist.
- Neu (Hub): Unzustellbare Netmail geht **mit Begründung an den Absender zurück**.

## 0.63.0 (2026-12-19)
- Neu: **Netze mit Echtnamenpflicht**: je Netz einstellbar, dass unter dem echten Namen geschrieben wird.
- Neu: Downloads unterstützen **Ymodem-G** (ohne Bestätigung je Block, deutlich schneller): im Terminalprogramm einfach Ymodem-G wählen.
- Neu: Dateilisten lassen sich **nach Namen sortieren** (Einstellung).
- Neu: `files-pack` entfernt Dateieinträge, deren Datei fehlt (ohne `--yes` nur Anzeige).
- Neu: Ereignis-Aktion **Textdatei in ein Brett posten**.

## 0.62.0 (2026-12-19)
- Neu bei Ereignissen: **stündlich**, mehrere Programme nacheinander, **verpasste Läufe nachholen**.
- Neue Aktionen: **Durchsage an alle**, **Anrufer warnen und abmelden**, AreaFix- und FileFix-Listen anfordern.
- Die Übersicht warnt bei **fehlgeschlagenen Ereignissen**; `semaphore:-name` löscht ein Signal.
- Behoben: Ein misslungener Anruf zählt beim Ereignis „Uplinks abrufen“ als fehlgeschlagen.

## 0.61.0 (2026-12-19)
- Neu: Ereignisse können auf **Signale (Semaphoren)** warten, zum Beispiel neue Nachricht, neue Mail, angekommene Pakete, Upload oder neuer Benutzer. Damit geht eigene Post sofort raus.
- Neu: Menübefehl `semaphore:name` zum Setzen eigener Signale.

## 0.60.0 (2026-12-19)
- Neu: **Ereignisse lassen sich in der Oberfläche bedienen** (Werkzeuge → Ereignisse): Liste mit letztem Lauf und Ergebnis, „Jetzt“ ausführen, ein- und abschalten, löschen und ein Formular für neue Einträge.
- Neu: Die Liste zeigt den **nächsten Lauf als Countdown** und erklärt, **was jedes Ereignis tut**.
- Neu: **Eingebaute Aktionen** für Ereignisse (`action` statt `command`): Sicherung, Wartung, Bereinigung, Mass-Upload und Uplinks abrufen.

## 0.59.0 (2026-12-19)
- Neu: **Beschreibungen für automatisch angelegte Bretter und Dateibereiche.** `Areadesc` aus der TIC-Datei und die Listen von AreaFix und FileFix des Hubs („Liste anfordern“) liefern den Text. Er wird bei neuen Bereichen gleich eingetragen und ersetzt bei vorhandenen nur die Standardzeile „FidoNet echo …“. Eigene Beschreibungen bleiben unangetastet.

## 0.58.0 (2026-12-19)
- Behoben: **In den gerahmten Listen (Bretter, Dateibereiche, Dateilisten) war der Lightbar-Balken nicht zu sehen.** Er bekam die Farbe des Rahmens statt der eigenen Balkenfarbe und hatte dadurch keinen Hintergrund. Jetzt gilt die Balkenfarbe aus dem Profil, der Einstellung der BBS oder dem Theme.
- Neu: **Dateibereiche bestellen in der Oberfläche** (Netzwerk → Bereiche, unter „FileFix bei …“): Namen eintragen, „Bestellen“ oder „Abbestellen“. Die Anfrage geht als Netmail an den FileFix des Uplinks.

## 0.57.1 (2026-12-19)
- Neu: **Bretter und Dateibereiche im Ordner eines Netzes stehen alphabetisch.** Neue Bretter und Dateibereiche reihen sich nach ihrem Namen ein (ohne Rücksicht auf Groß- und Kleinschreibung); bereits angelegte werden beim ersten Start einmal geordnet. Hast du die Reihenfolge von Hand geändert, bleibt sie unangetastet.

## 0.57.0 (2026-12-19)
- Neu: **ESC im Editor öffnet ein ANSI-Fenster** mit den Befehlen (Speichern, Als Entwurf ablegen, Abbrechen, Rechtschreibung, Zeile löschen/ausschneiden/einfügen, Absatz umbrechen) statt der Befehlszeile. Das Bild `edit_menu` und das Menü `edit` lassen sich im Panel ändern; neue Aktion `editcmd:<Befehl>`. Ohne Bild bleibt die Befehlszeile.
- Neu: **Der Kopf über dem Text ist ein Bild** (`edit_head`, bis acht Zeilen): `|SU` = Betreff, `|WH` = Brett oder Empfänger. Gilt für Nachrichten, private Post, Netmail und Rundmail.
- Neu: **Anzeigename je Netz** (`title`, Panel: Netzwerk → Netz → Anzeigename): so heißt der Ordner im Nachrichten- und Dateibaum, mit Groß- und Kleinschreibung. Wird er geändert, zieht der Ordner mit allen Brettern um.
- Theme „gehirn“: Kopf und Befehlsfenster im Stil des Themes.

## 0.56.0 (2026-12-19)
- Neu: **Ein Brett öffnet mit der Betreffliste.** Mit Lightbar zeigt ein Brett erst alle Nachrichten mit Nummer, Betreff, Absender und Datum, der Balken steht auf der ersten ungelesenen. Enter öffnet die Nachricht, Q führt zurück in die Liste. Ohne Lightbar bleibt alles wie bisher
- Neu: **Antworten zitieren das Original schon im Text, wie bei E-Mail.** „Am … schrieb Name:“, darunter die Vorlage mit `> ` davor (ohne Signatur, Tearline, Origin-Zeile und Tagline, höchstens 40 Zeilen) und eine Leerzeile zum Weiterschreiben. Gilt für Nachrichten und private Post, im Vollbild- und im Zeileneditor. Das Zitatfenster (Strg-Q) gibt es nur noch, wenn nichts zu zitieren ist
- Neu: **Wird ein weiteres Netz umbenannt, ziehen seine Daten und der Ordner im Nachrichtenbaum mit.** Erkannt wird das Netz an seinen Uplinks. Vorher blieben Abos, automatisch angelegte Bretter und Nodelist beim alten Namen liegen, und der Ordner behielt den alten Namen

## 0.55.3 (2026-12-18)
- Behoben: **Zurückgehaltene Post bekam kein Brett, obwohl das automatische Anlegen an war.** Beim erneuten Prüfen wartender Post wurden nie Bretter angelegt, nur bei neu eintreffender Post. Post, die vor dem Einschalten angekommen war (bei Fidonet 29 Pakete), blieb dadurch für immer liegen. Jetzt legt auch die erneute Prüfung Bretter an (mit Mustern und Tageslimit), und das Einschalten oder Ändern der Muster löst sie aus

## 0.55.2 (2026-12-18)
- SSH: Zusätzlich zu Ed25519 bietet die BBS jetzt RSA- und ECDSA-Hostschlüssel und CBC-Chiffren an, damit ältere Terminalprogramme (SyncTERM) per SSH verbinden können

## 0.55.1 (2026-12-18)
- Neu: **Alle Spiele als Punkte einfügen** im Menü-Editor. Jedes Door wird ein eigener Menüpunkt, den man umbenennen, anders belegen, verschieben oder löschen kann; die Spieleliste ist so nicht mehr eine einzige automatische Liste

## 0.55.0 (2026-12-18)
- Geändert: Die **Spieleliste ist ein Menü** („doors“ in der Menü-Werkstatt). Bisher hatte sie ein ANSI-Bild mit festen, nicht einstellbaren Plätzen und kein Menü. Jetzt stellst du ANSI-Datei, Spalten, erste Zeile, Zeilen je Spalte und Breite dort ein; die Doors des Anrufers erscheinen als Menüpunkte `door:Taste`, dazu feste Punkte wie „Zurück“. Einzelne Spiele lassen sich mit `x`/`y`/`width` in `doors.json` an eine eigene Stelle setzen. Neu im Menü-Editor: „Spiele des Anrufers einfügen“; das Anordnungsfenster zeigt die Spielplätze gestrichelt
- Die Taste Enter in der Spieleliste startet jetzt das markierte Spiel (die Spiele stehen oben, „Zurück“ mit Taste Q darunter)

## 0.54.1 (2026-12-18)
- Neu: **FILE_ID.DIZ** für alle Download-Pakete. Jedes `.zip` enthält sie ganz oben, dazu gibt es `…-linux.zip` und `…-debian.zip` (das `.deb` mit FILE_ID.DIZ); damit lassen sich die Pakete in die Dateibereiche einer Mailbox laden und beschreiben sich selbst. Die Datei liegt auch im Hauptordner des Projekts und wird beim Bauen mit der Version neu geschrieben (45 Zeichen breit, 14 Zeilen, Rahmen und Blöcke in CP437, ohne Steuerzeichen)

## 0.54.0 (2026-12-18)
- Neu: **Punkte auf dem Bild anordnen** in der Menü-Werkstatt. Zeigt die ANSI-Datei des Menüs; Punkte setzt man mit einem Klick und verschiebt sie mit der Maus (Spalte und Zeile landen in x und y). So lässt sich ein neuer Punkt, etwa „MRC Chat“ mit `door:C`, ohne Zahlenrechnen ins Bild setzen

## 0.53.1 (2026-12-18)
- Neu: Handbuchseite „MRC-Chat mit uMRC“; `door:KENNUNG` startet auch **ausgeblendete** Doors (Stufe und Gruppen gelten weiter), so liegt ein Door wie der MRC-Chat im Hauptmenü statt in der Spieleliste

## 0.53.0 (2026-12-18)
- Neu: **Socket-Handle für Doors** (`"socket": true`, nur macOS/Linux). Das Programm bekommt wie bei Mystic ein Handle, dessen Nummer in DOOR32.SYS und als `{socket}` steht; im Door-Editor als „Socket-Handle statt Pipes“. Damit laufen Door32-Programme wie uMRC (Multi-Relay Chat)
- Behoben (Tests): zwei Tests auf das gewollte Verhalten von 0.49 bis 0.51.1 angepasst (Dateien, die keine Post sind, kommen nach `other/`; abgelegte Dateien zählen ab dem Ablage-Tag)

## 0.52.0 (2026-12-18)
- Neu: **Reiter in der Übersicht.** Statistik (14 Tage, Anmeldungen nach Uhrzeit, Fleißigste, größte Bretter), Live-Netz (Verbindungen, Ordner und Uplinks je Netz mit „Jetzt abrufen“) und Ereignisse (Betriebsprotokoll und Verwaltung, filterbar)
- Neu: **Menü-Werkstatt mit Aktionsauswahl.** „Aktion wählen …“ zeigt alle Funktionen der BBS mit Beschreibung; `goto`/`gosub` fragen das Zielmenü ab
- Neu: **Mystic-Kürzel** als Aktionen (GO, GS, GR, FA, MN, MC …) und die Aktion **`door:KENNUNG`**, die ein Door direkt startet
- Geändert: Die Seitenleisten-Gruppe „FidoNet“ heißt jetzt **Netzwerk** (Netze und Uplinks, Bretter, Dateien); die Uplink-Karte ist aufgeräumt (Passwörter, Netmail, Hub, Dateien in aufklappbaren Gruppen)
- Behoben: Die **Benutzerzahl** in der Übersicht zählte gelöschte (anonymisierte) Konten mit

## 0.51.1 (2026-12-18)
- Behoben: **Abgelegte Dateien des Hubs wurden zu früh gelöscht.** Dateien in `other` (zum Beispiel `.tic` und ZIPs, solange TIC aus ist) wurden nach 30 Tagen gelöscht, gerechnet vom Zeitstempel, den der Hub der Datei mitgibt, nicht vom Tag des Eingangs. Alte Dateien eines Hubs waren so sofort wieder weg. Jetzt zählt der Tag, an dem die BBS sie abgelegt hat

## 0.51.0 (2026-12-18)
- Neu: **Dateibereiche für neue TIC-Bereiche automatisch anlegen** (Schalter je Netz, wie bei den Brettern). Kommt von deinem Uplink eine Datei für einen unbekannten TIC-Bereich, legt die BBS den Dateibereich an und trägt ihn beim Uplink ein. Nur mit richtigem TIC-Passwort, nur für Uplinks, die du selbst anrufst, und nur für Bereiche, die zu den Mustern passen
- Neu: **Ordner je Netz.** Automatisch angelegte Bretter und Dateibereiche kommen in einen Ordner mit dem Namen des Netzes (zum Beispiel „Fidonet“) und stehen im Nachrichten- und im Dateimenü gesammelt darunter. Abschaltbar
- Geändert: Bretter und Dateibereiche teilen sich das Tageslimit für neue Bereiche

## 0.50.0 (2026-12-18)
- Behoben: **Antworten auf Netmail gehen jetzt als Netmail zurück.** Bisher meldete das Postfach bei „Antworten“ nur „Benutzer nicht gefunden“, weil der Absender („Name (2:240/1)“) kein lokaler Benutzer ist. Jetzt setzt die BBS Name und Adresse selbst ein, der Betreff wird „Re: …“, und die Antwort liegt im Netmail-Ausgang
- Neu: **Netmail ist in der Postfachliste mit `@` vor dem Absender gekennzeichnet**, normale Post nicht

## 0.49.0 (2026-12-18)
- Neu: **„Rückblick 2 Tage“ und „Rückblick 7 Tage“** beim Uplink (AreaFix `%RESCAN D=n`, wie bei Mystic). Der Hub schickt die Nachrichten der letzten Tage aller abonnierten Echos noch einmal. Zusammen mit „Bretter automatisch anlegen“ entstehen so sofort die Bretter für alle aktiven Echos, mit Inhalt

## 0.48.0 (2026-12-18)
- Neu: **Bretter für neue Echos automatisch anlegen** (wie bei Mystic). Je Netz unter „Weitere Einstellungen“ einschaltbar. Kommt von einem deiner Uplinks Post für ein Echo ohne Brett, legt die BBS das Brett an (Kürzel aus dem Echonamen, höchstens 20 Zeichen, eindeutig) und trägt es beim Uplink als abonniert ein. Die Post kommt sofort an, auch aus großen Bündeln
- Schutz: nur Echos, die zu den eingestellten Mustern passen (Standard `*`, zum Beispiel `*.GER FSX_*`), höchstens 500 neue Bretter je Tag (einstellbar bis 5000), und nur für Gegenstellen, die du selbst anrufst, nie für Downlinks
- Die automatisch angelegten Bretter stehen in `data/ftn/auto_areas.json` (Fidonet-Zusatznetze unter `nets/<Name>/`), nicht in `ftn.json`, und bleiben nach einem Neustart erhalten

## 0.47.0 (2026-12-18)
- Behoben: **Ein kaputtes Paket verdirbt nicht mehr das ganze Bündel.** Bisher wurde ein Bündel mit Tausenden guten Paketen als unbrauchbar abgelegt, sobald ein einziges Paket Fehler hatte (zum Beispiel „unterminated string“). Jetzt wird nur dieses Paket übersprungen (und gezählt), der Rest wird verarbeitet; bis zu drei kaputte Pakete je Bündel werden zur Untersuchung im Ordner `bad` aufgehoben
- Behoben: Felder, die länger sind als im Paketformat vorgesehen (Name, Betreff), führen nicht mehr zum Fehler, sondern werden gekürzt
- Behoben: ein zu großer oder zu stark gepackter Eintrag im Bündel überspringt nur diesen Eintrag
- Neu: AreaFix-Befehle `%LINKED` und `%UNLINKED` (wie bei Mystic) für Anfragen an deine BBS; in der Oberfläche beim Uplink die Knöpfe „Meine Bretter“ und „Noch nicht bestellt“
- Neu: **FileFix-Anfragen** an den Uplink aus der Oberfläche (Liste, Meine Bereiche), mit demselben Passwort wie AreaFix

## 0.46.1 (2026-12-18)
- Schneller: Beim Empfang vieler kleiner BinkP-Rahmen (zum Beispiel 512 Byte von einem Mystic-Hub) wird je Rahmen nicht mehr auf ein Zeitlimit-Objekt gewartet. Der Empfang braucht damit rund ein Zwanzigstel der Rechenzeit, das entlastet vor allem den Raspberry Pi bei großen Bündeln

## 0.46.0 (2026-12-18)
- Neu: **Große Bündel (Rückstau beim Hub) werden abgeholt und Paket für Paket verarbeitet**, ohne die BBS anzuhalten. Grenzen: 1 GB je Datei (vorher 32 MB), 2 GB je Anruf, 512 MB freier Platz
- Neu: Einstellung je Netz **„Post für Echos ohne Brett“**: automatisch (aufheben, aus großen Bündeln verwerfen), immer aufheben, immer verwerfen. Verworfenes steht auf der Seite Echomail und im Poll-Protokoll
- Geändert: bis zu 50 000 Nachrichten je Paket (vorher 2000); zu viele Nachrichten sind kein Fehler mehr; Zip-Bomben-Schutz nach Packverhältnis statt Gesamtgröße
- Geändert: ist die Ablage für zurückgehaltene Post voll, zählt der Rest als verworfen statt als Fehler, mit einer Warnung je Durchgang

## 0.45.1 (2026-12-18)
- Behoben: Anruf brach bei einem Hub mit großem Rückstau mit „unexpected data frame“ ab, wenn dieser eine Datei über 32 MB anbot. Solche Dateien werden jetzt sauber übersprungen, der Anruf läuft weiter
- Neu: Mehrere Netze bei demselben Hub rufen nacheinander an statt gleichzeitig
- Neu: Bricht ein Anruf ab, steht im Poll-Protokoll `Last frames: …` (letzte Rahmen, ohne Passwörter); leere Datenrahmen sind kein Fehler mehr

## 0.45.0 (2026-12-18)
- Neu: **Post für Echos ohne Brett wird zurückgehalten** statt verworfen (`data/ftn/held`). Die Seite Echomail zeigt, welche Echos wie viele Nachrichten warten; nach dem Anlegen des Bretts und einem Neustart werden sie einsortiert (ohne Dubletten). Grenzen: 30 Tage, 5000 Pakete, 256 MB
- Neu: `.tic`-Dateien, Knotenlisten und andere Dateien, die keine Post sind, liegen in `data/ftn/other` statt als „unbrauchbar“ in `bad`; abgelehnte `.req` bleiben in `bad`
- Geändert: Toss-Zähler um `held` und `other` erweitert

## 0.44.0 (2026-12-18)
- Neu: **Poll-Protokoll im Stil von Mystic** (`data/logs/fidopoll.log`): Verbindung, Angaben der Gegenstelle, Dateien, Sitzungsende, Fehlergründe, auch bei Anrufen *bei* dir. In der Oberfläche beim Uplink der Knopf „Protokoll“ und unter System → Protokoll
- Neu: „Jetzt abrufen“ meldet, wenn die laufende BBS noch eine ältere Einstellung hat (Rechner, Port, TLS, Passwort), statt mit ihr anzurufen
- Geändert: Phosphor meldet sich bei der Gegenstelle mit seiner echten Versionsnummer

## 0.43.0 (2026-12-18)
- Neu: Knopf **„Jetzt abrufen“** je Uplink (FidoNet → Server und Echomail). Der Anruf läuft in der laufenden BBS; die Oberfläche zeigt „läuft …“ und danach Zeit und Ergebnis. Das Ergebnis jedes Anrufs, auch der automatischen, steht in `data/ftn/last_poll.json`

## 0.42.0 (2026-12-18)
- Neu: **Domain je Netz** (`domain` in `ftn.json`, Feld „Domain“ unter FidoNet → Server). Mit Domain meldet sich die BBS bei BinkP als `21:1/100@fsxnet`. Leer: wie bisher

## 0.41.0 (2026-12-18)
- Neu: **Protokoll einstellbar** (`log_level`, `log_max_kb`, `log_keep`), **BinkP-Zeiten einstellbar** (`binkp_timeout`, `binkp_session_minutes`), **Ort der BBS** (`bbs_location`, Variable `|BL`)
- Neu: Die Übersicht zeigt je Port, ob er auf diesem Rechner antwortet

## 0.40.0 (2026-12-18)
- Neu: Origin-Zeile **je Echo** (`areas` → `origin` in `ftn.json`), sonst die des Netzes, sonst der BBS-Name
- Neu: Handbuchseite „Phosphor und Mystic: wo steckt was“

## 0.39.0 (2026-12-18)
- Neu: **Limits pro Sicherheitsstufe**. Die Seite „Stufen“ legt je Stufe Minuten, Download-MB, Nachrichten, **Anrufe pro Tag**, Ratio-Faktor, Start-Guthaben, Time Bank und Start-Menü fest (`config/levels.json`, gilt sofort). Vorrang: Benutzer vor Stufe vor allgemeiner Einstellung; ohne Datei ändert sich nichts

## 0.38.0 (2026-12-18)
- Neu: **Schutz vor Angriffen**. Sperre einer Adresse nach zu vielen Verbindungen in kurzer Zeit (auch ohne Anmeldeversuch), Zeit bis zur Anmeldung, **Länder sperren** über Adresslisten (`phosphor countries ru cn`), eigener Text für gesperrte Anrufer (`config/blocked.txt`) und ein Programm bei jeder IP-Sperre, zum Beispiel für die Firewall. Alles ist standardmäßig aus; Handbuch „Sicherheit“

## 0.37.0 (2026-12-18)
- Neu: Die Übersicht der Steuer-Oberfläche zeigt, ob **Zmodem (lrzsz), Entpacker (7-Zip), DOSBox-X, asyncssh, openssl und pywebview** vorhanden sind. Fehlendes wird mit dem **Installationsbefehl für dein System** (Linux/Raspberry Pi, macOS, Windows) und einem Kopieren-Knopf angezeigt; rot, wenn die Einstellungen es brauchen

## 0.36.2 (2026-12-18)
- Behoben: Auf der Übersicht der Steuer-Oberfläche stand oben das Wort „null“, wenn es keine neue Version gibt (der leere Hinweis wurde als Text eingesetzt). Leere Bausteine werden jetzt überall übersprungen
- Behoben: Das App-Fenster der Steuer-Oberfläche (zum Beispiel auf dem Raspberry Pi) blieb leer, wenn der Browser-Speicher dort nicht erlaubt ist: Menü und Inhalte erschienen nicht. Die Handbuch-Sprache wird jetzt ohne Speicher auf Deutsch vorbelegt, statt das Skript abzubrechen

## 0.36.1 (2026-12-18)
- Neu: Die Steuer-Oberfläche weist auf eine **neuere Version** hin (Übersicht und Anzeige unten links). Sie fragt höchstens alle 12 Stunden anonym bei GitHub nach und lädt nichts; abschaltbar unter Einstellungen → „Auf neue Versionen hinweisen“

## 0.36.0 (2026-12-18)
- Neu: **Farbe des Auswahlbalkens** einstellbar: pro Anrufer im Profil (Taste `C`), pro Menü und pro Punkt in der Menü-Werkstatt, für die ganze BBS unter Einstellungen und per Theme (`bar.color`). Namen oder Codes wie `|20|15`
- Neu: **Door-Verwaltung** in der Steuer-Oberfläche: Spiele mit Pfeilen umordnen, ausblenden (`"hidden"`) und doppelte Tasten sofort erkennen
- Neu: Menü-Werkstatt: **Menü als neues Menü kopieren**; Balkenfarbe pro Menü; die Menüprüfung kennt `bar`

## 0.35.4 (2026-12-18)
- Behoben: Im Spielemenü mit ANSI-Bild (zum Beispiel Theme „gehirn“) schob die Eingabezeile in der letzten Zeile das ganze Bild bei Fenstern mit 24 Zeilen um eine Zeile hoch. Beim Bewegen des Balkens erschienen Einträge doppelt und zwei Balken zugleich. Die Eingabezeile wird jetzt ohne Zeilenumbruch in die letzte Zeile gesetzt; hat das Bild keine freie Zeile, zeigt die BBS die normale Liste

## 0.35.3 (2026-12-18)
- Behoben: Auf Python 3.12/3.13 (Raspberry Pi OS Trixie) wurde der Anrufer getrennt, wenn ein Door beendet war ("read() called while another coroutine is already waiting"). Abgebrochene Eingaben geben den Lesezugriff jetzt vollständig frei

## 0.35.2 (2026-12-18)
- Steuer-Oberfläche erkennt eine als systemd-Dienst laufende BBS (kein Portkonflikt-Fehlalarm mehr) und steuert sie mit `sudo -n systemctl`; der Einrichtungsassistent legt dafür auf Wunsch eine eng begrenzte sudo-Regel an

## 0.35.1 (2026-12-18)
- Einrichtungsassistent: Wo pip gesperrt ist (Debian, Raspberry Pi OS, Ubuntu), werden Zusatzpakete per `apt` installiert; ohne Bildschirm wird pywebview nicht angeboten

## 0.35.0 (2026-12-18)
- Einrichtungsassistent `phosphor setup` und Doppelklick-Dateien für Windows, macOS, Linux; Verknüpfung „Phosphor BBS“ (Desktop, Startmenü, Anwendungsmenü), Start beim Hochfahren als Dienst
- `phosphor remote`: Steuer-Oberfläche einer BBS auf dem Raspberry Pi per SSH-Tunnel auf dem eigenen Rechner öffnen

## 0.34.0 (2026-12-18)
- Zwei Mehrspieler-Doors werden mitgeliefert und bei `init` eingetragen: Funkstille (F) und Spurlos (S)

## 0.33.0 (2026-12-18)
- Lightbar in allen Auswahlmenüs: Doors, Befehlszeilen (Nachrichten, Post, Dateien, Sysop), Theme-Wahl, Anmeldemenü

## 0.32.1 (2026-12-17)
- Handbuchseite „Die BBS online stellen“

## 0.32.0 (2026-12-17)
- Sicherungen mit DOS-Doors ziehen auf andere Rechner um: Spielordner relativ zur Instanz; alte volle Pfade werden unter `doors/` wiedergefunden

## 0.31.0 (2026-12-17)
- Warnung bei fehlendem Entpacker (Protokoll und Übersicht), `Entpacker installieren.bat` für Windows

## 0.30.0 (2026-12-17)
- ARJ, LHA, 7z, RAR: automatische Wahl eines vorhandenen Entpackers (7-Zip, bsdtar), Befehl `archivers`, 7-Zip im Installationsskript, `descriptions` trägt fehlende Beschreibungen nach

## 0.29.0 (2026-12-17)
- DNS-Sperrlisten, anonymes FTP, STARTTLS für POP3 und NNTP, QWKE, BinkP-Wiederaufnahme, Maus in Menüs, Rechtschreibprüfung

## 0.28.0 (2026-12-17)
- Einzelne Benutzer ohne Leerlaufgrenze (Benutzereditor `N`)

## 0.27.0 (2026-12-17)
- Top-Listen als Anzeigedatei schreiben (`toplists`)

## 0.26.0 (2026-12-17)
- Passwort per E-Mail zurücksetzen (`password_reset`, standardmäßig aus)

## 0.25.0 (2026-12-17)
- Echolisten importieren (`import-echos`, FIDONET.NA und FILEBONE.NA)

## 0.24.0 (2026-12-17)
- Ausgehendes Telnet als Menüaktion (`telnet:host:port`)

## 0.23.0 (2026-12-17)
- Download-Warteschlange: „Laden und auflegen“ (`H`)

## 0.22.0 (2026-12-17)
- Textdateien in ZIP-Archiven direkt lesen

## 0.21.0 (2026-12-17)
- Bis zu fünf Entwürfe; „als Entwurf speichern“ (ESC `M`, `/e`)

## 0.20.0 (2026-12-17)
- AreaFix: `%ALL`, `%-ALL` und `%RESCAN`

## 0.19.0 (2026-12-17)
- Themes können ein eigenes ANSI-Bild für das Spielemenü mitbringen

## 0.18.0 (2026-12-17)
- ANSI-Galerie mit SAUCE-Angaben (Hauptmenü `A`)

## 0.17.0 (2026-12-17)
- Lesezeiger setzen: alles gelesen oder ab einem Datum neu (Nachrichtenmenü `Z`)
- Nachrichten weiterleiten (`F`) und privat beantworten (`M`)
- Editor: Absatz umbrechen, Zeilen ausschneiden und einfügen, wortweise springen und löschen

## 0.16.0 (2026-12-17)
- Eigene Fragen bei der Registrierung (`reg_question1` bis `3`)
- Doors bekommen zusätzlich `CHAIN.TXT`

## 0.15.1 (2026-12-17)
- Handbuch: eigene Seite „Zusatzpakete: SSH und ZModem“

## 0.15.0 (2026-12-17)
- Neu: `Zusatzpakete installieren.command` richtet asyncssh und lrzsz ein
- ZModem wird auch gefunden, wenn Homebrews Ordner nicht im Suchpfad stehen

## 0.14.0 (2026-12-17)
- Netmail-Flags Crash, Hold und Direct für den Sysop
- Behoben: Ein abgebrochener Netmail-Text konnte für ein öffentliches Brett angeboten werden
- Handbuch: veraltete „Nicht dabei“-Angaben berichtigt, FidoNet-Einstieg und Glossar ergänzt

## 0.13.0 (2026-12-17)
- Echo-Gruppen: AreaFix-Freigabe und Bestellung ganzer Gruppen (`@NAME`)

## 0.12.1 (2026-12-17)
- Intern: Der Zeitplaner lässt sich wieder ohne Instanzordner anlegen (Test `test_scheduler_due`)

## 0.12.0 (2026-12-17)
- Auto-Hatch: neue Dateien eines TIC-Bereichs gehen von selbst an die Links

## 0.11.0 (2026-12-17)
- BinkP über TLS (eigener Port, Prüfung per Zertifizierungsstelle oder Fingerabdruck)

## 0.10.0 (2026-12-17)
- Ereignisse: eigene Programme zu festen Zeiten (`config/events.json`)

## 0.9.2 (2026-12-17)
- Behoben: Das Beispiel-Plugin `hello` war seit 0.2.0 nicht erreichbar, weil das Handbuch dieselbe Taste hat; es liegt jetzt auf `I`

## 0.9.1 (2026-12-17)
- Entwürfe aus privater Post werden nicht mehr für öffentliche Bretter angeboten

## 0.9.0 (2026-12-17)
- Menü-Timer: ein Menü führt nach einer Ruhepause selbst Befehle aus

## 0.8.0 (2026-12-17)
- Entwürfe: Text einer unterbrochenen Nachricht bleibt erhalten

## 0.7.0 (2026-12-17)
- Taglines: zufälliger Spruch unter eigenen Nachrichten (Profil `Z`), Liste in der Oberfläche

## 0.6.0 (2026-12-17)
- Node-Nachrichten: kurze Nachricht an Benutzer, die gerade online sind (Hauptmenü `N`)

## 0.5.1 (2026-12-17)
- Handbuch: Suchfeld und Sprachwahl bleiben beim Scrollen stehen, saubere Trefferzeilen, schmale Fenster

## 0.5.0 (2026-12-17)
- Jedes Thema hat eine eigene Seite, geordnet in Rubriken
- Neue Praxisseiten: Nachrichtenbereiche, Dateisammlung, Menü-Werkstatt, DOS-Spiele, FidoNet-Einstieg

## 0.4.0 (2026-12-17)
- Englische Kapitel auf dem Stand der deutschen
- Neu: Anleitungen mit Beispielen und Feldreferenz für `ftn.json`

## 0.3.0 (2026-12-17)
- Handbuch auf Deutsch und Englisch, umschaltbar (Oberfläche, BBS, Befehlszeile, HTML-Export)
- Neue Menübefehle-Referenz: jeder Befehl mit Argument und Beschreibung
- Referenzen zu Einstellungen, Menüs und Befehlszeile in beiden Sprachen

## 0.2.0 (2026-12-17)
**Neu für Anrufer**
- Handbuch in der BBS (Hauptmenü `H`)
- Newscan-Auswahl und Kurzübersicht neuer Nachrichten
- Automatische Terminal-Erkennung, Design-Wechsel
- Absender ignorieren
- Top-Listen und Gesamtdateiliste `FILES.TXT`

**Neu für den Sysop**
- Handbuch in der Steuer-Oberfläche und mit `python3 -m phosphor wiki`
- Rundmail an alle, Pflicht-Umfragen, Zeiten für den Sysop-Ruf
- Doors samt Spielständen in der Sicherung

**Beim Update beachten**
- BBS neu starten; die Datenbank wird automatisch umgestellt. Vorher sichern.
- Eigene `menus.json` bekommen die neuen Punkte nicht von selbst.

## 0.1.0
Erste Fassung: Telnet/TLS/SSH/Web, Nachrichten, Dateien, Chat, Doors, FidoNet, QWK, Gateways, Steuer-Oberfläche.
