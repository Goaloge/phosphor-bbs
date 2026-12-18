# Menü-Werkstatt: ein eigenes Menü bauen

Ziel: ein Untermenü „Spielwiese“ im Hauptmenü mit Doors, Top-Listen und einer Infoseite.

## Wie Menüs funktionieren
Ein Menü ist eine Liste von Punkten. Jeder Punkt hat eine **Taste**, einen **Text** und eine **Aktion**. `goto:name` öffnet ein anderes Menü, `back` kehrt zurück. Alle Aktionen stehen in der Menübefehle-Referenz.

## In der Oberfläche
1. Menüs → neues Menü mit der Kennung `spiel`, Titel „Spielwiese“ und „Playground“.
2. Punkte anlegen:

| Taste | Text | Aktion |
|---|---|---|
| `G` | Doors | `doors` |
| `T` | Top-Listen | `toplists` |
| `I` | Info | `show:spiel` |
| `Q` | Zurück | `back` |

3. Speichern. Dann im Menü `main` einen Punkt mit freier Taste anlegen, zum Beispiel `X`, Aktion `goto:spiel`.

## Als Datei
Dasselbe in `instance/themes/default/menus.json`. Ergänzt du dort Menüs von Hand, gehören die Texte in `lang/de.json` und `lang/en.json` daneben:

```json
{"spiel": {"title": "menu.spiel.title", "items": [
  {"key": "G", "text": "menu.spiel.doors", "action": "doors"},
  {"key": "Q", "text": "menu.spiel.back", "action": "back"}
]}}
```

## Prüfen
```bash
python3 -m phosphor menucheck --dir instance
```

## Verfeinern
- **Nur für manche:** Stufe (`level`) oder Ausdruck (`acs`) am Punkt.
- **Begrüßung beim Betreten:** `on_enter` mit `show:spiel,nopause`.
- **Mehrere Schritte:** `show:regeln,nopause;doors`.
- **Eigenes Bild:** im ANSI-Editor zeichnen, als `screen` eintragen und den Punkten `x` und `y` geben.

## Weitere Möglichkeiten

- **Als neues Menü kopieren:** Im geöffneten Menü legt der Knopf eine Kopie unter einer neuen Kennung an, mit allen Punkten und Texten. Praktisch, um ein eingebautes Menü als Vorlage zu nehmen, ohne es zu ändern.
- **Farbe des Auswahlbalkens** pro Menü (`"bar"`), dazu pro Punkt „Balken“ (`"hl"`). Die Reihenfolge der Stufen steht im Handbuch unter „Themes“.
- Die Menüprüfung (`menucheck`) kennt `bar` und meldet einen ungültigen Wert.
