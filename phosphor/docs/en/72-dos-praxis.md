# DOS games: step by step

## What you need
- **DOSBox-X** on the BBS computer (install it yourself).
- The game as ZIP or folder, with the right to run it.
- Often a **FOSSIL driver** (BNU or X00).

## Install
1. Panel → Doors → "DOS-Spiel installieren".
2. Choose ZIP or folder. Files go to `instance/doors/`.
3. Check the suggested start and setup programs.

## Set up
1. "DOSBox zum Einrichten öffnen". The window appears on the screen of the BBS computer, not on the machine you use the backend from. If a Raspberry Pi has no monitor, you can see it in the browser with **Raspberry Pi Connect**: run `rpi-connect on` and `rpi-connect signin` on the Pi once, then choose “Screen sharing” on connect.raspberrypi.com.
2. In the game's setup choose the dropfile type (`DOOR.SYS`, `DOOR32.SYS` or `DORINFO1.DEF`) and the folder `C:\NODE1`.
3. Use COM1.
4. Put the FOSSIL driver into the game folder and load it before the game in the start command.

## Test
1. Restart the BBS, call as a test user, `G`, start the game.
2. If the screen stays empty, enable "show window" and watch what DOSBox says.

## Running it
- Keep "one caller at a time" if the game writes shared files.
- Set `max_minutes`.
- Save games live in the game folder and are part of the backup.

## Status
Checked with DOSBox-X on a Mac (text both ways), not yet with a real door game, not on Windows or Linux.
