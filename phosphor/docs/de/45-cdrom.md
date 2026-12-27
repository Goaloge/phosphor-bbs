# BBS-CDs einbinden

Alte BBS-CDs (Shareware-Sammlungen) lassen sich als Dateibereiche anbieten: direkt aus der **ISO-Datei** oder aus einem **kopierten CD-Ordner**. Nichts muss entpackt oder eingehängt werden.

## Einlegen

1. Die ISO-Datei (oder den Ordner) auf den Rechner der BBS legen, am besten nach `data/files/cd/` in der Instanz. Andere Orte müssen als erlaubter Ordner (`file_roots`) freigegeben sein. Vom Mac aus zum Beispiel:

   `scp meine-cd.iso benutzer@pi:bbs/data/files/cd/`

2. Im Backend **Bereiche → CD-Laufwerk** öffnen, die Datei wählen und auf **Ansehen** klicken: Du siehst die Zahl der Dateien und Verzeichnisse.
3. Titel, Sichtstufe und Download-Stufe einstellen, dann **CD einlegen**.

Es entsteht ein Ordner **„CD: Titel“** mit einem Dateibereich je Verzeichnis. Beschreibungen kommen aus den Indexdateien der CD (`FILES.BBS`, `00_INDEX.TXT` …) aus der Dateidatenbank `FILES.DAT` (zum Beispiel auf den Night-Owl-CDs) und aus `FILE_ID.DIZ` in ZIP-Archiven. Für eine schon eingelegte CD holt **Beschreibungen neu einlesen** sie nach, ohne die Bereiche anzutasten.

## Gut zu wissen

- Die CD wird nur gelesen. Uploads sind gesperrt, und „Datei löschen“ entfernt nur den Eintrag.
- Aus einer ISO wird eine Datei erst beim Herunterladen oder Ansehen geholt; der Zwischenspeicher `data/cdcache` bleibt unter 500 MB.
- CD-Dateien zählen nicht als „neue Dateien“ und werden deshalb auch nicht in die Netze gemeldet.
- **Auswerfen** entfernt Ordner und Bereiche; die ISO-Datei bleibt liegen.
- Gelesen werden ISO-9660 mit Joliet- oder Rock-Ridge-Namen. Roh-Abbilder (`.bin`, 2352 Bytes je Sektor) und reine Mac- oder UDF-Scheiben gehen nicht.
- Höchstens 40 000 Dateien und 1000 Verzeichnisse je CD.
- **Rechte:** Auf vielen alten CDs liegt auch Material, das nicht weitergegeben werden darf. Sieh dir eine CD an, bevor du sie öffentlich anbietest.
