# Der ANSI-Editor

In der Steuer-Oberfläche unter **ANSI-Editor** (oder bei Menüs → ANSI-Dateien → „Im ANSI-Editor“): eigene und eingebaute Bilder öffnen und bearbeiten. Werkzeuge: Stift, Halbblock-Pinsel, Linie, Rechteck, gefülltes Rechteck, Füllen, Text, Auswahl (⌘C/⌘X/⌘V, Pfeile verschieben, Entf), Pipette, Radierer; Rückgängig mit ⌘Z, Speichern mit ⌘S. 16 Vorder- und 8 Hintergrundfarben, CP437-Zeichen, 40 bis 160 Spalten, bis 200 Zeilen.

Gespeichert wird als Pipe-Text nach `themes/<Theme>/screens/`; eine Datei mit dem Namen eines eingebauten Bildes ersetzt dieses (löschen stellt das Original wieder her). „Als .ans exportieren“ schreibt eine klassische CP437-Datei mit SAUCE nach `<Instanz>/export/`. Nutzt ein Menü das Bild, lassen sich die Menüpunkte mit dem Werkzeug „Menüpunkt“ per Klick setzen. Ebenen gibt es nicht; Blinken und 24-Bit-Farben aus fremden Dateien gehen verloren.

## ANSI-Galerie

Im Hauptmenü `A`. Lege Bilder als `.ans` oder `.asc` in den Ordner `gallery/` deiner Instanz (ohne Unterordner, höchstens 512 KB je Datei). Die Liste zeigt Titel, Künstler und Gruppe aus dem SAUCE-Block; ohne diesen steht dort der Dateiname. Breite Bilder werden in ihrer SAUCE-Breite (höchstens 160 Spalten) aufgebaut und brechen auf schmalen Fenstern um. Angezeigt werden bis zu 200 Zeilen. Der Ordner kommt mit in die Sicherung.
