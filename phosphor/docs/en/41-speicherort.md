# Where the files are

Each file area has a folder, by default `instance/data/files/areas/<tag>/`. Set the central folder with `files_dir`, or a folder per area in the panel or sysop menu (`F` → area → `P`). It must lie below `data/files` or below a folder from `file_roots`. Two areas cannot share a folder. An existing name gets `(2)`; nothing is ever overwritten.

Move existing files only on request, first as a dry run:

```bash
python3 -m phosphor files-relocate --dir instance
```

```bash
python3 -m phosphor files-relocate --dir instance --apply
```

`--apply` backs up the database and writes a log to `data/backups/`; `--undo <log>` reverts. `--all` also moves already sorted files. `files-check` (also run nightly) marks missing files `[offline]` without deleting. **Backup:** folders outside `data/files` are not included.

## Creating a new folder (since 0.68.1)
In the **Choose …** window type a name and press **+ New folder** (labelled „+ Neuer Ordner“, the control panel is German). The folder is created in the directory shown and opened; take it with **Diesen Ordner wählen** (use this folder). A file area must be below `data/files` or an entry of `file_roots`.
