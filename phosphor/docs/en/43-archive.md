# Reading and unpacking archives

ZIP and TAR need no extra program. RAR, 7z, ARJ, LZH and ZOO need `unrar`, `7z`, `arj`, `lha`, `zoo` (setting `archivers`). `Z` shows contents, `X` lets the sysop unpack into an area, or:

```bash
python3 -m phosphor unpack package.zip --area tag --dir instance
```

The archive is kept. Folders are flattened, duplicate checks and virus scan apply. Unpacking happens in a temporary folder with limits against zip bombs; escaping paths abort, links are dropped, nothing is executed. With external programs paths can only be checked afterwards, so keep them up to date. Downloading single members is not possible yet.

## Old formats: ARJ, LHA, 7z, RAR

ZIP and TAR are built in. For the rest install **7-Zip**, which opens 7z, ARJ, LHA/LZH, RAR and CAB:

| System | Command |
|---|---|
| macOS | `brew install sevenzip` (or “Zusatzpakete installieren.command”) |
| Linux | `sudo apt-get install 7zip` (older: `p7zip-full`) |
| Windows | `winget install 7zip.7zip` |

Without 7-Zip `bsdtar` steps in (already present on macOS, and on Windows 10 as `tar.exe`): 7z, LHA and CAB, RAR only partly, **no ARJ**. To see what works on your machine:

```
python3 -m phosphor archivers --dir instance
```

The BBS first looks for the program listed in `archivers`, then 7-Zip, then `bsdtar`. With one of them it reads `FILE_ID.DIZ` from the archive on upload and suggests it as description. ZOO still needs `zoo`.

For files already listed without a description (preview first, `--apply` saves):

```
python3 -m phosphor descriptions --dir instance
```

## Warning about a missing unpacker

If no program is available for 7z, ARJ, LHA/LZH or RAR, the log says so at start and the control panel shows it on the overview. On Windows double-click `Entpacker installieren.bat`; it asks first and installs 7-Zip with `winget`.
