# Ratios und Gruppen

**Ratios (Upload-Guthaben):** Mit `"ratio_enabled": true` kosten Downloads aus Dateibereichen Guthaben, das man durch Uploads verdient. Das Guthaben ist ein Byte-Konto:
- Alle starten mit `ratio_start_mb` (Standard 5 MB). Ein freigegebener Upload bringt `Größe x ratio_factor` (Standard 2, also 2 Byte Download je Byte Upload). Ein Upload zählt erst nach der Freigabe durch den Sysop, nicht schon beim Hochladen.
- Ein Download wird nur zugelassen, wenn das Guthaben für die ganze Auswahl reicht, und nach der Übertragung für die wirklich gesendeten Dateien abgebucht. Bricht die Übertragung ab, kostet sie nichts.
- Gratis sind Sysops (Stufe 200+), Benutzer mit „befreit“, Mitglieder befreiter Gruppen und Dateibereiche mit „Gratis-Downloads“. Der Faktor gilt in dieser Reihenfolge: Wert am Benutzer, höchster Wert seiner Gruppen, Standard.
- Ist `ratio_enabled` aus, wird nichts abgebucht; Uploads sammeln trotzdem Guthaben, so dass man das Ratio später einschalten kann. Alle Werte lassen sich im Sysop-Menü unter Einstellungen ändern.
- Das Guthaben steht im Profil (`[P]` → `[I]`) und über der Dateibereichsliste. Das Profil zeigt außerdem Upload-/Download-Zähler und Gruppen. Nachträglich lässt sich nichts zurückbuchen: Löscht der Sysop eine freigegebene Datei, bleibt das Guthaben dem Uploader.
- Betroffen sind nur Dateien aus den Dateibereichen. QWK, Nachrichten und Netzwerke kosten nichts.

**Gruppen:** Sysop-Menü `[G]`. Eine Gruppe hat einen Namen (Buchstaben, Ziffern, `-`, `_`) und optional einen Ratio-Faktor, „befreit“, Zusatzminuten pro Tag und Zusatz-Download-MB pro Tag. Die Extras addieren sich über alle Gruppen eines Benutzers und gelten nur, wenn das jeweilige Tageslimit überhaupt gesetzt ist (unbegrenzt bleibt unbegrenzt).
- **Mitglieder** verwaltest du in der Gruppe (`[A]` hinzufügen, `[V]` entfernen) oder am Benutzer (`[G]`, `+name` oder `-name`).
- **Zugriff:** Nachrichten- und Dateibereiche lassen sich mit `[G]` auf Gruppen beschränken. Dann sieht und nutzt den Bereich nur, wer Mitglied einer davon ist und die Stufe erfüllt; Sysops (200+) sehen alles. Das gilt überall: Menüs, Suche, Neue Dateien, QWK, NNTP.
- **Doors:** In `config/doors.json` kann ein Door `"groups": ["Gamers"]` bekommen; es erscheint dann nur Mitgliedern.
- Am Benutzer stellt der Sysop außerdem `[C]` Guthaben (+/- MB), `[R]` eigenen Faktor und `[E]` Befreiung ein.
- Nicht dabei: Gruppen in Menüpunkten und Zugriffs-Ausdrücke (ACS) wie bei Mystic, Gruppen für Chat-Räume.
