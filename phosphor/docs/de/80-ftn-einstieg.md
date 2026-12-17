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
1. Oberfläche → FidoNet → Server: eigene Adresse, Origin-Text.
2. Gegenstelle anlegen: Adresse, Rechnername, Passwörter, „Netmail“ an.
3. Anruftakt, zum Beispiel 60 Minuten.

## Bretter bestellen
1. FidoNet → Echomail: „Liste anfordern“. Das legt eine Netmail an AreaFix in den Ausgang.
2. Nach dem nächsten Anruf steht die Antwort in deiner Post.
3. Zuerst **ein Test-Echo** bestellen und jedem Echo einen lokalen Bereich zuordnen.

## Erster Anruf
Sysop-Menü `W`: anrufen, dann prüfen, ob ein Fehler gemeldet wird. `bbs.log` zeigt die Einzelheiten. Danach eine Testnachricht im Test-Echo schreiben.

## Wenn nichts kommt
| Zeichen | Ursache |
|---|---|
| keine Verbindung | Rechnername, Port, Firewall |
| Passwort abgelehnt | Sitzungspasswort |
| Pakete in `data/ftn/bad` | Paketpasswort oder unbekanntes Echo |

## Was sonst noch geht
- **Verschlüsselte Verbindung** (BinkP über TLS): Seite „Mehrere Netze“.
- **Eigene Dateien verteilen** (Auto-Hatch): Seite „Dateien per TIC und FREQ“.
- **Echos in Gruppen freigeben:** Seite „Hub-Betrieb“.
- **Netmail eilig oder zum Abholen:** Netmail-Flags auf der Seite „FidoNet“.

## Wichtig
Die FidoNet-Funktionen sind nur zwischen Phosphor-Instanzen getestet, nicht gegen binkd, Mystic oder Synchronet. Sag das deinem Uplink und beginne vorsichtig.
