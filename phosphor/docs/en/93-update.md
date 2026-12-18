# Updating to a new version

1. Read "Changes by version".
2. Stop the BBS and back up (`python3 -m phosphor backup`).
3. Install the new program; the instance stays where it is.
4. Start the BBS. The database is converted automatically and cannot be used with the old version afterwards.
5. Add new items to your own `menus.json` and run `python3 -m phosphor menucheck`.

The version is shown in the panel, by `python3 -m phosphor --version` and in this manual. The BBS itself does **not** look for updates on the internet. The **control panel** points out a newer version on the overview and next to the version number: it asks GitHub at most every 12 hours for the latest version (anonymous, no data of the BBS) and downloads or installs **nothing**. Turn it off: Settings → "Point out new versions".

## How to install the update

- **Raspberry Pi and other Debian systems** (`.deb` package): download the file from the release page and install it, then restart the service:

```bash
wget https://github.com/Goaloge/phosphor-bbs/releases/download/vX.Y.Z/phosphor-bbs_X.Y.Z_all.deb
sudo apt install ./phosphor-bbs_X.Y.Z_all.deb
sudo systemctl restart phosphor-bbs
```

- **Windows, macOS, Linux (ZIP or tar.gz):** download the new package, unpack it and replace the program files. The folder with your BBS (`instance` or `~/bbs`) stays as it is; back it up first.
