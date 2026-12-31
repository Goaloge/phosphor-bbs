# Nachrichten schreiben: der Editor

Mit ANSI und einem Fenster ab 40 × 12 Zeichen öffnen Nachrichten und private Post einen Vollbild-Editor mit Wortumbruch. Pfeile, Pos1, Ende und Bild auf/ab bewegen den Cursor. **ESC** zeigt die Befehle (S speichern, A abbrechen, Q zitieren, D Zeile löschen, K ausschneiden, E einfügen, U umbrechen); direkt gehen Strg-Z, Strg-A, Strg-Q und Strg-Y sowie `/s` und `/a` auf eigener Zeile. Beim Antworten steht das Original schon als Zitat im Text, wie bei E-Mail: eine Zeile „Am 2026-12-19 14:05 schrieb Name:“, darunter die Vorlage mit `> ` davor (höchstens 40 Zeilen, ohne Signatur, Tearline, Origin-Zeile und Tagline) und eine Leerzeile, auf der du weiterschreibst. Was du nicht brauchst, löschst du mit Strg-K. Im Zeileneditor fragt die BBS „Original zitieren?“ und fügt dasselbe Zitat ein. Manche Programme (Browser-Terminal, Terminal mit Flusskontrolle) fangen Strg-Tasten ab, dann hilft ESC. Ohne ANSI oder mit `fse_enabled` = aus gilt der Zeileneditor.

## Kopf und Befehlsfenster als Vorlagen (ab 0.57.0)

Zwei Bilder bestimmen, wie der Editor aussieht, und beide lassen sich im ANSI-Editor des Panels ändern (Name `edit_head` und `edit_menu`):

- **Kopf über dem Text** (`edit_head`): Bis zu acht Zeilen. `|SU` wird durch den Betreff ersetzt, `|WH` durch das Brett oder den Empfänger. Der Text beginnt unter dem Bild. Fehlt das Bild, steht dort wie früher Betreff und eine Linie.
- **Befehlsfenster bei ESC** (`edit_menu` mit dem Menü `edit`): ESC öffnet ein Fenster über dem Text statt der Befehlszeile. Pfeile und Enter wählen, die Taste am Punkt auch, ESC schließt es. Die Punkte stehen im Menü `edit` (Menü-Werkstatt) an ihrer Stelle im Bild und rufen die Aktion `editcmd:<Befehl>` auf: `save`, `park`, `abort`, `spell`, `delline`, `cut`, `paste`, `reflow` (leer = zurück zum Text). Texte, Farben und Tasten ändern sich dort wie in jedem Menü. Ist das Fenster zu groß für das Terminal oder gibt es kein Bild, erscheint wieder die Befehlszeile unten.

Das Theme „gehirn“ bringt beide Bilder passend zum Rest mit.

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

## ANSI-Bilder in eigene Nachrichten (ab 1.0.39)

Schreib in einem Brett eine Zeile, in der nur `[ANSI]` steht. Nach dem Speichern wählst du das Bild, siehst es an und dann die fertige Nachricht; das Bild steht an der Stelle der Zeile. Zur Wahl stehen die Bilder der Gemäldesammlung (Ordner `gallery`, eigene `.ans`-Dateien gehören dorthin) und die Theme-Bilder ohne Platzhalter. Verschickt wird ein Standbild mit höchstens 79 Spalten und 100 Zeilen, ohne Animationen. Sysops dürfen das immer, andere Benutzer mit der Einstellung „ANSI-Bilder für alle Benutzer“ (`ansi_post_users`). Das Terminal braucht ANSI. Nicht jedes Netzbrett erlaubt Bilder.
