# Mitgelieferte Spiele: Funkstille und Spurlos

Phosphor BBS bringt zwei Mehrspieler-Doors mit. Beide sind reine Python-Programme (ab 3.9, keine Zusatzpakete),
zeigen ANSI-Bilder in 80×24, sprechen Deutsch und Englisch nach der Sprache des Anrufers und lassen mehrere Nodes
gleichzeitig zu: Jede Aktion ist eine Datenbank-Transaktion.

## Automatisch eingetragen

Beim Einrichten (`python -m phosphor init`) kopiert Phosphor beide Spiele nach `doors/funkstille/` und
`doors/spurlos/` der Instanz und trägt sie in `config/doors.json` ein: **[F] Funkstille** und **[S] Spurlos**,
Mindeststufe 10. Der Aufruf von `init` auf einer bestehenden Instanz holt sie nach und aktualisiert die Dateien;
Spielstände und eigene Änderungen am Eintrag (Taste, Stufe, Name) bleiben erhalten. Ist eine Taste schon vergeben,
wird das Spiel mit einem Hinweis übersprungen; mit dem Skript im Spielordner wählst du eine andere:

```
python3 phosphor/games/spurlos/install.py <instanz> --key X --level 20
python3 phosphor/games/spurlos/install.py <instanz> --uninstall
```

`--uninstall` entfernt nur den Eintrag; der Spielstand bleibt in `doors/<spiel>/data/` und wird mit `doors/`
gesichert. Unter Windows `py` statt `python3`. Der Eintrag enthält den vollen Pfad; nach dem Verschieben der Instanz
`init` oder das Skript einmal erneut aufrufen (sonst findet die BBS den Ordner unter `doors/` wieder, siehe
„DOS-Doors“).

## Funkstille

Die Welt ist verstummt. Als Funker suchst du Frequenzen ab, fährst mit dem Rover über eine Karte aus 16×8 Feldern,
entschlüsselst Sprüche, übertönst Störgeister, baust ein Relaisnetz und findest das Logbuch von Hedda, bis das Netz
NULLPUNKT erreicht.

- **Allein:** Ruinen und Städte plündern, fünf Sorten Funksprüche, Werkstatt, Ränge, täglicher Auftrag, zwölf
  Logbuchseiten und ein Finale.
- **Gemeinsam:** ein Relaisnetz für alle (jeder kann an fremde Masten anbauen), Störsender gemeinsam zerstören
  (Beute nach Anteil), Schrott-Pakete mit Gruß, Code-Duelle live oder zeitversetzt, Rangliste und „Äther“.
- **Takt:** 20 Strom pro Kalendertag. Karte: `W A S D` oder Pfeile fahren, `B` Relais bauen, `X` auf den Störsender
  feuern, `C` zum Bunker.

## Spurlos

Du bist Hacker in einer Stadt, deren altes Datennetz kaum noch bewacht wird. Nimm Aufträge an, plane eine
Verbindung über Relais, knacke Passwort, Firewall und Verschlüsselung und lösche deine Spuren, bevor die
Rückverfolgung dich findet.

- **Alltag:** 30 Aktionen pro Tag. Hauptmenü: Werkstatt (Rechner aufrüsten: 6 Baugruppen, 5 Werkzeuge, Verschleiß,
  Stromrechnung), Auftragsbrett, Netz (24 Server in 6 Regionen), Daten und Hehler, Kneipe (Gerüchte, zu 80 % wahr),
  Abwehr und Relais, Team, Spielermarkt, Funk (Chat), Post, Rangliste, Kampagnen, Ewige Liste, Hilfe.
- **Hack-Szene in Echtzeit:** Sicherungen umgehen, Logs löschen, Relais kappen, trennen. Für langsame Verbindungen
  gibt es einen Ruhemodus (Rückverfolgung halb so schnell, Beute 70 %).
- **Mehrspieler:** Angriffe auf fremde Rechner, auch wenn der Besitzer offline ist (er legt seine Abwehr vorher
  fest; Beute höchstens 10 % seiner Credits, Neulingsschutz, Tageslimits). Eigenen Rechner als Relais freigeben,
  Teams bis 6 Spieler mit Kasse, Spielermarkt für Daten (5 % Gebühr).
- **Saison:** Ein „Winter“ dauert 75 Tage. Sammeln alle gemeinsam 120 Gutachten-Seiten aus den Konzern-Kampagnen, ist
  das Netz gerettet, sonst kommt die Große Abschaltung. Danach eine Woche Tauwetter und ein weicher Neustart.
- **Sysop:** `python3 doors/spurlos/spurlos.py --admin status|end|restart|days N|export NAME|delete NAME`. Die Balance
  prüft `python3 doors/spurlos/simulate.py 30 75`.
- **Datenschutz:** Gespeichert werden nur Handle und Spielwerte, keine Namen, E-Mail-Adressen oder IP-Adressen.
  Spieler sehen unter Hilfe `D`, was gespeichert ist, und löschen alles unter Hilfe `X`.

Die Spiele sind nur am Telnet-/SSH-Terminal mit mindestens 80×24 Zeichen gedacht; im ASCII-Modus erscheint alles
ohne Sonderzeichen. Die Zeit läuft nach der Uhr des Servers.
