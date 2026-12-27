# Anmeldung und neue Benutzer

Alles hier stellst du in der GUI unter „Benutzer & Anmeldung“ ein (oder in `config/bbs.json`).

- **Registrierung sperren:** `allow_new_users: false`. Wer `NEW` tippt, sieht die Anzeige `screens/closed.ans` (Datei im Theme anlegen), sonst den Standardtext.
- **Systempasswort** (`system_password`): wird vor jeder Telnet-/TLS-/Web-Anmeldung verlangt, nicht bei SSH. Drei Versuche, Fehlversuche zählen für die IP-Sperre. **Passwort für neue Benutzer** (`newuser_password`): nur für die Registrierung. Beide stehen im Klartext in `bbs.json`.
- **Menü vor der Anmeldung** (`matrix_login`): Anmelden, Neuer Benutzer oder Ende.
- **Passwort-Richtlinie:** `pw_require_upper` (Groß- und Kleinbuchstaben), `pw_require_digit`, `pw_require_symbol`, dazu `min_password`. Sie gilt bei Registrierung und Passwortwechsel. Passt das Passwort bei der Registrierung nicht oder stimmt die Wiederholung nicht, wird nur das Passwort neu gefragt (fünf Versuche, Enter ohne Eingabe bricht ab). Vor der Eingabe eines neuen Passworts zeigt die BBS, was es braucht. `pw_max_age_days` lässt Passwörter ablaufen: Beim nächsten Anmelden muss ein neues gewählt werden (drei Versuche, sonst wird aufgelegt, das alte darf nicht wiederverwendet werden). Vom Sysop gesetzte oder per `passwd` zurückgesetzte Passwörter gelten sofort als abgelaufen, sobald der Ablauf eingeschaltet ist.
- **Fragen bei der Registrierung:** `reg_fields` aus `real_name, email, location, address, phone, birthdate, gender`, `reg_required` für Pflichtfelder (drei Versuche, sonst Abbruch). E-Mail, Telefon, Geburtsdatum (`JJJJ-MM-TT` oder `TT.MM.JJJJ`) und Geschlecht (m/f/x) werden geprüft. Dieselben Felder erscheinen beim Bearbeiten des Profils. Echter Name und Geburtsdatum stehen nach dem ersten Eintragen fest; ändern kann sie nur der Sysop im Backend (Benutzer). `min_age` verlangt das Geburtsdatum und weist Jüngere ab.
- **Eigene Fragen:** bis zu drei mit `reg_question1` bis `reg_question3` (Oberfläche → Einstellungen), höchstens 70 Zeichen, zum Beispiel `Woher kennst du uns?`. Ein `*` davor macht die Antwort zur Pflicht, leer heißt aus. Antworten (bis 60 Zeichen) stehen in der Benutzerverwaltung im BBS und in der Meldung an den Sysop. Sie werden nur bei der Registrierung gefragt und mit dem Konto gelöscht.
- **Gesperrte Namen und E-Mail-Adressen:** `config/banned_names.txt` und `config/banned_emails.txt` (Muster mit `*` und `?`, ein Muster pro Zeile, `#` für Kommentare). Bearbeiten in der GUI unter Werkzeuge. Ein einzelnes `*` wird ignoriert, damit sich niemand versehentlich komplett aussperrt. Gilt für die Selbstregistrierung und die E-Mail im Profil, nicht für Konten, die der Sysop anlegt.
- **E-Mail-Bestätigung** (`email_verify`, standardmäßig aus; braucht das SMTP-Relay `relay_host` und `relay_from` aus dem Abschnitt „E-Mail“, sonst bleibt sie wirkungslos):
  - Die E-Mail-Adresse wird bei der Registrierung zum Pflichtfeld. Das neue Konto bekommt nur `verify_level` (Standard 5) und danach einen sechsstelligen Code per Mail. Wer ihn eingibt, erhält `new_user_level`. Mit Enter lässt sich das aufschieben, im Profil (`B`) holt man es nach. Bis dahin erinnert die BBS bei jeder Anmeldung.
  - Der Code gilt `verify_minutes` (30), verfällt nach 5 falschen Eingaben und wird nur als Hash gespeichert, nie ins Log geschrieben. Neue Codes (`R` bei der Eingabe oder Profil `B`) gibt es höchstens `verify_daily` (5) pro Konto und Tag, mit 60 Sekunden Wartezeit dazwischen. Fehlgeschlagene Versuche zählen mit.
  - Befördert wird nur ein Konto, das noch genau die Startstufe hat. Wer schon höher steht (vom Sysop angehoben), behält seine Stufe. Ändert ein Benutzer seine Adresse, gilt sie wieder als unbestätigt, die Stufe bleibt aber.
  - Bestehende Konten gelten nach dem Update als bestätigt, damit niemand ausgesperrt wird. Der Sysop setzt den Haken in der GUI am Benutzer („E-Mail bestätigt“) von Hand. Das Profil zeigt den Status.
  - Die Mail kommt in der Sprache des Kontos und mit der Box als Absender. Die Adresse prüft die BBS streng (kein Zeilenumbruch, keine zweite Adresse), bevor sie etwas sendet.
  - Der Besitz der Adresse wird nur durch den Code belegt. Das Relay-Passwort steht im Klartext in `bbs.json`.
- **Mitteilungen:** `notify_sysop_new_user` schickt bis zu fünf Sysops eine Post mit Name, E-Mail, Ort und Herkunft, `welcome_mail` begrüßt den neuen Benutzer. Absender ist der Name der Box.
- **Mehrfach-Anmeldung:** `max_logins_per_user` (0 = unbegrenzt). Sysops sind ausgenommen, auch über SSH gilt die Grenze.
- **Fehlversuche:** Nach einem Anruf mit falschen Passwörtern warnt die BBS beim nächsten erfolgreichen Anmelden („N fehlgeschlagene Anmeldeversuche“).
- **Unsichtbar:** Sysops schalten sich im Profil mit `V` für normale Benutzer in der Online-Liste unsichtbar. Andere Sysops sehen sie mit „(unsichtbar)“.
- **Zusatzfelder am Konto:** Adresse, Telefon, Geburtsdatum, Geschlecht und eine Sysop-Notiz (nur in der GUI sichtbar). Beim Löschen eines Kontos werden sie entfernt.

## Passwort vergessen

Mit `password_reset` = an (dazu `email_verify`, `relay_host`, `relay_from`) gibt der Anrufer bei der Passwortfrage `?` ein, bekommt einen Code an seine Adresse und setzt ein neues Passwort.

- Nur Konten mit bestätigter Adresse; Sysops (ab Stufe 200) nie. Für sie bleibt `python3 -m phosphor passwd NAME`.
- Die Anzeige ist für jeden Namen gleich, auch für erfundene.
- Es gelten Wartezeit, Tageslimit und Ablaufzeit der E-Mail-Bestätigung.
- Konten aus der Zeit vor der Bestätigungsfunktion gelten als bestätigt, ihre Adresse wurde nie geprüft.
- Wer das Postfach eines Benutzers lesen kann, kann damit auch sein BBS-Konto übernehmen.

## Fragen bei der Registrierung

In der Steuer-Oberfläche unter **Einstellungen → Benutzer & Anmeldung** hakst du je Angabe **Abfragen** und **Pflicht** an. Handle und Passwort werden immer gefragt. „Vor- und Nachname“ fragt beides einzeln; Netze mit Echtnamenpflicht brauchen das. Zusätzlich lassen sich persönliche Einstellungen mitfragen: Theme, Bildschirmgröße, Übertragungsprotokoll, Menübalken, Vollbild- oder Zeileneditor, Betreffliste, Datumsformat und Taglines. Editor, Betreffliste und Datumsformat ändert der Anrufer später unter „Profil bearbeiten“, wenn sie abgefragt werden; der Sysop jederzeit beim Benutzer.

## Gruppen für neue Benutzer

**Einstellungen → Benutzer & Anmeldung → Gruppen neuer Benutzer:** Namen aus dem Reiter „Gruppen“, durch Komma getrennt. Sie gelten bei der Registrierung und beim Anlegen in der Oberfläche.

## Aufstieg durch Nutzung

1. Im Reiter **Stufen** je Stufe Bedingungen eintragen: ab Anrufen, Nachrichten, Uploads, Tagen. Alle angegebenen müssen erfüllt sein. Stufen ohne Bedingung werden nie von selbst vergeben. Wahlweise eine Gruppe, die dazukommt, und ein Hinweistext.
2. Unter **Einstellungen → Benutzer & Anmeldung** „Aufstieg durch Nutzung“ einschalten und die **höchste erreichbare Stufe** wählen (Standard 50). Sysop-Stufen ab 200 sind nie erreichbar.
3. Befördert wird bei der Anmeldung. Der Anrufer sieht seine neuen Vorteile und bekommt sie als private Nachricht. Es wird nie herabgestuft. Gesperrte, befristete und noch nicht bestätigte Konten steigen nicht auf.

Die Rangtabelle für Anrufer ist der Menübefehl **ranks**. Du legst ihn im Menü-Editor auf jeden gewünschten Punkt.

## Punkte

Unter **Einstellungen → Benutzer & Anmeldung** „Punkte vergeben“ einschalten. Punkte gibt es für einen Anruftag, je 10 Minuten online, neu gelesene und geschriebene Nachrichten, Uploads, Downloads, One-Liner, Umfragen und das erste Spiel des Tages; die Werte sind einstellbar, 0 schaltet eine Aktion ab. „Höchstens Punkte am Tag“ verhindert das Sammeln durch Massenbeiträge. Im Reiter **Stufen** kann „ab Punkten“ eine Bedingung für den Aufstieg sein. Anrufer sehen ihren Stand im Profil und in der Rangtabelle (**ranks**). Der Sysop kann Punkte beim Benutzer ändern.

## Info-Texte beim Login

In der Oberfläche unter **Info-Texte** legst du beliebig viele Mitteilungen an. Je Text:

- **Inhalt:** eingetippter Text (Farbcodes wie `|15` gehen) oder eine ANSI-Datei aus den Anzeigen, auch beides (erst die Datei, dann der Text).
- **beim Login anzeigen:** ausgeschaltete Texte bleiben gespeichert.
- **Wie oft:** bei jedem Anruf, einmal am Tag, oder einmal, bis du Titel, Text oder Datei änderst.
- **Ab Stufe** und **Von/Bis:** wer ihn sieht und in welchem Zeitraum.

Die Reihenfolge änderst du mit den Pfeilen. Lange Texte erscheinen seitenweise. Danach **Speichern**; ein Neustart ist nicht nötig. Mit dem Menübefehl **infotexts** können Anrufer alles nachlesen. Die festen Anzeigen `login1` bis `login9` funktionieren weiter.

## E-Mails an den Sysop

Unter **Einstellungen → Benutzer & Anmeldung → E-Mail-Berichte**:

- `report_email`: deine Adresse. Voraussetzung ist der Mail-Versand (`relay_host`, `relay_from`).
- `notify_email_new_user`: E-Mail bei jeder neuen Anmeldung, mit Handle, Ort und Verbindung. E-Mail-Adresse, Klarname und IP stehen nicht darin.
- `report_days`: Statistik alle N Tage (7 = wöchentlich): Anrufe, neue Benutzer, neue Nachrichten und Dateien, offene Freigaben, aktivste Bretter, freier Platz. Die erste Mail geht gleich nach dem Einschalten raus.

## Push aufs Handy (ntfy)

1. Die App **ntfy** installieren (iPhone oder Android) und ein Thema mit einem langen Zufallsnamen abonnieren.
2. Unter **Einstellungen → Benutzer & Anmeldung → Push-Meldungen** bei `ntfy_url` `https://ntfy.sh/<dein Thema>` eintragen.
3. Wählen, was gemeldet wird: `push_login`, `push_new_user`, `push_page`.

Ein Thema hat kein Passwort: Wer den Namen kennt, liest mit. Gesendet werden nur Handle, Verbindungsart und Uhrzeit. Sysop-Logins werden nicht gemeldet. Ruft jemand den Sysop, während niemand erreichbar ist, kommt trotzdem ein Push.
