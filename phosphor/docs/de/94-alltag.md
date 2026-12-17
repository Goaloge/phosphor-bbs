# Sysop-Alltag

Die meisten Aufgaben gehen in der Steuer-Oberfläche **oder** im Sysop-Menü der BBS (Hauptmenü `S`).

## Neuen Benutzer prüfen oder befördern
1. Oberfläche → Benutzer (oder `S` → `U`).
2. Benutzer wählen, Stufe ändern, speichern. Die Änderung gilt sofort.

## Jemanden sperren
Benutzer wählen → sperren. Angemeldete werden innerhalb von Sekunden getrennt. Gegen eine Adresse hilft die IP-Blacklist (`S` → `I` oder Werkzeuge).

## Passwort zurücksetzen
Am Benutzer in der Oberfläche, oder bei gestoppter Oberfläche `python3 -m phosphor passwd <Name>`.

## Bereich anlegen
1. Oberfläche → Bereiche → Nachrichten oder Dateien.
2. Ordner anlegen, falls gewünscht, dann den Bereich mit Kürzel und Name.
3. Lese-, Schreib-, Download- und Uploadstufen setzen; bei Bedarf Gruppen oder einen Zugriffs-Ausdruck.

## Uploads freigeben
`S` → `P`. Die Oberfläche weist auf wartende Uploads hin.

## Dateien in großen Mengen einstellen
In den Ordner des Bereichs kopieren und `S` → `E` (oder „Neue Dateien einlesen“). Vorher mit dem Probelauf prüfen.

## Umfrage anlegen und zur Pflicht machen
`S` → `V` → `N`, Frage und Antworten eingeben. Danach `P` und die Nummer, um sie zur Pflicht zu machen. `C` schließt, `R` zeigt das Ergebnis, `D` löscht.

## Rundmail an alle
Private Post → `A`, optional eine Mindeststufe, Betreff und Text, dann bestätigen.

## Zusehen und helfen
`S` → `N` → `S` → Node-Nummer zeigt, was der Anrufer sieht. `T` übernimmt die Tastatur, Strg-C gibt zurück. Alles steht im Audit-Log. Abschaltbar mit `spy_enabled`.

## Ein DOS-Spiel einrichten
Oberfläche → Doors → „DOS-Spiel installieren“. Mehr im Kapitel „Doors“.

## Täglich, wöchentlich, gelegentlich
- **Täglich:** Übersicht ansehen (Warnungen, wartende Uploads).
- **Wöchentlich:** `audit.log` und `bbs.log` überfliegen.
- **Gelegentlich:** eine Sicherung auf ein anderes Gerät kopieren und eine Wiederherstellung an einer Kopie ausprobieren.
