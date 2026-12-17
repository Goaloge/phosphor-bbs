# Nachrichten schreiben: der Editor

Mit ANSI und einem Fenster ab 40 × 12 Zeichen öffnen Nachrichten und private Post einen Vollbild-Editor mit Wortumbruch. Pfeile, Pos1, Ende und Bild auf/ab bewegen den Cursor. **ESC** zeigt die Befehle (S speichern, A abbrechen, Q zitieren, D Zeile löschen, K ausschneiden, E einfügen, U umbrechen); direkt gehen Strg-Z, Strg-A, Strg-Q und Strg-Y sowie `/s` und `/a` auf eigener Zeile. Beim Antworten öffnet Strg-Q das Zitatfenster mit dem Original: Enter übernimmt die markierte Zeile, `A` alles, ESC schließt. Manche Programme (Browser-Terminal, Terminal mit Flusskontrolle) fangen Strg-Tasten ab, dann hilft ESC. Ohne ANSI oder mit `fse_enabled` = aus gilt der Zeileneditor.

## Absätze, Zeilen, Wörter

| Taste | Wirkung |
|---|---|
| Strg-B | Absatz neu umbrechen. Leerzeilen und Zitatzeilen (`>`) begrenzen ihn |
| Strg-K | Zeile ausschneiden; direkt hintereinander gedrückt werden mehrere gesammelt |
| Strg-U | Ausgeschnittenes vor der Cursorzeile einfügen (auch mehrfach) |
| Strg-T / Strg-R | ein Wort nach links / rechts |
| Strg-W | Wort links vom Cursor löschen |

Webbrowser und manche Terminals behalten Strg-W, Strg-T oder Strg-R für sich. Umbrechen, Ausschneiden und Einfügen gehen auch über ESC (U, K, E). Im Zeileneditor gibt es diese Funktionen nicht.

## Entwürfe

Bricht die Verbindung ab, während du schreibst (aufgelegt, Zeitüberschreitung, getrennt), hebt die BBS den bisherigen Text auf.

- Beim nächsten Schreiben fragt sie: „Du hast einen unterbrochenen Entwurf. Text übernehmen?“ Mit `J` steht der Text wieder im Editor, unter dem Betreff, den du gerade eingegeben hast.
- Mit `N` bleibt der Entwurf liegen und wird beim nächsten Mal erneut angeboten.
- Nach dem Übernehmen ist er erledigt, sobald du speicherst oder bewusst abbrichst.
- Bis zu **fünf** Entwürfe je Benutzer; der älteste fällt weg. Bei mehreren wählst du aus einer Liste. Einen übernommenen Entwurf ersetzt ein neuer Abbruch.
- Selbst speichern: ESC, dann `M`, im Zeileneditor `/e`. Text aus privater Post oder Rundmail wird nur beim Schreiben von Post angeboten, nie für ein öffentliches Brett. Ein Entwurf aus einem Brett lässt sich überall übernehmen.
- Im Zeileneditor fehlt die Zeile, die noch nicht mit Enter abgeschlossen war.
- Ein bewusster Abbruch (`/a`, ESC) speichert nichts.

## Rechtschreibung

`ESC` `P` oder `Strg-P` springt zum nächsten unbekannten Wort, siehe die Seite „Komfort“ (Rechtschreibprüfung).
