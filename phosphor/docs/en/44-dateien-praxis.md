# Walkthrough: building a file collection

## Think about the structure
```
Programs
  DOS
  Linux
Texts
Uploads      (users upload here)
```

## Create the areas
1. Panel → Bereiche, file tab.
2. Set view, download and upload level per area. For collections nobody should upload to use upload level 200.
3. To keep stock on a second disk, add it to `file_roots` first and restart.

## Add existing files
1. Copy the files into the area's folder.
2. Add descriptions as `FILES.BBS`:

```
PROG1.ZIP  A small editor
GAME.ZIP   Sokoban for DOS
```

3. Dry run:

```bash
python3 -m phosphor mass-upload --dir instance --dry-run
```

4. If the list is right, repeat without `--dry-run`.

## Looking after uploads
- Keep `upload_approval` on.
- Configure a virus scanner (`scan_command`) if strangers upload.
- Approve with sysop menu `S` → `P` and check the description.

## Check regularly
`python3 -m phosphor files-check --dir instance` finds files missing on disk.
