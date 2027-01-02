# FidoNet: dein erster Anschluss

## Die Begriffe
- **Netz:** ein Verbund von Mailboxen, die Nachrichten austauschen.
- **Uplink:** die Box, von der du Post bekommst.
- **Echo:** ein öffentliches Brett im Netz.
- **Netmail:** private Post im Netz.
- **Adresse:** `Zone:Netz/Knoten`, zum Beispiel `2:240/9999`.

## Vorbereitung
1. Beim Koordinator des Netzes eine Knotennummer beantragen.
2. Von deinem Uplink erhältst du: seine Adresse, Rechnername und Port, Sitzungspasswort, Paketpasswort, AreaFix-Passwort.

## Eintragen
1. Oberfläche → Netzwerk → Netze und Uplinks: eigene Adresse, Origin-Text.
2. Gegenstelle anlegen: Adresse, Rechnername, Passwörter, „Netmail“ an.
3. Anruftakt, zum Beispiel 60 Minuten.
4. Kennst du die Namen schon, trägst du sie bei „Von Hand“ ein und drückst **Bestellen**, ohne vorher ein Brett anzulegen (ab 1.0.25).

## Netze benennen und ein- oder ausschalten

Jede Karte unter **Netzwerk → Netze und Uplinks** hat den Schalter „Netz eingeschaltet“ und das Feld „Name des Netzes“. So wie du es nennst, heißen die Karte, der Ordner im Nachrichtenbaum und die Zeile im Kasten „Netz-Adressen“ des Nachrichtenmenüs (siehe „Weitere Netze“). Nach dem Speichern die BBS neu starten.

## Bretter bestellen
1. Netzwerk → Bretter (Echomail): beim Uplink unter **Befehl** „Liste aller Bretter“ wählen und **Senden**. Das legt eine Netmail an AreaFix in den Ausgang.
2. Nach dem nächsten Anruf steht die Antwort in deiner Post.
3. Zuerst **ein Test-Echo** bestellen und jedem Echo einen lokalen Bereich zuordnen. Neue Bereiche landen beim nächsten Start im Ordner des Netzes; wohin du sie danach verschiebst, bleibt so.

Die Liste des Hubs ist in drei Gruppen gegliedert: **Nicht bestellt**, **Bestellt** (von dir angefordert, noch nichts angekommen) und **✓ Eingerichtet**.

## Erster Anruf
In der Oberfläche: **Netzwerk → Netze und Uplinks**, beim Uplink **„Jetzt abrufen“** (gleich bei „Liste anfordern“ unter **Echomail**). Der Anruf kommt aus der laufenden BBS, deshalb muss sie laufen, und die Gegenstelle muss gespeichert und die BBS danach neu gestartet sein. Neben dem Knopf steht, wann zuletzt angerufen wurde und was dabei herauskam (zum Beispiel `ok: sent 0, received 3` oder der Fehlergrund); das gilt auch für die automatischen Anrufe im Takt von „Abrufen alle … Minuten“.

Oder im Sysop-Menü `W` mit `P`: anrufen, dann prüfen, ob ein Fehler gemeldet wird. `bbs.log` zeigt die Einzelheiten. Danach eine Testnachricht im Test-Echo schreiben.

## Wenn nichts kommt
| Zeichen | Ursache |
|---|---|
| keine Verbindung | Rechnername, Port, Firewall |
| Passwort abgelehnt | Sitzungspasswort |
| Pakete in `data/ftn/bad` | Paketpasswort falsch, unbekannter Absender oder kaputtes Paket |
| Meldung „Zurückgehaltene Post“ auf der Seite Echomail | Der Hub schickt Echos, für die du noch kein Brett hast. Die Post wartet in `data/ftn/held` (siehe unten) |
| Dateien in `data/ftn/other` | `.tic`-Dateien und Knotenlisten, die der Hub mitschickt, während TIC bei dir aus ist |

## Was sonst noch geht
- **Verschlüsselte Verbindung** (BinkP über TLS): Seite „Mehrere Netze“.
- **Eigene Dateien verteilen** (Auto-Hatch): Seite „Dateien per TIC und FREQ“.
- **Echos in Gruppen freigeben:** Seite „Hub-Betrieb“.
- **Netmail eilig oder zum Abholen:** Netmail-Flags auf der Seite „FidoNet“.

## Wichtig
Die FidoNet-Funktionen sind nur zwischen Phosphor-Instanzen getestet, nicht gegen binkd, Mystic oder Synchronet. Sag das deinem Uplink und beginne vorsichtig.

### Bretter automatisch anlegen

Wer wie bei Mystic alle Echos eines Hubs lesen will, schaltet unter **Netzwerk → Netze und Uplinks → Weitere Einstellungen** „Bretter für neue Echos automatisch anlegen“ ein. Danach legt die BBS für jedes neue Echo, das von einem deiner Uplinks kommt, selbst ein Brett an und trägt es beim Uplink ein. Das gilt auch für Post, die schon wartet („Zurückgehaltene Post“): Schaltest du den Schalter später ein, bekommen die wartenden Echos beim nächsten Durchlauf ihr Brett und die Nachrichten werden einsortiert. Das Tageslimit und die Muster gelten dabei genauso.

| Einstellung | Bedeutung |
|---|---|
| Nur diese Echos automatisch anlegen | Muster mit `*` und `?`, getrennt durch Leerzeichen, zum Beispiel `*.GER FSX_*`. Leer = alle |
| Höchstens neue Bretter je Tag | Schutz vor einer Flut, Standard 500 |

Die Bretter heißen wie das Echo (Kürzel kleingeschrieben, höchstens 20 Zeichen). Nachrichten, die vor dem Einschalten verworfen wurden, kommen nicht zurück; dafür kannst du beim Uplink per AreaFix `%RESCAN` anfragen. Willst du ein Echo doch nicht, löschst du das Brett auf der Echomail-Seite und bestellst es beim Uplink ab.

Für den Start: Trage beim Uplink unter **Befehl** „Alte Nachrichten anfordern“ die Zahl der Tage ein (1 bis 365) und drücke **Senden**. Die BBS fordert dann per AreaFix `%RESCAN D=n` diese Tage aller abonnierten Echos noch einmal an; wie weit es wirklich zurückgeht, entscheidet der Uplink. Die Antwort kommt beim nächsten Abruf, und dank des Schalters entstehen dabei sofort alle Bretter samt Nachrichten. Die Schreibweise `D=n` ist die von Mystic; andere Hub-Programme (z. B. hpt) verstehen sie nicht.

## Dateibereiche automatisch anlegen (TIC)

Wie bei den Brettern gibt es je Netz den Schalter **„Dateibereiche für neue TIC-Bereiche automatisch anlegen“** (unter „Weitere Einstellungen“). Voraussetzungen: TIC ist unter „Dateien & FREQ“ eingeschaltet, und der Uplink hat ein **TIC-Passwort**. Kommt dann eine `.TIC` für einen Bereich, den du nicht eingetragen hast, legt die BBS den Dateibereich an (Kürzel aus dem Bereichsnamen, höchstens 20 Zeichen) und trägt ihn beim Uplink als bestellt ein. Es gelten dieselben Muster und dasselbe Tageslimit wie bei den Brettern. Ein falsches TIC-Passwort legt nie einen Bereich an. Die Liste steht in `data/ftn/auto_areas.json`.

Mit **„Neue Bretter und Dateibereiche in einen Ordner mit dem Netznamen legen“** (Standard: an) stehen alle automatisch angelegten Bretter und Dateibereiche gesammelt unter einem Ordner, zum Beispiel „Fidonet“, im Nachrichten- und im Dateimenü.

**Befehle an den Hub (ab 1.0.38):** Unter **Bretter (Echomail)** und **Dateien (TIC, FREQ)** wählst du je Uplink unter **Befehl** aus, was an AreaFix bzw. FileFix geht: Listen (`%LIST`, `%LINKED`, `%UNLINKED`), alles bestellen oder abbestellen (`%ALL`, `%-ALL`, mit Rückfrage), Hilfe (`%HELP`); bei Brettern Rückblick (`%RESCAN`), bei Dateien `%RESEND <Name>`, `%PAUSE`, `%RESUME` (htick). Die Antwort kommt als Netmail; nicht jeder Hub kennt jeden Befehl.

**Beschreibungen (ab 0.59.0):** Die BBS trägt die Beschreibung eines Bretts oder Dateibereichs selbst ein, sobald der Hub sie kennt. Bei Dateibereichen steht sie als `Areadesc` in der TIC-Datei. Bei Brettern und Dateibereichen liest die BBS sie aus der Antwort auf „Liste anfordern“ (AreaFix und FileFix, Zeilen wie `RTN_ADM   RetroNet-Verwaltung`). Solange nichts bekannt ist, steht „FidoNet echo …“ dort. Eine Beschreibung, die du selbst geschrieben hast, bleibt immer stehen. Gelesen werden auch die Listen von hpt/htick-Hubs; was der Hub dort mit `*` als verbunden markiert, gilt in der Auswahlliste als bestellt (ab 1.0.37). Stehen Bretter- und Dateiliste in einer Antwort (so bei BBBS-Hubs), werden sie getrennt ausgewertet (ab 1.0.34). Ab 0.83.0 bestellt die BBS diese Liste selbst, wenn sie ein Brett oder einen Dateibereich ohne Beschreibung anlegt (auch beim Start für vorhandene mit Standardzeile): eine Netmail `%LIST` an den Hub, höchstens einmal pro Woche und Gegenstelle. Dafür muss beim Link „Netmail über diesen Link“ an und das AreaFix-Passwort eingetragen sein. Die Anfrage geht beim nächsten Abruf raus, die Antwort kommt bei einem der folgenden. Statusmeldungen wie „TAG ....... already linked“ zählen nicht als Beschreibung (ab 1.0.56).

Die Übersicht zeigt unter „Netzabrufe“ je Uplink den letzten Anruf und einen Countdown bis zum nächsten (ab 1.0.30). Der Abruf selbst kann bis zu 30 Sekunden nach Ablauf starten.

Alte Dateien lassen sich nicht rückwirkend anfordern: FileFix kennt bei Mystic und htick kein `%RESCAN` (der Knopf aus 1.0.31 wurde in 1.0.36 entfernt). Einzelne Dateien holst du per Dateianfrage (FREQ).

Jede Antwort von AreaFix/FileFix landet im Postfach, und eine neue vollständige Liste ersetzt die alte (ab 1.0.33).
