# Backup and restore

Daily (`backup_time` 03:30, `cleanup_time` 04:00, empty = off): a consistent database snapshot plus `config/`, `themes/`, `doors/` (with save games) and optionally `data/files/` as `data/backups/phosphor-*.tar.gz`; the newest `backup_keep` are kept. Cleanup removes old call logs, temporary and orphaned upload files.

In the panel the **System → Backup** page does this (status, schedule, second target on a USB stick or network drive, download); it is described under "The control panel".

In the panel the **System → Backup** page does this (status, schedule, second target on a USB stick or network drive, download); it is described under "The control panel".

## Commands and restoring

```bash
python3 -m phosphor backup                          # back up now (BBS may run)
python3 -m phosphor restore instance/data/backups/phosphor-DATE.tar.gz   # stop the BBS first!
python3 -m phosphor passwd Sysop                    # reset a password
```

Restoring replaces each backed-up door folder completely; doors installed later stay. Doors outside `<instance>/doors` are not backed up. A running `single` door during backup is logged as a warning. The archive is checked, and the old database is kept as `bbs.db.before-restore`.
