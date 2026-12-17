# Chat

Hauptmenü `[C]`: Chaträume im Speicher, kein Verlauf. Befehle: `/who`, `/rooms`, `/join <raum>`, `/me <text>`, `/msg <benutzer> <text>` (privat), `/page` (ruft online befindliche Sysops, höchstens alle 2 Minuten), `/quit`. Sysops können mit `/kick <benutzer>` jemanden in den Raum `main` zurückschicken. Eingehende Zeilen zerstören die halbfertige Eingabe nicht; Flood-Schutz und Längenbegrenzung sind eingebaut, Pipe-Codes im Text färben nichts um.

## Die Befehle

| Befehl | Wirkung |
|---|---|
| `/who` | wer ist im Chat |
| `/rooms` | welche Räume es gibt |
| `/join raum` | Raum wechseln oder neu öffnen |
| `/me text` | Aktion beschreiben, z. B. `/me holt Kaffee` |
| `/msg name text` | private Nachricht |
| `/page` | Sysop rufen |
| `/kick name` | nur Sysop: zurück in den Raum `main` |
| `/quit` | Chat verlassen |

## Räume
Räume müssen nicht angelegt werden: Wer `/join technik` tippt, ist dort. Der Chat hat keinen Verlauf und wird nicht gespeichert.

## Sysop-Ruf
`/page` erreicht nur Sysops, die gerade online sind, höchstens alle 2 Minuten. Mit der Einstellung `page_hours` begrenzt du die Zeiten, zum Beispiel `18:00-23:00`; auch über Mitternacht (`22:00-02:00`). Leer heißt immer.

## Node-Nachrichten

Im Hauptmenü `N`: Die BBS zeigt, wer gerade erreichbar ist. Node-Nummer wählen, bis zu 70 Zeichen schreiben. Beim Empfänger erscheint die Zeile am nächsten Menü, zum Beispiel `*** Node 1, alice: Kommst du in den Chat? ***`.

- Höchstens eine Nachricht alle 10 Sekunden; ein Node nimmt höchstens 5 ungelesene Meldungen an.
- Wer dich ignoriert, bekommt nichts, ohne dass du es erfährst. Sysops kommen immer durch.
- Unsichtbare Sysops stehen nur für Sysops in der Liste.
- Die Nachricht wird nicht gespeichert. Für Bleibendes nimm die private Post.
- Eigene `menus.json` brauchen den Punkt `node_msg`.
