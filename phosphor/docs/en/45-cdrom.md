# Mounting BBS CDs

Old BBS CDs (shareware collections) can be offered as file areas, straight from the **ISO file** or from a **copied CD folder**. Nothing has to be unpacked or mounted.

## Inserting a disc

1. Put the ISO file (or folder) on the BBS machine, preferably into `data/files/cd/` inside the instance. Other places must be allowed folders (`file_roots`). From a Mac, for example:

   `scp my-cd.iso user@pi:bbs/data/files/cd/`

2. In the backend open **Areas → CD drive**, choose the file and click **Look inside**: you see the number of files and directories.
3. Set title, visibility level and download level, then **Insert disc**.

A folder **“CD: title”** appears with one file area per directory. Descriptions come from the index files on the disc (`FILES.BBS`, `00_INDEX.TXT` …) from the file database `FILES.DAT` (for example on Night Owl CDs) and from `FILE_ID.DIZ` inside ZIP archives. For a disc that is already inserted, **Read descriptions again** fetches them without touching the areas.

## Good to know

- The disc is only read. Uploads are blocked, and “delete file” only removes the entry.
- A file is fetched from an ISO only when it is downloaded or viewed; the cache `data/cdcache` stays below 500 MB.
- CD files do not count as new files, so they are not announced to the networks either.
- **Eject** removes folder and areas; the ISO file stays.
- ISO 9660 with Joliet or Rock Ridge names is read. Raw images (`.bin`, 2352 bytes per sector) and pure Mac or UDF discs are not.
- At most 40,000 files and 1,000 directories per disc.
- **Rights:** many old CDs also contain material that must not be passed on. Look through a disc before offering it in public.
