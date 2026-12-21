"""Backup and compression opportunities: the user's own folders and files nobody changed in months.

Report only. Each finding carries the command that creates and tests the archive; the original is deleted by the user's
decision, never by the scan or by `clean`. The saving is estimated by compressing samples of the real content.
"""

from __future__ import annotations

import lzma
import os
import random
import re
import stat
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

from cleanup import archivers, fsutil
from cleanup.model import COMMAND, Finding, human

MB = 1024 * 1024
SAMPLES, SAMPLE_BYTES = 48, 256 * 1024
MOVE_MIN = 1024 * MB          # content that does not compress is worth moving only when it is big
WORTH = 0.20                  # smallest share of the size compression must save
MAX_CANDIDATES = 40
# A folder with one of these is one thing: archive all of it or nothing.
UNIT_FILES = {".git", "package.json", "pyproject.toml", "setup.py", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
              "build.gradle.kts", "CMakeLists.txt", "composer.json", "Gemfile", "pubspec.yaml", "Makefile",
              "ProjectSettings", "docker-compose.yml", "compose.yaml"}
UNIT_EXT = (".sln", ".csproj", ".uproject", ".xcodeproj", ".blend", ".prproj", ".aep")
PROGRAM_EXT = (".exe", ".dll", ".so", ".dylib", ".sys", ".msi", ".appimage", ".jar")
PROGRAM_DIRS = re.compile(r"^(scoop|miniconda3?|anaconda3?|miniforge3?|go|sdks?|ndk|jdk.*|jre.*|flutter|steam|steamapps|"
                          r"steamlibrary|games|epic games|program files.*|applications|virtualbox vms|appdata|library)$", re.I)


def one_thing(folder):
    """True for a project or a program: its parts are never offered on their own, because the rest still needs them."""
    try:
        names = os.listdir(folder)
    except OSError:
        return True
    return any(n in UNIT_FILES or n.lower().endswith(UNIT_EXT + PROGRAM_EXT) for n in names)


class Survey:
    """What is inside a candidate: the same files the archive command takes."""

    def __init__(self, path):
        self.files, self.size, self.newest = [], 0, 0.0
        self.programs, self.cloud, self.rebuilt = 0, False, 0
        st = fsutil.lstat(path)
        if st and stat.S_ISREG(st.st_mode):
            self.add(path, st)
            return
        stack = [path]
        while stack:
            try:
                entries = list(os.scandir(stack.pop()))
            except OSError:
                continue
            for entry in entries:
                st = fsutil.lstat(entry.path)
                if st is None:
                    continue
                if fsutil.is_cloud_placeholder(st):
                    self.cloud = True
                elif fsutil.is_link(st):
                    continue
                elif stat.S_ISDIR(st.st_mode):
                    if entry.name in archivers.REBUILT:
                        self.rebuilt += 1
                    else:
                        stack.append(entry.path)
                elif stat.S_ISREG(st.st_mode):
                    self.add(entry.path, st)

    def add(self, path, st):
        size = fsutil.allocated(st)
        self.files.append((path, size))
        self.size += size
        self.newest = max(self.newest, fsutil.arrived(st))
        if path.lower().endswith(PROGRAM_EXT):
            self.programs += size


def ratio(files, strong):
    """Compressed share of the original, from samples picked in proportion to file size. 1.0 means no gain."""
    files = [f for f in files if f[1] > 0]
    if not files:
        return 1.0
    pick = random.Random(0)  # the same content always gives the same estimate
    raw = packed = 0
    for path, _ in pick.choices(files, weights=[size for _, size in files], k=SAMPLES):
        try:
            with open(path, "rb") as handle:
                length = os.fstat(handle.fileno()).st_size
                handle.seek(pick.randrange(max(length - SAMPLE_BYTES, 0) + 1))
                block = handle.read(SAMPLE_BYTES)
        except OSError:
            continue
        raw += len(block)
        packed += min(len(lzma.compress(block, preset=1) if strong else zlib.compress(block, 6)), len(block))
    return packed / raw if raw else 1.0


def rolled_up(dirs, roots):
    """{folder: [bytes, newest change]} for every folder including what is below it, up to the scanned roots."""
    total, stops = {}, {fsutil.norm(r) for r in roots}
    for folder, (size, newest) in dirs.items():
        while True:
            row = total.setdefault(folder, [0, 0.0])
            row[0] += size
            row[1] = max(row[1], newest)
            parent = os.path.dirname(folder)
            if fsutil.norm(folder) in stops or parent == folder:
                break
            folder = parent
    return total


def candidates(walk, platform, ctx, starts, cutoff, minimum):
    """The topmost cold folders that are the user's own work, and big cold files outside them."""
    total = rolled_up(walk.dirs, starts)
    children = {}
    for folder in total:
        children.setdefault(os.path.dirname(folder), []).append(folder)
    protected = {fsutil.norm(p) for p in platform.protected_paths()} | {fsutil.norm(s) for s in starts}
    avoid = [*platform.denied_paths(), *(os.path.expanduser(p) for p in ctx.pref("exclude"))]
    chosen, seen = [], set()

    def usable(path):
        return not any(fsutil.is_under(path, a) for a in avoid)

    stack = [s for s in starts if s in total]
    while stack:
        folder = stack.pop()
        if fsutil.norm(folder) in seen or total[folder][0] < minimum or not usable(folder):
            continue
        seen.add(fsutil.norm(folder))
        own = fsutil.norm(folder) not in protected
        if own and PROGRAM_DIRS.match(os.path.basename(folder)):
            continue
        if own and any(fsutil.is_under(a, folder) for a in avoid):
            own = False  # it holds something that must stay: look only at the folders inside
        if own and total[folder][1] < cutoff:
            chosen.append(folder)
            continue
        if own and one_thing(folder):
            continue
        stack.extend(children.get(folder, []))
    for _, path, _ in walk.large:
        st = fsutil.lstat(path)
        parts = path.split(os.sep)
        if st and fsutil.arrived(st) < cutoff and os.path.dirname(path) in walk.dirs and usable(path) \
                and not path.lower().endswith(PROGRAM_EXT) and not any(PROGRAM_DIRS.match(p) for p in parts) \
                and any(fsutil.is_under(path, s) for s in starts) and not any(fsutil.is_under(path, c) for c in chosen) \
                and not inside_one_thing(path, protected):
            chosen.append(path)
    return sorted(chosen, key=lambda p: -(total[p][0] if p in total else fsutil.allocated(fsutil.lstat(p))))[:MAX_CANDIDATES]


def inside_one_thing(path, stops):
    folder = os.path.dirname(path)
    while fsutil.norm(folder) not in stops and os.path.dirname(folder) != folder:
        if one_thing(folder):
            return True
        folder = os.path.dirname(folder)
    return False


def other_drives(ctx, path):
    """Local drives with room that are not the one the content is on, the emptiest first. Never a cloud drive."""
    source = ctx.drive_of(path)
    return sorted((d for d in ctx.drives if d is not source and not d.excluded and d.kind in ("fixed", "removable") and d.free),
                  key=lambda d: -d.free)


def free_name(folder, stem, ext):
    base = os.path.join(folder, f"{stem}-{time.strftime('%Y%m%d')}")
    path, number = base + ext, 2
    while os.path.lexists(path):
        path, number = f"{base}-{number}{ext}", number + 1
    return path


def finding(path, survey, share, tool, ctx):
    size, packed = survey.size, int(survey.size * share)
    saves = size - packed
    compress = tool is not None and saves >= ctx.pref("min_archive_mb") * MB and saves >= size * WORTH
    if not compress and size < MOVE_MIN:
        return None
    needed = packed if compress else size
    away = next((d for d in other_drives(ctx, path) if d.free > needed * 1.1), None)
    source_drive = ctx.drive_of(path)
    name, months = os.path.basename(path), int((time.time() - survey.newest) / (30 * fsutil.DAY))
    folder = os.path.join(away.root, "Backups") if away else os.path.dirname(path)
    command = where = ""
    if compress and (away or (source_drive and source_drive.free > packed * 1.1)):
        where = free_name(folder, name, tool.ext)
        command = archivers.command_line(folder, *tool.commands(path, where))
    elif not compress and away:
        where = free_name(folder, name, "" if os.path.isdir(path) else os.path.splitext(name)[1])
        command = copy_command(path, where)
    frees = size if away or not compress else saves
    if compress:
        reason = f"No change for {months} months; {human(size)} compresses to about {human(packed)}."
    else:
        reason = f"No change for {months} months; compressing it saves too little, so only moving it frees space."
    if not command:
        reason += f" No local drive has room for the {'archive' if compress else 'copy'}: connect an external drive and scan again."
    if survey.rebuilt:
        reason += " Folders such as node_modules and .venv are left out: an install recreates them."
    return Finding(
        category="archive", title=f"{'Compress' if compress else 'Move to another drive'}: {name}", action=COMMAND,
        level="safe", manual=True, size=frees, estimate=compress, paths=[path], command=command or None,
        reason=reason, risk="Not changed is not the same as not used: programs may still read it (sample libraries, game data), so ask "
             "first. Space comes back only after the original is deleted, once the copy was tested and the user agreed. "
             "One copy on one drive is not a backup.",
        restore="Extract the archive, or copy the folder back.", drive=getattr(source_drive, "id", None),
        details={"kind": "compress" if compress else "move", "tool": tool.name if compress else None, "original_size": size,
                 "packed_size": packed if compress else size, "destination": where, "files": len(survey.files),
                 "idle_months": months})


def copy_command(source, target):
    if os.path.isdir(source):
        if fsutil.IS_WINDOWS:
            return archivers.quote(["robocopy", source, target, "/E", "/COPY:DAT", "/DCOPY:T", "/XJ", "/R:1", "/W:1"])
        return archivers.command_line(os.path.dirname(target), ["cp", "-a", source, target])
    if fsutil.IS_WINDOWS:
        return archivers.command_line(os.path.dirname(target), ["cmd", "/c", "copy", "/v", source, target])
    return archivers.command_line(os.path.dirname(target), ["cp", "-a", source, target])


def archive_findings(walk, platform, ctx, roots):
    tools = archivers.find()
    tool = tools[0] if tools else None
    ctx.archivers = [{"name": t.name, "exe": t.exe} for t in tools]
    if not tool:
        ctx.note("No archiver was found (7-Zip, WinRAR, or tar), so only moves to another drive are suggested.")
    starts = []
    for root in roots:  # on the system drive, only the home folder holds the user's own files
        drive = ctx.drive_of(root)
        starts.append(str(platform.home) if drive and drive.system and fsutil.is_under(platform.home, root) else root)
    cutoff = time.time() - ctx.pref("archive_age_days") * fsutil.DAY
    minimum = ctx.pref("min_archive_mb") * MB
    paths = candidates(walk, platform, ctx, starts, cutoff, minimum)

    def evaluate(path):
        survey = Survey(path)
        if survey.cloud or survey.size < minimum or survey.newest >= cutoff or survey.programs > survey.size * 0.2:
            return None
        return finding(path, survey, ratio(survey.files, tool.strong) if tool else 1.0, tool, ctx)

    with ThreadPoolExecutor(max_workers=ctx.jobs) as pool:
        return sorted((f for f in pool.map(evaluate, paths) if f), key=lambda f: -f.size)
