# Backup and compression opportunities

The `archive` category lists the user's own folders and large files that nobody changed in months and that could be compressed, or moved to another drive. It is a report: `clean` never creates, moves, or deletes anything from it, at any level or in automatic mode.

```bash
python3 <skill-dir>/scripts/disk_cleanup.py scan --categories archive
```

## Tools

The scan looks for what is already installed, in this order, and writes the commands for the first one it finds. It never installs or downloads an archiver.

| Tool | Where it is looked for | Archive |
|------|------------------------|---------|
| 7-Zip, NanaZip, or the copy inside PeaZip | `7z`, `7zz`, `7za`, `NanaZipC` on `PATH`, the registry, Program Files | `.7z` |
| WinRAR or `rar` | `rar` on `PATH`, the registry, Program Files | `.rar` with a 3% recovery record |
| `tar` (built into Windows 10 and 11, Linux, and macOS) | `PATH`; on Windows, `System32\tar.exe` | `.tar.zst`, `.tar.xz`, or `.tar.gz`, the best it supports |

The report names every tool found. If the user prefers another one of them, write the same command for it.

## What is listed

- **Compress:** at least 200 MB (`min_archive_mb`) and 20% saved. The saving is an estimate, made by compressing samples of the real content.
- **Move to another drive:** 1 GB or more that compresses too little. The command is there only when a local fixed or removable drive has room.

"Months" is 180 days (`archive_age_days`), counted from the last change or from when the files arrived on this disk, whichever is later. On the system drive only the home folder is checked; on other drives, the whole drive.

Never listed: folders inside a project or next to a program (the rest still needs them), program and game folders, hidden folders, `AppData` and `Library`, keys, and cloud-synced folders. A whole project nobody changed in months is listed as one folder.

`node_modules`, `.venv`, `__pycache__`, and similar folders are left out of the archive, because an install recreates them. Folders named `build`, `dist`, or `target` go in, because some projects keep source there.

## Doing one

1. Ask the user whether they still use it. Not changed is not the same as not used: sample libraries, game data, and photos are read without being changed.
2. With their yes, run the command from the report. It creates the archive and tests it; the original stays.
3. Say that the archive passed the test, and show its real size.
4. Ask separately before deleting the original. Send it to the Recycle Bin or Trash, not a permanent deletion, unless the user asks for one. The space comes back when the trash is emptied.

If the archive or copy is the only one left, say so: one copy on one drive is not a backup. Suggest a second place, such as an external drive or a cloud folder the user picks. Never upload or copy into Google Drive or another synced folder on your own.

## Keeping the files usable (Windows)

For a folder that must keep working where it is, NTFS can compress the files in place. Programs open them as before, no administrator rights are needed for the user's own files, and it saves less than an archive:

```powershell
compact /c /s:"D:\Old projects" /a /i /q /exe:lzx
```

`compact /u /s:"<folder>" /a /i /q /exe` undoes it. A file goes back to its full size when a program changes it, so use it on folders that are only read.
