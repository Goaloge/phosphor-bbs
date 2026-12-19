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

## Allowing a folder in the picker (since 0.71.1)
If you pick a folder for a file area that is not allowed yet, the window shows a note with **Ordner freigeben** (allow folder). It adds the folder to the allowed folders (`file_roots`). The running BBS picks this up after a restart. Folders containing the BBS itself, system folders and hidden folders are refused.

## Mounting an external disk at boot (Raspberry Pi and Linux)
`/etc/fstab` decides which drives are mounted at boot. Connect the disk (preferably with its own power supply) and log in on the BBS machine.

**1. Find the disk.** Note `UUID` and `FSTYPE`:

```bash
lsblk -o NAME,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINT
```

**2. Create the mount folder.** `chattr +i` prevents anything from being written to the SD card while the disk is missing:

```bash
sudo mkdir -p /mnt/bbs-platte
sudo chattr +i /mnt/bbs-platte
```

**3. Add the entry.** Back up first:

```bash
sudo cp /etc/fstab /etc/fstab.sicherung
sudo nano /etc/fstab
```

Append **one** line at the bottom. For `ext4`:

```
UUID=YOUR-UUID /mnt/bbs-platte ext4 defaults,nofail,x-systemd.device-timeout=15,x-systemd.before=phosphor-bbs.service 0 2
```

For `exfat` (replace USER with the BBS user, see `whoami`):

```
UUID=YOUR-UUID /mnt/bbs-platte exfat defaults,nofail,x-systemd.device-timeout=15,x-systemd.before=phosphor-bbs.service,uid=USER,gid=USER 0 0
```

Save with Ctrl+O and Enter, leave with Ctrl+X. `nofail` lets the machine boot without the disk.

**4. Test before rebooting.** On an error do not reboot, check the line:

```bash
sudo systemctl daemon-reload && sudo mount -a && findmnt /mnt/bbs-platte
```

**5. Only for `ext4`: grant write access.**

```bash
sudo chown USER:USER /mnt/bbs-platte
```

Then allow `/mnt/bbs-platte` in the BBS (see above) and reboot once to check.

NTFS or other formats do not belong in these lines. Converting to `ext4` means formatting, **which erases everything on the disk**. Folders on the disk are not part of the BBS backup.
