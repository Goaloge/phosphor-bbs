# Terminal, Newscan, Rundmail, Top-Listen

## Terminal und Theme

**Erkennung:** Nach der Sprachwahl fragt die BBS das Terminal selbst nach ANSI und Zeichensatz (UTF-8 oder CP437). Antwortet es nicht oder unklar, erscheint wie bisher die Auswahl; dort gibt es auch „ASCII“. Abschalten: `detect_terminal`.

**Theme:** Anrufer wechseln im Profil mit `D` zwischen den Themes aus `themes` (Standard `default`); das Theme aus `theme` ist immer dabei, die Wahl wird im Konto gespeichert. Mit `ask_theme` fragt die BBS zusätzlich schon beim Verbinden; ein gespeichertes Theme gilt nach der Anmeldung. Eigene `menus.json` brauchen den Punkt `set_theme`.

## Suche nach neuen Nachrichten

Im Nachrichtenmenü: `N` liest alles Neue Bereich für Bereich, `K` zeigt eine Kurzübersicht (Nummer lesen, `M` alles als gelesen markieren), `B` wählt, welche Bereiche durchsucht werden. Neu angelegte Bereiche sind automatisch dabei. Eigene `menus.json` im Instanz-Theme brauchen die Punkte `msg_quickscan` und `msg_scan_areas`.

## Absender ignorieren und Rundmail

**Ignorieren:** Profil → `X`. Nachrichten und Post dieses Namens werden dem Benutzer nicht mehr gezeigt und nicht mitgezählt (auch in QWK und POP3). Sich selbst und Sysops kann man nicht ignorieren. NNTP und QWK-Netz bleiben ungefiltert.

**Rundmail:** Im Postfach sieht der Sysop `A` (an alle, wahlweise ab einer Stufe). Gesperrte Konten und Systemkonten bekommen nichts.

## Top-Listen und Dateiliste

**Top-Listen** (Hauptmenü `T`): die meisten Anrufe, Nachrichten, Uploads und die am häufigsten geladenen Dateien, nur aus Bereichen, die der Anrufer sehen darf. **Dateiliste** (Dateimenü `L`): `FILES.ZIP` mit einer Textdatei (CP437) je Dateibrett und `FILES.TXT` mit allen sichtbaren Dateien zum Herunterladen; zählt nicht als Download. Eigene `menus.json` brauchen die Punkte `toplists` und `file_list_get`.

## Chat-Zeiten und Pflicht-Umfragen

`page_hours` (z. B. `18:00-23:00`, auch über Mitternacht) begrenzt den Sysop-Ruf `/page` im Chat; der Sysop selbst ist ausgenommen. Eine Umfrage wird im Sysop-Menü der Umfragen mit `P` + Nummer zur Pflicht: nach der Anmeldung muss abgestimmt werden, bevor es weitergeht (nur im BBS-Menü, noch nicht in der Steuer-Oberfläche).
