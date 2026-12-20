# Mass upload and descriptions

Copy files into an area's folder and register them: panel, sysop `S` → `E`, schedule (`massupload_time`) or command line:

```bash
python3 -m phosphor mass-upload --dir instance --dry-run
```

```bash
python3 -m phosphor mass-upload --dir instance
```

Files stay where they are. Only names with disallowed characters (including umlauts) or longer than 80 characters are adjusted. Duplicates, empty files, broken ZIPs and scanner hits are not registered. The upload size limit does not apply; the schedule skips files changed in the last two minutes.

**Descriptions**, first match wins: `<name>.desc`, `FILE_ID.DIZ`, `DESC.SDI`, `DESCRIPT.ION`, index file (`FILES.BBS`), ZIP comment. Order is configurable; up to 4 lines of 60 characters.

**Index files:** `FILES.BBS` (name configurable) supplies descriptions and is not registered itself. Format `auto` skips size and date and continues indented lines; presets `inline`, `pcboard`, `gtpower`, `custom`. Optionally update existing descriptions and archive the processed list.

## Audio files

If an uploaded or imported audio file has no other description, the BBS reads its metadata: MP3, WAV, FLAC, OGG/Opus and M4A give artist, title, album, year, genre, length and bit rate as far as present; tracker modules (MOD, XM, S3M, IT) their title. A ZIP with audio files gets a track list (at most 20 tracks). A `.desc` file, `FILE_ID.DIZ` and the other sources take precedence. Switch off: settings → “Description from audio metadata”. RAR, 7z and other archives are not opened for this.
