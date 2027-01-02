# Nachrichtenbereiche, Ordner und Listen

## Lesen, antworten, weiterleiten

Unter jeder Nachricht:

- `R` antwortet öffentlich im Brett.
- `M` antwortet dem Verfasser privat ins Postfach. Das geht nur bei Nachrichten von hier; bei Nachrichten aus FidoNet oder anderen Netzen nimm Netmail.
- `F` leitet eine Kopie in ein anderes Brett weiter, in dem du schreiben darfst. Die Kopie nennt Verfasser, Ursprungsbrett und Datum und zählt zum Nachrichtenlimit. Ist das Zielbrett vernetzt, geht sie mit ins Netz.

## Lesezeiger setzen

Im Nachrichtenmenü `Z`. Die BBS merkt sich je Brett, bis wohin du gelesen hast.

- `A` markiert alles als gelesen.
- `D` fragt ein Datum (TT.MM.JJJJ); alles ab diesem Tag gilt wieder als neu.
- Danach wählst du ein Brett oder mit Enter alle.

Gesetzt wird nach der Reihenfolge der Nachrichten im Brett. Aus Netzen nachgelieferte ältere Nachrichten, die nach der ersten passenden eintrafen, erscheinen deshalb mit.

## Ordner für Nachrichten- und Dateibereiche

Beide Basen sind als Baum aufgebaut: **Ordner** enthalten Unterordner (beliebig tief) und Bereiche. Verwaltet wird das im Reiter „Bereiche“ der Steuer-Oberfläche.

- **Anrufer** sehen im Menü eine nummerierte Liste: erst die Ordner (`[+] Name`, mit der Summe aus Beiträgen bzw. Dateien und neuen Einträgen darunter), dann die Bereiche. Eine Zahl öffnet den Ordner oder liest den Bereich, der Pfad steht darüber (`Pfad: Technik / Linux`), **Enter** geht eine Ebene höher und auf der obersten Ebene zurück ins Menü.
- **Im Steuer-Fenster:** Ordner lassen sich mit dem Pfeil vor dem Namen ein- und ausklappen (auch „Alle einklappen / ausklappen“); der Zustand bleibt erhalten. Das Suchfeld findet Bereiche nach Name, Kürzel und Beschreibung und zeigt nur Treffer samt ihren Ordnern. Ein **Rechtsklick** auf einen Bereich öffnet ein Menü (Bearbeiten, Kopieren, Löschen), auf einem Ordner (Bearbeiten, neuer Bereich darin, ein-/ausklappen). **Kopieren** (auch die Schaltfläche ⧉) öffnet den Dialog für einen neuen Bereich mit allen Einstellungen des Vorbilds, nur Kürzel (und bei Dateibereichen der Festplattenordner) sind leer.
- **Sortierung:** In jeder Ebene stehen erst die Unterordner, dann die Bereiche, jeweils in der eingestellten Reihenfolge. Neue Einträge kommen ans Ende; ▲ ▼ ändert die Reihenfolge, „Liegt in“ verschiebt Ordner oder Bereiche samt Inhalt.
- **Zugriffsrechte pro Ordner:** Sichtstufe, Gruppen und Zugriffs-Ausdruck (wie bei Bereichen). Sie gelten für **alles darunter**: Ein Bereich ist nur sichtbar, wenn er selbst und alle Ordner darüber die Regeln erfüllen. Das gilt überall, auch bei Suche, „Neue Dateien“, Nachrichtensuche, QWK und NNTP. Sysops (200+) sehen alles.
- Normale Benutzer sehen nur Ordner, in denen mindestens ein für sie sichtbarer Bereich liegt; leere Ordner sieht nur der Sysop.
- Ordner gibt es getrennt für Nachrichten und Dateien. Bestehende Bereiche liegen nach dem Update auf der obersten Ebene (Datenbank-Update läuft beim Start von selbst). Die Ordner lassen sich auch **im Sysop-Menü der BBS** pflegen (`S` → `M` für Nachrichten, `F` für Dateien): Zahl öffnet Ordner oder Bereich, `O` legt einen Ordner an, `N` einen Bereich (im aktuellen Ordner), `E` bearbeitet den geöffneten Ordner (Name, Lesestufe, Gruppen, ACS, Verschieben, Löschen), `U1`/`D1` sortiert Eintrag 1 hoch oder runter, `M1` verschiebt ihn in einen anderen Ordner, Enter geht eine Ebene höher.
- Löschen geht nur bei leeren Ordnern. Eine Datenbank, die zwei Programme gleichzeitig öffnen (BBS und Oberfläche), wird beim Update nur einmal umgebaut.

## Bretterlisten im ANSI-Layout

Bretter-, Nachrichten- und Dateilisten stehen mit ANSI in einem Rahmen mit Rollbalken (ab 40 × 14 Zeichen und mit Lightbar). Pfeil auf/ab, Pos1/Ende und Zahl + Enter bewegen den Balken; Pfeil rechts/links und Bild ab/auf blättern seitenweise (ab 1.0.53). Enter öffnet, `Q` oder Esc geht zurück. Über dem Rahmen erscheint, falls vorhanden, ein Kopfbild: `screens/head_messages.ans` bzw. `head_files.ans`, im ANSI-Editor gestaltbar (entfällt in zu kleinen Fenstern). Die Rahmenfarben sind die Theme-Texte `list.frame` und `list.title`.

## Lightbar-Listen mit Scrollen

Zu lange Namen, Beschreibungen und Betreffzeilen sind in der Liste gekürzt (`»`, Dateinamen in der Mitte). In der Zeile unter dem Balken laufen sie nach etwa anderthalb Sekunden als Laufschrift durch; die anderen Zeilen und die Zahlenspalten bleiben stehen (ab 1.0.52).

In Terminals mit ANSI und Menüstil „Lightbar + Hotkeys“ (Standard, Profil `M`) sind die langen Listen mit einem Balken bedienbar und scrollen, wenn sie nicht auf den Bildschirm passen: **Bereichs- und Ordnerlisten** (Nachrichten und Dateien), die **Nachrichtenliste** (`L` im Lesen), alle **Dateilisten** (Bereich, Suche, Neue Dateien, Master-Liste). Terminal ohne ANSI, Zeilenmodus, „nur Hotkeys“ und Fenster unter 8 Zeilen bekommen die klassischen nummerierten Listen.

- **Bewegen:** Pfeil hoch/runter, Bild hoch/runter, Pos1/Ende. Eine Zahl plus Enter springt zu dieser Zeile und öffnet sie. In der Fußzeile steht „3/41“ mit `^`/`v`, wenn oberhalb oder unterhalb noch Zeilen sind. `?` zeichnet neu.
- **Brett öffnen = Betreffliste:** Mit Lightbar zeigt ein Brett zuerst die Liste aller Nachrichten mit Nummer, Betreff, Absender und Datum (`*` = ungelesen). Der Balken steht auf der ersten ungelesenen Nachricht. Enter öffnet sie, Q im Lesen führt zurück in die Liste, Q in der Liste zurück zu den Brettern. Ohne Lightbar (Hotkeys, Zeilenmodus, ohne ANSI) liest du wie bisher gleich die erste ungelesene Nachricht; `L` zeigt die Liste auch dort.
- **Öffnen und zurück:** Enter oder Pfeil rechts öffnet (Ordner, Bereich, Nachricht, Dateiinfo), Q, Esc oder Pfeil links geht zurück. Der Balken merkt sich seine Zeile pro Ordner.
- **Dateilisten:** Leertaste markiert Dateien (`*`) und springt weiter; `D` (laden), `A` (Warteschlange), `Z` (ZIP-Inhalt), `V` (ansehen) gelten für die markierten, sonst für die Zeile unter dem Balken. Enter zeigt eine Infoseite. Sysops: `K` löschen, `E` bearbeiten, `M` verschieben.

In der Dateiliste steht hinter jeder Datei, wer sie hochgeladen hat; die Einzelansicht (Enter) zeigt es als „Hochgeladen von“.

## Trennzeilen und Anordnen (ab 0.69.0)
In der Liste der Nachrichten- und Dateibereiche kannst du Gruppen mit einer **Trennzeile** absetzen, zum Beispiel `[FIDO-Net] Germany`.

In der Oberfläche unter **Bereiche** drückst du bei den Nachrichten- oder Dateibereichen **Anordnen und Trennzeilen …**:
- Zeilen mit der Maus ziehen oder mit ▲ ▼ verschieben, auch in einen anderen Ordner. Dort gelten dann dessen Zugriffsrechte.
- **+ Trennzeile** legt oben eine neue an; Text eintragen und an die Stelle ziehen. Sie gilt für alles darunter bis zur nächsten.
- **A–Z** sortiert die Bereiche zwischen den Trennzeilen nach Namen.
- **Ordner der obersten Ebene** (der erste Kasten) sortierst du genauso, auch mit Trennzeilen und A–Z. Ordner und Bereiche lassen sich nicht vermischen.
- **Speichern** übernimmt alles auf einmal.

Eine Trennzeile erscheint für jeden, der mindestens einen Bereich darunter sehen darf. Neu angelegte Bereiche (auch automatisch aus den Netzen) stehen am Ende und lassen sich dann einordnen. Trennzeilen bleiben beim Bereich darunter: Verschiebst du diesen mit ▲ ▼ in der normalen Liste, wandert die Trennzeile mit.

## Aussehen der Bereichsliste (ab 0.69.1)
Unter **Texte** (je Theme und Sprache, Bereich „Bereichsliste & Trennzeilen“) passt du die Liste an. Farbcodes sind `|00` bis `|15`.

| Schlüssel | Wofür | Platzhalter |
|---|---|---|
| `list.heading` | Trennzeile | `{title}` Text, `{line}` füllt die restliche Breite |
| `list.heading.char` | Zeichen der Linie, zum Beispiel `─`, `═` oder `-` | |
| `list.row.area` / `list.row.folder` | Zeile eines Bereichs / Ordners | `{nr}`, `{name}`, `{total}`, `{newcolor}`, `{new}`, `{desc}` |
| `list.new` / `list.zero` | Farbe der Zahl „Neu“, wenn es Neues gibt / nicht | |
| `list.frame`, `list.title` | Rahmen und Titel | |
| `msg.areas.header`, `files.areas.header` | Spaltenüberschrift | |

Die Platzhalter haben feste Breiten, damit die Spalten untereinander stehen. Änderst du ihre Reihenfolge, passe die Spaltenüberschrift an. Der Auswahlbalken behält seine eigene Farbe (`bar.color` oder die Wahl des Anrufers).

## Bretter abonnieren

In der Brettliste (Nachrichtenmenü → `A`) steht vor jedem Brett ein `*`, wenn du es abonniert hast. Nur abonnierte Bretter zählen bei der Meldung beim Login, bei der Suche nach Neuem und im Quick-Scan. Die Meldung nennt getrennt die neuen Beiträge in den abonnierten Brettern (samt Zahl der Bretter) und die neue private Post.

| Taste | Wirkung |
|---|---|
| `S` | Brett unter dem Balken abonnieren oder abbestellen; auf einem Ordner alle Bretter darin |
| `F` | nur abonnierte Bretter zeigen, noch einmal: alle |
| `/` | nach einem Wort in Name, Kürzel und Beschreibung suchen (leer = aus) |
| `A` / `N` | alle sichtbaren Bretter abonnieren / abbestellen (mit Rückfrage) |

Ohne Lightbar: `s3` schaltet Brett 3 um, `f`, `a`, `n` und `/wort` wirken wie die Tasten. Welche Netzbretter neue Benutzer und neu angelegte Netzbretter bekommen, bestimmt die Einstellung „Netzbretter von Anfang an abonniert“ (`echo_subscribed`, Standard: aus). Bestehende Benutzer behalten ihre Auswahl. Eigene Bretter ohne Netz sind immer abonniert, bis jemand sie abbestellt. Die frühere Auswahl unter Taste `B` im Nachrichtenmenü ist entfallen; eigene Menüs mit der Aktion `msg_scan_areas` funktionieren weiter.

## Neue Dateien melden

Die BBS kann regelmäßig eine Nachricht mit den neuesten Dateien in Bretter deiner Wahl schreiben. Netzbretter schicken sie wie jede lokale Nachricht beim nächsten Abruf ins Netz.

Einstellungen (Backend, auch in `bbs.json`):

- `filenews_days`: Abstand in Tagen, `0` = aus (Vorgabe).
- `filenews_boards`: die Bretter. Im Backend kreuzt du sie in einer Liste mit Suchfeld an; in `bbs.json` stehen Kürzel oder Echonamen.
- `filenews_areas`: nur diese Dateibereiche (Kürzel). Leer = alle.
- `filenews_lang`: Sprache der Meldung.

Genannt werden nur freigegebene Dateien, die ein **neuer Benutzer** sehen darf, höchstens 100, nach Bereichen sortiert. Gibt es nichts Neues, wird nichts geschrieben. Nach dem Einschalten geht die erste Meldung gleich raus und umfasst die letzten `filenews_days` Tage. Sofort auslösen kannst du sie auch mit dem Ereignis „Neue Dateien melden“. Absender ist das Sysop-Konto; in Netzen mit Echtnamenpflicht braucht es einen echten Namen. Sprich dich vor dem Versand in fremde Netzbretter mit dem Netz ab, viele Bretter erlauben keine Werbung.

## Werbetext in Bretter verteilen

Einstellungen → Grundlagen → **Werbetext**: Abstand in Tagen (`ad_days`, `0` = aus), Bretter (`ad_boards`), Betreff und Text (`ad_text`, höchstens 4000 Zeichen). `{bbs}` und `{sysop}` werden ersetzt. Nach dem Speichern die BBS neu starten; die erste Nachricht geht dann gleich raus. Sofort auslösen kannst du ihn auch mit dem Ereignis „Werbetext verteilen“. Absender ist das Sysop-Konto. Schreibe Werbung nur in Bretter, die sie erlauben (meist heißen sie `…ADS` oder `…BBSADS`).

**Mit ANSI-Bild:** Wähle bei „Bild zum Werbetext“ (`ad_art`) ein Bild aus dem Ordner `gallery/` der Instanz oder das mitgelieferte `advert.ans` und kreuze bei „Bretter für den Werbetext mit Bild“ (`ad_art_boards`) die Bretter an, die es mitbekommen sollen. Alle übrigen Bretter bekommen nur den Text; steht ein Brett in beiden Listen, gewinnt das Bild. Eine Zeile `[ANSI]` im Text bestimmt die Stelle, sonst steht das Bild oben. `{bbs}` und `{sysop}` werden auch im Bild ersetzt. Viele Netzbretter wollen keine Farbcodes, prüfe vorher die Regeln. Mit „+ Bild hochladen“ unter der Auswahl legst du eine Datei von deinem Rechner in die Gemäldesammlung; Anrufer sehen sie dort ebenfalls.

## Antwortketten

Unter dem Betreff steht, ob eine Nachricht eine Antwort ist oder Antworten hat. `O` liest die Vorlage, `E` die erste Antwort, `X` die nächste Antwort auf dieselbe Vorlage.

Die Linie über den Befehlen ist der Text `msg.rule` (Backend → Texte): Zeichen und Farbe frei wählbar, nur ein Leerzeichen blendet sie aus.
