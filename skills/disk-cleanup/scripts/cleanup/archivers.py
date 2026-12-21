"""The compression tools already on the machine, and the exact commands to create and test an archive with each."""

from __future__ import annotations

import os
import shlex
import shutil
from dataclasses import dataclass

from cleanup import fsutil

# Folders an install or a build always recreates, whatever is next to them. Names such as build or dist are not
# here: some projects keep source in them, so they go into the archive.
REBUILT = ("node_modules", "__pycache__", ".venv", ".next", ".nuxt", ".turbo", ".tox", ".mypy_cache", ".pytest_cache",
           ".ruff_cache", ".parcel-cache", ".angular", ".svelte-kit")


@dataclass
class Archiver:
    name: str
    exe: str
    kind: str       # 7z, rar, or tar
    ext: str
    strong: bool    # LZMA, RAR, or Zstandard; false for plain gzip and zip, which compress less

    def commands(self, source, archive):
        """(create, test) as argument lists. Both leave the source as it is."""
        parent, name = os.path.split(source)
        folder = os.path.isdir(source)
        if self.kind == "7z":
            skip = [f"-xr!{n}" for n in REBUILT] if folder else []
            return [self.exe, "a", "-t7z", "-mx=7", *skip, archive, source], [self.exe, "t", archive]
        if self.kind == "rar":
            skip = [f"-x*{os.sep}{n}{os.sep}*" for n in REBUILT] if folder else []
            return [self.exe, "a", "-r", "-m5", "-ep1", "-rr3", *skip, archive, source], [self.exe, "t", archive]
        skip = [f"--exclude={n}" for n in REBUILT] if folder else []
        return [self.exe, "-a", "-cf", archive, *skip, "-C", parent, name], [self.exe, "-tf", archive]


def registry_folder(key):
    """The install folder 7-Zip and WinRAR write to the registry, for installs outside Program Files."""
    try:
        import winreg
    except ImportError:
        return []
    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for value in ("Path64", "Path", "exe64"):
            try:
                with winreg.OpenKey(hive, f"SOFTWARE\\{key}") as handle:
                    text = str(winreg.QueryValueEx(handle, value)[0])
                    found.append(os.path.dirname(text) if text.lower().endswith(".exe") else text)
            except OSError:
                continue
    return found


def locate(names, folders):
    for name in names:
        exe = shutil.which(name)
        if exe:
            return exe
    for folder in folders:
        for name in names:
            exe = os.path.join(folder, name + (".exe" if fsutil.IS_WINDOWS else ""))
            if os.path.isfile(exe):
                return exe
    return None


def find():
    """Every archiver on the machine, the preferred one first. Nothing is installed or downloaded."""
    programs = [os.environ[v] for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if os.environ.get(v)]
    found = []
    seven = locate(("7z", "7zz", "7za", "NanaZipC"), registry_folder("7-Zip") + [os.path.join(p, "7-Zip") for p in programs]
                   + [os.path.join(p, "PeaZip", "res", "bin", "7z") for p in programs])
    if seven:
        found.append(Archiver("7-Zip", seven, "7z", ".7z", True))
    rar = locate(("rar", "Rar"), registry_folder("WinRAR") + [os.path.join(p, "WinRAR") for p in programs])
    if rar:
        found.append(Archiver("WinRAR (rar)", rar, "rar", ".rar", True))
    # On Windows, tar on PATH may be the GNU one from Git, which reads C: as a remote host.
    tar = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "tar.exe") if fsutil.IS_WINDOWS \
        else shutil.which("tar")
    if tar and os.path.isfile(tar):
        version = (fsutil.run([tar, "--version"], timeout=15) or "").lower()
        bsd = "bsdtar" in version
        if "zstd" in version or (not bsd and shutil.which("zstd")):
            found.append(Archiver("tar with Zstandard", tar, "tar", ".tar.zst", True))
        elif "lzma" in version or (not bsd and shutil.which("xz")):
            found.append(Archiver("tar with xz", tar, "tar", ".tar.xz", True))
        elif version:
            found.append(Archiver("tar with gzip", tar, "tar", ".tar.gz", False))
    return found


def quote(argv):
    if not fsutil.IS_WINDOWS:
        return shlex.join(argv)
    plain = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./\\:=+"
    words = [w if w and all(c in plain for c in w) else "'" + w.replace("'", "''") + "'" for w in argv]
    return "& " + " ".join(words)


def command_line(folder, *steps):
    """One line for PowerShell or a POSIX shell: makes the destination folder, then each step only if the last worked."""
    if fsutil.IS_WINDOWS:
        line = f"New-Item -ItemType Directory -Force '{folder.replace(chr(39), chr(39) * 2)}' | Out-Null; {quote(steps[0])}"
        for step in steps[1:]:
            line += f"; if ($LASTEXITCODE -eq 0) {{ {quote(step)} }}"
        return line
    return " && ".join([quote(["mkdir", "-p", folder]), *map(quote, steps)])
