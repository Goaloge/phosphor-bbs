# Overview and first steps

Phosphor BBS is a bulletin board system in the style of Mystic BBS. Callers connect with a terminal program, read and write messages, download files, chat and play door games. You, the operator, are the **sysop**.

## The terms in two minutes
- **Instance:** the folder with everything that belongs to your BBS (settings, database, files, own themes, doors). Default is `instance`.
- **Node:** a line. Every simultaneous caller occupies one.
- **Level:** a number from 0 to 255 that controls rights. From **200** you are a sysop.
- **Area:** a message board or a file library. Areas live in **folders**.
- **Theme:** looks and texts (menus, languages, ANSI art).
- **Door:** an external program, usually a game.

## A running BBS in five steps
1. **Set up.** Either start the control panel (`python3 -m phosphor app`, it asks for name, sysop and password) or `python3 -m phosphor init`.
2. **Start.** In the panel "▶ Starten", or `python3 -m phosphor run`.
3. **Call it yourself.** In the panel "Lokal anrufen", in a terminal `python3 -m phosphor local`, or SyncTERM to `localhost`, port 2323.
4. **Create areas.** Panel → Bereiche. At least one message area and one file area.
5. **Back up.** The daily backup is on by default at 03:30. Immediately: Werkzeuge → Sicherung jetzt.

Note that the control panel itself is in German.

## Before strangers call
- Do not change network access without reading "Security and encryption": Telnet sends passwords in clear text.
- Decide who may register (chapter "Users, rights and login").
- Work through `CHECKLISTE.md` in the project folder with real terminal programs.

## Language of the control panel

The control panel is available in German and English. When first opened it follows the browser language. You can switch at the bottom of the side bar; during setup the language is the first field. The browser remembers the choice. It only changes the control panel, not the BBS language for callers.
