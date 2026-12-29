# DOS doors: technical details

System → Doors → type "DOS-Door": game folder (becomes drive C:), start command and if needed the path to DOSBox-X. You install DOSBox-X and the games yourself. The BBS provides COM1 as a virtual modem and writes `DOOR.SYS`, `DOOR32.SYS` and `DORINFO1.DEF` to `C:\NODE<n>` (placeholders `{drop}`, `{node}`).

- **Automatic install:** "DOS-Spiel installieren" takes a ZIP or folder, puts it below `<instance>/doors/`, guesses the start and setup programs and creates the door. Nothing is downloaded. `doors/` is part of the backup.
- Many games need a FOSSIL driver (BNU or X00): put it in the game folder and load it before the game.
- Enable "show window" for setup. Keep "one caller at a time" if the game cannot run twice.
- Checked with DOSBox-X on a Mac (text both ways), not yet with a real door game, not on Windows or Linux.
- **Leftover processes:** on start the BBS ends DOSBox processes still running from its DOS doors (macOS/Linux). A DOSBox you opened yourself is left alone.
