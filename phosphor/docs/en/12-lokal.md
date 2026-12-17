# Local login

Enter your own BBS as sysop without a Telnet program and without typing a password. Both ways need a **running** BBS:

```bash
python3 -m phosphor local --dir instance               # sysop console in this terminal (macOS/Linux)
python3 -m phosphor local --dir instance --user alice  # as another account
```

- **Terminal:** opens a real session (visible in "who is online"; chat, spy and limits apply as for any caller). Keys and window size are passed through. Quit by logging off, or **Ctrl-]** to disconnect at once.
- **Control panel:** "Lokal anrufen" opens the web terminal already logged in. If the web terminal is off, the panel asks before enabling it (this computer only).

**Security:** both use a **one-time ticket**, stored hashed in `data/local/`, valid for 60 seconds and accepted **only from 127.0.0.1/::1**. Someone who can only reach the Telnet or web ports can never create one. Locked accounts are refused. Switch it off with `local_login`.
