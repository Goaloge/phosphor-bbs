# Offline-Mail mit QWK

Im Nachrichtenmenü (`[M]`): `[D]` lädt ein Paket `PHOSPHOR.QWK` (die BBS-ID steht in `qwk_id`, sonst wird sie aus dem Namen gebildet), `[U]` nimmt die Antwortdatei `.REP` entgegen, `[S]` wählt die Bereiche. Das Paket enthält alle ungelesenen Nachrichten der gewählten Bereiche (Konferenz = Bereichsnummer) und die ungelesene private Post (Konferenz 0), höchstens `qwk_max_messages`. Erst nach erfolgreichem Download gelten sie als gelesen.

- Funktioniert mit gängigen QWK-Readern (Klassisches Format: 128-Byte-Blöcke, Betreff höchstens 25 Zeichen).
- Absender einer hochgeladenen Antwort ist immer der angemeldete Benutzer. Schreibrechte, Tageslimit und Größe werden geprüft; ungültige oder zu große `.REP`-Dateien (auch Zip-Bomben) werden abgelehnt.
- Übertragen wird mit den normalen Protokollen (Ymodem, Xmodem, Zmodem). Nicht getestet mit echten Readern wie MultiMail oder SlyMail.

## QWKE

Das Paket enthält `TOREADER.EXT` und `DOOR.ID`. Empfänger, Absender und Betreff über 25 Zeichen stehen in ganzer Länge als `To:`, `From:`, `Subject:` am Textanfang; Antworten mit solchen Zeilen werden übernommen.
