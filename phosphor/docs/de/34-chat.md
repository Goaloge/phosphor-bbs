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
Wer den Sysop sprechen will, drückt im Hauptmenü `Y` oder tippt im Chat `/page`. Es öffnet sich der **Sysop-Chat**: ein Fenster mit geteiltem Bildschirm, oben schreibt der Sysop, unten der Anrufer. Jede Taste kommt sofort bei der Gegenseite an, `Esc` beendet den Chat. Terminals ohne ANSI oder mit sehr kleinem Fenster bekommen eine einfache Zeilenansicht.

**So erfährt der Sysop vom Ruf:**
- Sofort erscheint ganz oben auf seinem Bildschirm ein farbiges Banner („alice ruft den Sysop: Hauptmenü, Taste Y“), dazu ein Glockenton. Das wiederholt sich alle 20 Sekunden, höchstens sechsmal. Der Ton lässt sich mit `page_bell` abschalten.
- In einem Spiel oder bei einer Dateiübertragung wird nichts eingeblendet. Dort wartet die Durchsage bis zum nächsten Menü.
- Der Sysop drückt im Hauptmenü `Y` und nimmt den ältesten Ruf an. Rufen mehrere, wählt er aus der Liste.

**Im Backend:** Ist das Backend im Browser offen, zählt das wie ein anwesender Sysop. Unten rechts erscheint ein rotes Banner mit dem Namen des Anrufers, der Ton wiederholt sich alle 20 Sekunden (der Browser spielt ihn erst, nachdem du einmal in die Seite geklickt hast) und der Seitentitel bekommt ein Telefon. „Annehmen“ öffnet das Chat-Fenster: du siehst den Verlauf und die Zeile, die der Anrufer gerade tippt, und schickst deine Antworten zeilenweise mit Enter. „Beenden“ schließt den Chat. Wer zuerst annimmt, bekommt den Ruf, im Terminal oder im Backend. Die Anzeige im Backend kommt mit etwa zwei Sekunden Verzögerung.

Der Anrufer wartet höchstens `page_wait_minutes` (Vorgabe 5) und kann jederzeit mit `Esc` abbrechen. Gerufen werden kann nur, wenn ein Sysop online ist, und höchstens einmal pro Minute. Mit `page_hours` begrenzt du die Zeiten, zum Beispiel `18:00-23:00`; auch über Mitternacht (`22:00-02:00`). Leer heißt immer. In der Themes-Anpassung gibt es dafür das Kopfbild `head_sysopchat`.

## Node-Nachrichten

Im Hauptmenü `N`: Die BBS zeigt, wer gerade erreichbar ist. Node-Nummer wählen, bis zu 70 Zeichen schreiben. Beim Empfänger erscheint die Zeile am nächsten Menü, zum Beispiel `*** Node 1, alice: Kommst du in den Chat? ***`.

- Höchstens eine Nachricht alle 10 Sekunden; ein Node nimmt höchstens 5 ungelesene Meldungen an.
- Wer dich ignoriert, bekommt nichts, ohne dass du es erfährst. Sysops kommen immer durch.
- Unsichtbare Sysops stehen nur für Sysops in der Liste.
- Die Nachricht wird nicht gespeichert. Für Bleibendes nimm die private Post.
- Eigene `menus.json` brauchen den Punkt `node_msg`.
