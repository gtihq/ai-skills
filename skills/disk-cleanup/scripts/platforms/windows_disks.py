"""WSL and Docker virtual disks on Windows: where they are, how much of each is empty, and how to give it back.

A .vhdx grows with what is written inside it and never shrinks when files are deleted, so `docker prune` alone frees
nothing on the Windows drive.
"""

from __future__ import annotations

import glob
import json
import os
from pathlib import Path

from cleanup import fsutil
from cleanup.model import SETTING, Finding, human

GB = 1024 ** 3
DOCKER_DISTRO = "docker-desktop"
DOCKER_MOUNT = "/mnt/docker-desktop-disk"


def plain(path):
    """A registry path without the \\\\?\\ prefix."""
    return path[4:] if path.startswith("\\\\?\\") else path


def docker_settings(roaming):
    for name in ("settings-store.json", "settings.json"):
        try:
            return json.loads((Path(roaming) / "Docker" / name).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
    return {}


def find_disks(local, roaming, program_data, distros):
    """[(path, distro name or None)]. `distros` is [(name, base path, file name)] from the registry."""
    disks = {}
    for name, base, file in distros:
        path = os.path.join(plain(base), file or "ext4.vhdx")
        disks[fsutil.norm(path)] = (path, name)
    docker_roots = [os.path.join(str(local), "Docker", "wsl")]
    # Docker Desktop keeps <root>\main (its distribution) next to <root>\disk\docker_data.vhdx, on any drive.
    docker_roots += [os.path.dirname(plain(base)) for name, base, _ in distros if name.startswith(DOCKER_DISTRO)]
    settings = {str(k).lower(): v for k, v in docker_settings(roaming).items()}
    for key in ("customwsldistrodir", "datafolder"):
        value = settings.get(key)
        if isinstance(value, str) and value:
            docker_roots += [value, os.path.join(value, "DockerDesktopWSL")]
    patterns = [os.path.join(glob.escape(root), "*", "*.vhdx") for root in docker_roots]
    patterns += [os.path.join(glob.escape(str(local)), "Packages", "*", "LocalState", "ext4.vhdx"),
                 os.path.join(glob.escape(str(local)), "wsl", "*", "ext4.vhdx"),
                 os.path.join(glob.escape(str(program_data)), "DockerDesktop", "vm-data", "*.vhdx")]
    for pattern in patterns:
        for path in glob.glob(pattern):
            disks.setdefault(fsutil.norm(path), (path, None))
    return list(disks.values())


def size_on_disk(path):
    """Bytes the file takes on the drive; for a sparse .vhdx that is less than its length."""
    st = fsutil.lstat(path)
    if st is None:
        return 0
    if fsutil.IS_WINDOWS:
        import ctypes
        high = ctypes.c_ulong(0)
        function = ctypes.windll.kernel32.GetCompressedFileSizeW
        function.restype = ctypes.c_ulong
        ctypes.windll.kernel32.SetLastError(0)
        low = function(ctypes.c_wchar_p(path), ctypes.byref(high))
        if low != 0xFFFFFFFF or ctypes.windll.kernel32.GetLastError() == 0:
            return (high.value << 32) + low
    return fsutil.allocated(st)


def running_distros():
    text = fsutil.run(["wsl", "--list", "--running", "--quiet"], timeout=30) or ""
    return {line.strip() for line in text.replace("\0", "").splitlines() if line.strip()}


def parse_df_used(text):
    """Used bytes from `df -k -P <mount>`: a header, then device, blocks, used, available, percent, mount."""
    rows = [line.split() for line in (text or "").strip().splitlines()[1:]]
    if not rows or len(rows[-1]) < 6 or not rows[-1][2].isdigit():
        return None
    return int(rows[-1][2]) * 1024


def used_inside(distro, mount, running):
    """Only a distribution that is already running is asked: the scan never starts one."""
    if distro not in running:
        return None
    return parse_df_used(fsutil.run(["wsl", "-d", distro, "--", "df", "-k", "-P", mount], timeout=30))


def compact_steps(path, distro, mount, docker):
    steps = []
    if distro:
        steps.append(f"wsl -d {distro} -u root -- fstrim {mount}")
    if docker:
        steps.append("quit Docker Desktop from its tray icon")
    steps += ["wsl --shutdown", "in an elevated prompt, run diskpart and type: "
              f'select vdisk file="{path}" / attach vdisk readonly / compact vdisk / detach vdisk / exit']
    return "; ".join(steps)


def virtual_disk_findings(ctx, local, roaming, program_data, distros):
    disks = [(p, name, size_on_disk(p)) for p, name in find_disks(local, roaming, program_data, distros)
             if ctx.on_selected(p)]
    disks = [d for d in disks if d[2] >= 10 * GB]
    if not disks:
        return []
    running = running_distros()
    findings = []
    for path, distro, size in disks:
        name = os.path.basename(path)
        data_disk = name.lower() == "docker_data.vhdx"
        docker = data_disk or "docker" in path.lower()
        inside, mount = (DOCKER_DISTRO, DOCKER_MOUNT) if data_disk else (distro, "/")
        # A WSL 2 disk with no registered distribution was left behind; docker_data and Hyper-V disks never have one.
        leftover = not distro and not data_disk and "vm-data" not in path.lower()
        used = used_inside(inside, mount, running) if inside else None
        empty = max(size - used, 0) if used is not None else None
        if empty is not None and empty < GB and not data_disk:
            continue
        reason = f"The .vhdx takes {human(size)} on the Windows drive"
        if empty is not None:
            reason += f" and {human(used)} is in use inside it, so {human(empty)} comes back by compacting it."
        elif leftover:
            reason += ". No registered WSL distribution uses it, so it may be left over from an old install."
        else:
            reason += f". Start {'Docker Desktop' if docker else 'the distribution'} and scan again to see how much is empty."
        if docker and not leftover:
            reason += " Images, containers, and volumes deleted in Docker stay allocated here: prune first, then compact."
        title = "Docker data disk (docker_data.vhdx) never shrinks" if data_disk else \
            f"{'Docker' if docker else 'WSL'} virtual disk never shrinks ({distro or os.path.basename(os.path.dirname(path))})"
        findings.append(Finding(
            category="config", title=title, action=SETTING, level="aggressive", admin=True, size=empty or 0, estimate=True,
            paths=[path], manual=True,
            command="Check that nothing needs this disk (`wsl --list --verbose`), then ask the user before deleting it"
                    if leftover else compact_steps(path, inside, mount, docker),
            reason=reason, risk="Every WSL distribution and container stops while the disk is compacted. Never delete the "
                                "file of a disk in use: it holds every image, container, and volume.",
            restore="Nothing to restore; the disk grows again as needed.",
            drive=getattr(ctx.drive_of(path), "id", None),
            details={"vhdx_size": size, "used_inside": used, "distro": distro}))
    return findings
