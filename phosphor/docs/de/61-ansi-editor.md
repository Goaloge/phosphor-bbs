# Der ANSI-Editor

In der Steuer-Oberfläche unter **ANSI-Editor** (oder bei Menüs → ANSI-Dateien → „Im ANSI-Editor“): eigene und eingebaute Bilder öffnen und bearbeiten. Werkzeuge: Stift, Halbblock-Pinsel, Linie, Rechteck, gefülltes Rechteck, Füllen, Text, Auswahl (⌘C/⌘X/⌘V, Pfeile verschieben, Entf), Pipette, Radierer; Rückgängig mit ⌘Z, Speichern mit ⌘S. 16 Vorder- und 8 Hintergrundfarben, CP437-Zeichen, 40 bis 160 Spalten, bis 200 Zeilen.

Gespeichert wird als Pipe-Text nach `themes/<Theme>/screens/`; eine Datei mit dem Namen eines eingebauten Bildes ersetzt dieses (löschen stellt das Original wieder her). „Als .ans exportieren“ schreibt eine klassische CP437-Datei mit SAUCE nach `<Instanz>/export/`. Nutzt ein Menü das Bild, lassen sich die Menüpunkte mit dem Werkzeug „Menüpunkt“ per Klick setzen. Ebenen gibt es nicht; Blinken und 24-Bit-Farben aus fremden Dateien gehen verloren.

## ANSI-Galerie

Im Hauptmenü `A`. Lege Bilder als `.ans` oder `.asc` in den Ordner `gallery/` deiner Instanz (ohne Unterordner, höchstens 512 KB je Datei). Die Liste zeigt Titel, Künstler und Gruppe aus dem SAUCE-Block; ohne diesen steht dort der Dateiname. Breite Bilder werden in ihrer SAUCE-Breite (höchstens 160 Spalten) aufgebaut und brechen auf schmalen Fenstern um. Angezeigt werden bis zu 200 Zeilen. Der Ordner kommt mit in die Sicherung.

Mit eingeschalteter Lightbar wählst du das Bild mit den Pfeiltasten und zeigst es mit Enter; danach steht der Balken wieder darauf.

## Lauftexte
Ein Lauftext läuft, während die BBS in einem Menü oder bei „Taste drücken“ auf den Anrufer wartet.

**Im ANSI-Editor:** **+ Lauftext** drücken, Text eingeben, mit dem Werkzeug **Lauftext** auf das Bild klicken. Einstellbar sind Zeile, Spalte, Breite, Tempo (1 bis 20 Zeichen je Sekunde) und Farben, höchstens 8 je Bild (zusammen mit Animationen). Gespeichert wird er als `{{TICKER zeile,spalte,breite,tempo,farbe,grund:Text}}` in der Datei. Beim Export als `.ans` entfällt er.

**Im Text (Textdateien und Texte):** `|TK[Dein Text]` setzt den Lauftext an die Stelle, an der der Befehl steht. Mit Breite und Tempo: `|TK[30,8:Dein Text]`. Die Farbe ist die des letzten Farbcodes davor. Im Text sind keine eckigen Klammern möglich. Platzhalter wie `|UN` werden ersetzt.

Ohne ANSI, im Befehlszeilen-Modus und bei Anzeigen ohne Tastendruck steht der Anfang des Textes still da. Scrollt der Bildschirm weg, hört der Lauftext auf. In Nachrichten von Anrufern wirkt der Befehl nicht.

## Höhe: 24 oder 25 Zeilen

Viele Terminalprogramme belegen eine der 25 Zeilen mit ihrer Statusleiste. Der Rahmen um die Zeichenfläche endet genau am Bildrand (Spalte 80 und letzte Zeile). Die gestrichelte Linie im Editor markiert das Ende von Zeile 24. Ist ein Menübild höher als das Terminal des Anrufers, lässt die BBS Zeilen weg, die der Zeile darüber gleichen (zum Beispiel leere Rahmenseiten), und zwar unterhalb des letzten Menüpunkts, damit oben nichts wegrollt. Gibt es keine solchen Zeilen, fehlt unten das Ende. Am sichersten ist ein Menübild mit höchstens 24 Zeilen.

## Animationen und Blinken

**Im Text:** `|AN[4:-,\,|,/]` wechselt an dieser Stelle viermal je Sekunde zwischen vier Bildern, `|BL[NEU!]` lässt den Text blinken. Die Bilder sind durch Komma getrennt (höchstens 16), die Farbe ist die des letzten Farbcodes davor. Eckige Klammern sind im Inhalt nicht möglich.

**Im ANSI-Editor:** **+ Animation** oder **+ Blinken** drücken, die Einzelbilder eintragen und mit dem Werkzeug **Lauftext** auf das Bild klicken. In der Datei steht `{{ANIM zeile,spalte,tempo,farbe,grund:Bild1,Bild2}}`. Beim Export als `.ans` entfällt die Animation.

Eine Vorschau läuft im ANSI-Editor über den Eingabefeldern und unter **Texte** in der Terminalvorschau.

Zusammen höchstens 8 Lauftexte und Animationen. Sie laufen nur mit ANSI, während auf eine Taste gewartet wird.
