# File areas and transfer

## File areas and Zmodem

File areas (`F` in the main menu) offer lists, descriptions, search, new files, text preview, download (several at once, e.g. `1,3-5`) and upload.

- **Queue:** `A` in any list adds files, even from several areas. `B` shows the queue: `D` downloads all, `H` downloads all and then hangs up (only if everything was sent), `R` removes, `C` clears. 50 files at most, for the current call. Level, access expression, daily limit and ratio apply as usual.
- **Master list** (`M`): everything you may see, sortable by name, size, popularity, area or newest (latest 2000). In ZIP archives text files (`.txt`, `.nfo`, `.diz`, `.asc`, `.ans`, `.doc`, `.md`, `.me`, `.1st`, up to 256 KB) carry a number: enter it to read the file.
- **Archive contents** (`Z`): names, sizes and dates without unpacking, at most 2000 entries.

## Sysop file tools

- **Mass import** (sysop `S` → `J`, or `python3 -m phosphor import-files --dir instance [--area tag]`): files placed in `instance/import/` are moved into file areas; a subfolder named after an area tag picks the area. `doom.zip.desc` supplies a description (otherwise `FILE_ID.DIZ`). Size limit, duplicate check (SHA-256), ZIP check and virus scanner apply. Symlinks and hidden files are ignored, 500 files per run.
- **Edit and move** (any file list, level 200+): `E` name and description (Enter keeps, `-` clears), `M` move. Logged in the audit log.

| Protocol | Requirement |
|---|---|
| **Ymodem batch**, **Xmodem-1K**, **Xmodem-CRC** | built in, works everywhere; if your terminal program picks Ymodem-G, blocks are sent without acknowledgement |
| **Zmodem** | `sz`/`rz` from *lrzsz* on the server (`brew install lrzsz`, `apt install lrzsz`; included in the Docker image) |

The client must support binary transfer over Telnet. Uploads of normal users become visible **only after approval** (`upload_approval`). Checked are free space (`upload_min_free_mb`), size (`file_max_mb`), duplicates, ZIP integrity, `FILE_ID.DIZ` and optionally a virus scanner (`scan_command`; if it fails the file is rejected).

## Coloured descriptions

Colours from a `FILE_ID.DIZ` (ANSI, PCBoard `@X`, Synchronet Ctrl-A) and codes such as `|14` show in the file list and the single view. Other control sequences are dropped. In network files, messages and on the homepage the description is plain. Switch off under Settings → Files → “Coloured file descriptions” (`desc_colors`). Files imported before this version stay plain.

## Importing large archives faster

On mass upload the BBS test-unpacks every ZIP. Settings → Files → “Fully check ZIPs on mass upload” (`import_check_zip`) switches that off. Damaged ZIPs then go unnoticed. Uploads by users are still checked.

If the page is reloaded meanwhile, the import keeps running and the bar reappears. After the trial run, “Apply” rereads only files that changed since.
