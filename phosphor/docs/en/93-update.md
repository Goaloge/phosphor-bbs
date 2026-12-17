# Updating to a new version

1. Read "Changes by version".
2. Stop the BBS and back up (`python3 -m phosphor backup`).
3. Install the new program; the instance stays where it is.
4. Start the BBS. The database is converted automatically and cannot be used with the old version afterwards.
5. Add new items to your own `menus.json` and run `python3 -m phosphor menucheck`.

The version is shown in the panel, by `python3 -m phosphor --version` and in this manual. The BBS does **not** look for updates on the internet.
