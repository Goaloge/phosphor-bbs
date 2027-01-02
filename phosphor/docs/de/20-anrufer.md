<!-- anrufer -->
# Handbuch für Anrufer

## Verbinden und anmelden
1. Verbinde dich per Telnet, TLS, SSH oder über das Web-Terminal. Empfohlen ist SyncTERM.
2. Wähle die Sprache. Zeichensatz und Farben erkennt die BBS meist selbst, sonst fragt sie (UTF-8, CP437 oder ASCII).
3. Gib deinen Namen (Handle) und dein Passwort ein. Neue Benutzer tippen `NEW` oder `NEU`.

Nach der Anmeldung zeigt die BBS neue Nachrichten, Post, Dateien und Umfragen an. Eine **Pflicht-Umfrage** muss erst beantwortet werden.

## Bedienung
- Ein Menüpunkt wird mit seiner **Taste** gewählt oder mit den **Pfeiltasten** und Enter.
- `?` zeichnet den Bildschirm neu.
- In langen Listen: Pfeile, Bild auf/ab, Pos1/Ende, oder Zahl und Enter. `Q`, Esc oder Pfeil links geht zurück.
- Bei „Taste drücken“ reicht jede Taste.

## Hauptmenü
- `M` Nachrichten, `E` private Post, `F` Dateien, `C` Chat, `G` Doors und Spiele
- `O` One-Liner-Wand: kurze Sprüche für alle
- `W` wer ist online, `L` letzte Anrufer, `T` Top-Listen
- `N` kurze Nachricht an jemanden, der gerade online ist
- `V` Umfragen, `B` BBS-Liste, `R` Regeln, `H` diese Hilfe
- `P` dein Profil, `Q` auflegen

## Beim Auflegen weiterrufen
Hat der Sysop den Anruf-Bildschirm eingerichtet, erscheint nach `Q` die BBS-Liste: **Enter** ruft die markierte BBS per Telnet an (mit Rückfrage, `Strg-]` bringt dich zurück), `Z` führt zurück ins Hauptmenü, `Q` oder Esc legt auf. Er erscheint nur, wenn du anwählen darfst und die Liste Einträge hat.

*Für den Sysop:* im Backend „BBS-Liste: Anwählen erlauben“ einschalten und im Menü `logoff` im Feld „Beim Betreten ausführen“ `dialout` eintragen. Ein eigenes Kopfbild heißt `head_dialout`. Wieder entfernen: das Feld leeren und speichern, dann legt `Q` direkt auf.

## Nachrichten
- Die Nachrichtenliste zeigt Betreff, Von, An und Datum; ist in der gewählten Zeile etwas zu lang, läuft die ganze Zeile (Betreff, von, an) als Laufschrift. Antworten tragen „Re:“. Ein Stern davor heißt ungelesen (ab 1.0.57; das Zeichen stellt der Sysop unter „Darstellung“ ein).
- `A` Bereiche durchgehen. Beim Lesen kannst du blättern, antworten, neu schreiben, die Liste zeigen (`L`), zu einer Nummer springen (`J`) und eigene Beiträge löschen (`D`). Antworten hängen zusammen: Über der Nachricht steht, worauf sie antwortet; `O` springt zur Vorlage, `E` zur ersten Antwort darauf und `X` zur nächsten Antwort auf dieselbe Vorlage.
- `N` liest alle neuen Nachrichten Bereich für Bereich.
- `K` Kurzübersicht: alle neuen Nachrichten als Liste. Nummer liest, `M` markiert alles als gelesen. Liest du eine neuere vor einer älteren, bleibt sie als neu markiert.
- `B` wählt, welche Bereiche durchsucht werden. Neue Bereiche sind automatisch dabei.
- `F` Volltextsuche in Betreff, Text und Absender.
- `D` / `U` / `S`: Offline-Mail im QWK-Format laden, Antworten hochladen, Bereiche dafür wählen.
- `T` FidoNet-Netmail (private Post ins Netz; ein abgebrochener Text wird nur beim Post-Schreiben wieder angeboten), `L` Nodelist durchsuchen (Name, Sysop, Ort oder Adresse; `*` und `?` als Platzhalter, z. B. `21:*`; Enter blättert, `Q` beendet; hinter jedem Treffer steht das Netz, ab 1.0.52), `I` Internet-E-Mail (nur, wenn eingerichtet).

## Der Editor
Mit ANSI öffnet sich ein Vollbild-Editor. Er bricht Zeilen selbst um. **Esc** zeigt die Befehle: speichern, abbrechen, zitieren, Zeile löschen. Ohne ANSI gilt der Zeileneditor: `/S` speichert, `/A` bricht ab, `/L` zeigt den Text, `/D 3` löscht Zeile 3.

Bricht die Verbindung beim Schreiben ab, bietet die BBS beim nächsten Schreiben den Text wieder an.

## Private Post
Mit ANSI und Lightbar wählst du eine Nachricht mit den Pfeiltasten aus: **Enter** liest, `W` schreibt, `S` zeigt gesendete Post, `D` löscht (mit Rückfrage), `Q` geht zurück. Eine Nummer mit Enter geht auch. Ohne Lightbar tippst du die Nummer. Gesendete Post lässt sich zurückziehen, solange sie ungelesen ist.

## Dateien
- `A` Bereiche, `N` neue Dateien, `S` Suche, `M` alle Dateien als Master-Liste
- `L` Gesamtliste als `FILES.ZIP` herunterladen: eine Textdatei je Dateibrett, dazu `FILES.TXT` mit allem
- `B` Download-Warteschlange: in Listen legt `A` Dateien hinein, dort werden alle zusammen geladen.
- In Dateilisten: Leertaste markiert, `D` lädt, `V` zeigt eine Textvorschau, `Z` den Inhalt eines Archivs.

**Übertragung:** Zmodem ist am bequemsten, Ymodem und Xmodem gehen auch. Ein Upload wird in der Regel erst nach Freigabe durch den Sysop sichtbar.

## Chat
`/who` wer ist da, `/rooms` Räume, `/join raum`, `/me tut etwas`, `/msg name text` privat, `/page` ruft den Sysop (eventuell nur zu bestimmten Zeiten), `/quit` verlässt den Chat.

## Dein Profil
- `I` Daten ansehen, `E` ändern, `P` Passwort, `L` Sprache
- `S` Signatur, die an deine Nachrichten gehängt wird
- `Z` Tagline: ein zufälliger Spruch unter deinen Nachrichten
- `T` Time Bank: ungenutzte Minuten aufsparen
- `M` Menü-Bedienung (Lightbar, nur Hotkeys, Taste + Enter)
- `G` Bildschirmgröße, `R` Standard-Übertragungsprotokoll, `D` Design wechseln
- `X` Absender ignorieren: deren Nachrichten und Post siehst du nicht mehr
- `B` E-Mail-Adresse bestätigen

## Wer kommt dazu?

Meldet sich jemand an, sehen die anderen Angemeldeten eine Zeile ganz oben am Bildschirm. Wer gerade in einer Door ist (oder ohne ANSI), bekommt sie beim nächsten Menü. Unsichtbare werden nur Sysops gemeldet; wen du ignorierst, dessen Anmeldung siehst du nicht (ab 1.0.53).

## Lightbar in allen Menüs

Wo Punkte in [eckigen Klammern] stehen, kannst du sie auch mit den Pfeiltasten ansteuern: **links/rechts** in Befehlszeilen, in Listen wie dem Door-Menü auch **oben/unten**. **Enter** wählt den markierten Punkt. Die Tasten wirken weiter wie gewohnt. Beim Nachrichtenlesen blättern die Pfeile oben/unten zur vorigen und nächsten Nachricht. Wer im Profil den Menümodus ohne Lightbar wählt, bekommt keine Balken.

In der Brettliste (Lightbar) schreibst du mit `W` direkt in das markierte Brett; in der Nachrichtenliste geht `W` ebenso (ab 1.0.28).

Ein leeres Brett zeigt das Bild `msg_empty`. Du änderst es im ANSI-Editor, der die Bilder nach Themen ordnet; `|XN` setzt den Brettnamen ein (ab 1.0.29).
