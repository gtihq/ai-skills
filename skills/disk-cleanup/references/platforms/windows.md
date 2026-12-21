# Windows

Run the script with `python` or `py -3`. Windows 10 and 11.

## Drives and Google Drive

Drive letters come from the Win32 API (`GetLogicalDrives`, `GetDriveTypeW`, `GetVolumeInformationW`). The system drive is `%SystemDrive%`, usually `C:`.

Google Drive for desktop mounts a virtual drive, `G:` by default but any free letter when `G:` is taken or the user changed it. It is excluded when any of these is true:

- The volume label contains "Google Drive".
- The root holds the Google Drive layout: My Drive or Meu Drive, Shared drives or Drives compartilhados, Other computers, `.shortcut-targets-by-id`.
- A `DefaultMountPoint` or other mount value under `HKCU` or `HKLM` `Software\Google\DriveFS`, or the `Policies` key, names the letter.

`%LOCALAPPDATA%\Google\DriveFS` (its cache, which can hold files not uploaded yet), OneDrive folders (`%OneDrive%`, `%OneDriveCommercial%`), Dropbox, iCloudDrive, and Box are never touched. OneDrive files that are online-only are reparse points and are skipped.

## Speed

- The scan sizes whole folders with Sysinternals `du64.exe` or `du.exe` when it is on `PATH` and its EULA was already accepted by the user (registry `HKCU\Software\Sysinternals\Du`, `EulaAccepted` = 1). The skill never passes `-accepteula`. Without it, the Python walk is used.
- Never size folders with PowerShell `Get-ChildItem -Recurse | Measure-Object` or Explorer properties: they are many times slower.
- The data walk covers the whole chosen drive, skipping `Windows`, `Program Files`, `ProgramData`, `$Recycle.Bin`, `System Volume Information`, `Recovery`, `Windows.old`, other users' profiles, and cloud folders.

## Admin

Items marked `admin` need administrator rights. With `--elevate`, they run in one elevated copy of the script started with `Start-Process -Verb RunAs`, which shows the Windows permission dialog (UAC); a standard user types an administrator password there, never to the agent. Without it, the user runs the commands in an elevated prompt. Without elevation, Prefetch is unreadable, so only programs opened from Start or Explorer have a last-use date; the others are left out of the unused list, not put in it.

## What is checked

| Category | Items |
|----------|-------|
| Temp | `%TEMP%`, `C:\Windows\Temp` (admin) |
| Caches | Thumbnail and icon caches, INetCache, Chrome, Edge, Brave, Vivaldi, Firefox, Opera, Electron apps in `%APPDATA%`, DirectX, NVIDIA, AMD, and Intel shader caches, pip, uv, Poetry, npm, Yarn, Go, Bun, node-gyp, pnpm, Gradle, Cargo, JetBrains, new Teams, NuGet (`dotnet nuget locals all --clear`), Conda, Maven, PyTorch, Steam shader cache, Hugging Face model by model ([../rules/huggingface.md](../rules/huggingface.md)) |
| Packages | Playwright browser revisions no install uses, old Puppeteer and Cypress builds, global npm packages repeated per Node version, old Node versions (never automatic), heavy packages copied into many projects; see [../rules/packages.md](../rules/packages.md) |
| Logs | `%LOCALAPPDATA%\CrashDumps`, WER archives (user and system), Minidump, LiveKernelReports, `MEMORY.DMP`, old CBS `.cab` files |
| Trash | `Clear-RecycleBin -DriveLetter <X> -Force` for each chosen drive |
| System | Delivery Optimization cache, `SoftwareDistribution\Download`, `$Windows.~BT`, `$Windows.~WS`, `$GetCurrent`, `ESD\Download`, `Dism /StartComponentCleanup` (and `/ResetBase` at yolo), `Installer\$PatchCache$` at yolo, Windows.old (manual) |
| Config | `hiberfil.sys` (`powercfg /h /type reduced` or `/h off`), page file far above RAM, restore point storage over 10% (`vssadmin resize shadowstorage`), Windows Search index over 2 GB, Storage Sense off, WSL and Docker `.vhdx` over 10 GB with the empty space inside each, CompactOS and reserved storage when under 15% free |
| Archive | Folders and files not changed in 180 days that compress well or could move to another drive, with the command for the archiver found (7-Zip, WinRAR, or the built-in `tar`); see [../rules/archive.md](../rules/archive.md) |
| Programs | Uninstall registry keys (HKLM, WOW6432Node, HKCU); last use from Prefetch (elevated) and UserAssist (programs opened from Start or Explorer, no admin needed); size from `EstimatedSize`. Listed only with a real last-use date; runtimes, updates, drivers, anti-cheat, sync clients, and plugins without a date are never listed |

## Docker and WSL disks

Docker Desktop keeps every image, container, volume, and build cache in one file, `docker_data.vhdx`, by default in `%LOCALAPPDATA%\Docker\wsl\disk`. Each WSL distribution has its own `ext4.vhdx`. These files grow and never shrink, so **`docker prune` frees space inside the disk but nothing on `C:`** until the disk is compacted. The scan finds them through the WSL registry keys and Docker's settings, so disks moved to another folder or drive are found too. When Docker or the distribution is running, it also measures how much is empty; it never starts one that is stopped.

In this order, with the user's yes, because every container and distribution stops:

1. Clean inside first: the Docker findings (dangling images, build cache, unused images and containers). Volumes hold databases and uploads: only the ones the user names, after a copy.
2. Tell the disk which blocks are free, while Docker is running: `wsl -d docker-desktop -u root -- fstrim /mnt/docker-desktop-disk`. For a distribution: `wsl -d <distro> -u root -- fstrim /`.
3. Quit Docker Desktop, then `wsl --shutdown`.
4. The user opens an elevated prompt, runs `diskpart`, and types:

   ```text
   select vdisk file="C:\Users\<user>\AppData\Local\Docker\wsl\disk\docker_data.vhdx"
   attach vdisk readonly
   compact vdisk
   detach vdisk
   exit
   ```

   With the Hyper-V tools (not on Windows Home), `Optimize-VHD -Path <file> -Mode Full` does the same.
5. Start Docker Desktop and check the containers and volumes, then compare the free space of the drive.

- **Never delete `docker_data.vhdx`** to free space: it is every image, container, and volume.
- **To move it** to another drive: Docker Desktop, Settings > Resources > Advanced > Disk image location.
- **`wsl --manage <distro> --set-sparse true` is not recommended.** It covers only a distribution's own disk, not `docker_data.vhdx`, and WSL has blocked it or marked it experimental because of possible data corruption.
- **A disk with no registered distribution** may be left over from an old install, such as `Docker\wsl\data\ext4.vhdx`. Check with `wsl --list --verbose` and ask before deleting it.

## Manual steps

- **Windows.old:** Settings > System > Storage > Temporary files > Previous Windows installation(s). Removing it by hand needs ownership changes; use Settings or `cleanmgr /d C:`.
- **WSL and Docker disks:** see [Docker and WSL disks](#docker-and-wsl-disks).
- **Page file:** System Properties > Advanced > Performance > Settings > Advanced > Virtual memory > System managed size.
- **Store apps:** not listed by the scan; Settings > Apps > Installed apps sorted by size.

## Restore

| Change | Undo |
|--------|------|
| Hibernation reduced or off | `powercfg /h /type full` or `powercfg /h on` |
| Restore point limit | `vssadmin resize shadowstorage /for=C: /on=C: /maxsize=<old>%` |
| Storage Sense on | Settings > System > Storage > Storage Sense |
| CompactOS | `compact /compactos:never` |
| Reserved storage | `DISM /Online /Set-ReservedStorageState /State:Enabled` |
