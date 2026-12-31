"""Tests for the Disk Cleanup scripts.

Drive detection is tested on mount tables and volume labels written as text, so Google Drive on any letter, rclone
mounts, and btrfs subvolumes are covered on every system. The scan and the cleaner run against folders in a
temporary directory with a small platform whose home is that directory. Nothing outside it is read or deleted.
"""

import io
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from cleanup import archivers, elevate, fsutil, huggingface, packages, scanners, worktrees  # noqa: E402
from cleanup.clean import Guard, choose, execute  # noqa: E402
from cleanup.drives import Drive, classify, google_drive_reason, select  # noqa: E402
from cleanup.model import DEFAULT_PREFERENCES, Finding, parse_human, parse_level, within  # noqa: E402
from platforms.base import Context, Platform, Target  # noqa: E402
from platforms.linux import group_drives, parse_mountinfo  # noqa: E402
from platforms.macos import parse_df  # noqa: E402
from platforms.base import unused_program  # noqa: E402
from platforms import windows_disks  # noqa: E402
from platforms.windows import SKIP_PROGRAMS, parse_shadow_storage, parse_userassist, uac_launch  # noqa: E402

DAY = 86400


def write(path, data=b"x", age_days=0):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if age_days:
        old = time.time() - age_days * DAY
        os.utime(path, (old, old))
    return str(path)


class FakePlatform(Platform):
    name = "test"

    def __init__(self, home):
        super().__init__()
        self.home = Path(home)

    def protected_paths(self):
        return super().protected_paths() + [str(self.home)]

    def data_roots(self, ctx, drive):
        return [str(self.home)]


def context(home, level="aggressive", **prefs):
    drive = Drive(id="T", mountpoints=[str(home)], system=True)
    return Context(level=level, prefs={**DEFAULT_PREFERENCES, "min_duplicate_mb": 0, "min_finding_mb": 0, **prefs},
                   drives=[drive], selected=[drive], elevated=False, jobs=2)


class LevelTests(unittest.TestCase):
    def test_portuguese_and_english_names(self):
        self.assertEqual(parse_level("seguro"), "safe")
        self.assertEqual(parse_level("Agressivo"), "aggressive")
        self.assertEqual(parse_level("não ligo"), "yolo")
        self.assertEqual(parse_level("nao-ligo"), "yolo")
        with self.assertRaises(ValueError):
            parse_level("tudo")

    def test_a_level_includes_the_levels_below_it(self):
        self.assertTrue(within("safe", "aggressive"))
        self.assertTrue(within("aggressive", "yolo"))
        self.assertFalse(within("yolo", "aggressive"))

    def test_sizes_from_tool_output(self):
        self.assertEqual(parse_human("1.5GB"), int(1.5 * 1024 ** 3))
        self.assertEqual(parse_human("512 MiB"), 512 * 1024 ** 2)
        self.assertEqual(parse_human("2,5 GB"), int(2.5 * 1024 ** 3))
        self.assertEqual(parse_human("nothing"), 0)


class DriveTests(unittest.TestCase):
    def test_google_drive_is_found_by_label_on_any_letter(self):
        for letter in ("G:", "H:", "Z:"):
            drive = classify(Drive(id=letter, mountpoints=[letter + "\\"], label="Google Drive", fstype="FAT32"))
            self.assertTrue(drive.excluded, letter)
            self.assertIn("Google Drive", drive.exclude_reason)

    def test_google_drive_is_found_by_its_folders_when_the_label_was_renamed(self):
        reason = google_drive_reason(label="Trabalho", fstype="FAT32", mountpoint="K:\\",
                                     root_names=["Meu Drive", "Drives compartilhados"])
        self.assertIn("Google Drive layout", reason)

    def test_google_drive_is_found_by_the_registry_mount_point(self):
        reason = google_drive_reason(label="Data", fstype="NTFS", mountpoint="M:\\", registry_mounts=["M"])
        self.assertTrue(reason)

    def test_rclone_and_ocamlfuse_mounts_are_excluded(self):
        for fstype in ("fuse.rclone", "fuse.google-drive-ocamlfuse"):
            drive = classify(Drive(id="/mnt/g", mountpoints=["/mnt/g"], fstype=fstype))
            self.assertTrue(drive.excluded, fstype)

    def test_a_normal_data_drive_is_not_excluded(self):
        drive = classify(Drive(id="D:", mountpoints=["D:\\"], label="Dados", fstype="NTFS"), ["Fotos", "Jogos"])
        self.assertFalse(drive.excluded)

    def test_auto_mode_selects_only_the_system_drive(self):
        drives = [Drive(id="C:", mountpoints=["C:\\"], system=True), Drive(id="D:", mountpoints=["D:\\"])]
        selected, _ = select(drives, ["D:"], auto=True)
        self.assertEqual([d.id for d in selected], ["C:"])

    def test_naming_google_drive_never_selects_it(self):
        gdrive = classify(Drive(id="G:", mountpoints=["G:\\"], label="Google Drive"))
        drives = [Drive(id="C:", mountpoints=["C:\\"], system=True), Drive(id="D:", mountpoints=["D:\\"]), gdrive]
        selected, refused = select(drives, ["d", "G:"])
        self.assertEqual([d.id for d in selected], ["D:"])
        self.assertEqual(refused[0][0], "G:")
        self.assertIn("Google Drive", refused[0][1])

    def test_mountinfo_groups_btrfs_subvolumes_and_drops_virtual_file_systems(self):
        text = "\n".join([
            "29 1 0:26 /@ / rw,relatime shared:1 - btrfs /dev/nvme0n1p2 rw",
            "30 29 0:26 /@home /home rw,relatime shared:2 - btrfs /dev/nvme0n1p2 rw",
            "31 29 0:5 / /proc rw - proc proc rw",
            "32 29 7:1 / /snap/core/1 ro - squashfs /dev/loop1 ro",
            "33 29 0:40 / /var/lib/lxcfs rw - fuse.lxcfs lxcfs rw",
            "34 29 8:17 / /mnt/My\\040Data rw - ext4 /dev/sdb1 rw",
            "35 29 0:50 / /home/u/gdrive rw - fuse.rclone gdrive: rw",
        ])
        drives = group_drives(parse_mountinfo(text), labels={"/dev/sdb1": "Data"})
        by_id = {d.id: d for d in drives}
        self.assertEqual(by_id["/"].mountpoints, ["/", "/home"])
        self.assertTrue(by_id["/"].system)
        self.assertEqual(by_id["/dev/sdb1"].mountpoints, ["/mnt/My Data"])
        self.assertNotIn("/var/lib/lxcfs", [m for d in drives for m in d.mountpoints])
        rclone = classify(by_id["/home/u/gdrive"])
        self.assertTrue(rclone.excluded)

    def test_macos_df_parsing_keeps_names_with_spaces(self):
        text = ("Filesystem 1024-blocks Used Available Capacity Mounted on\n"
                "/dev/disk3s1s1 488245288 10000000 200000000 5% /\n"
                "/dev/disk5s1 976762584 1000 976761584 1% /Volumes/Backup Disk\n")
        rows = parse_df(text)
        self.assertEqual(rows[1][1], "/Volumes/Backup Disk")
        self.assertEqual(rows[0][3], 200000000 * 1024)

    def test_vssadmin_output_in_portuguese(self):
        text = ("Espaço de Armazenamento de Cópia de Sombra Usado: 12,5 GB (6%)\n"
                "Espaço de Armazenamento de Cópia de Sombra Alocado: 13 GB (6%)\n"
                "Espaço Máximo de Armazenamento de Cópia de Sombra: 46,5 GB (20%)\n")
        [(used, _allocated, maximum, percent)] = parse_shadow_storage(text)
        self.assertEqual(percent, 20)
        self.assertGreater(maximum, used)

    def test_sysinternals_du_csv(self):
        text = "Path,CurrentFileCount,CurrentFileSize,FileCount,DirectoryCount,DirectorySize,DirectorySizeOnDisk\n" \
               "C:\\Temp,3,100,10,2,5000,8192\n"
        self.assertEqual(fsutil.parse_sysinternals_du(text), 8192)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.platform = FakePlatform(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def test_duplicates_keep_the_original_and_skip_programs_and_repositories(self):
        photo = b"photo" * 1000
        original = write(self.home / "Pictures/trip/beach.jpg", photo, age_days=100)
        write(self.home / "Downloads/beach (1).jpg", photo)
        write(self.home / "sdk/toolchains/lib/libfoo.so", b"lib" * 1000)
        write(self.home / "Android/ndk/lib/libfoo.so", b"lib" * 1000)
        write(self.home / "project/.git/HEAD", b"ref")
        write(self.home / "project/notes.md", b"same text" * 100)
        write(self.home / "Documents/notes.md", b"same text" * 100)
        ctx = context(self.home)
        findings, _ = scanners.scan_data(self.platform, ctx)
        dups = [f for f in findings if f.category == "duplicates"]
        self.assertEqual(len(dups), 1)
        self.assertEqual(dups[0].keep, original)
        self.assertEqual(dups[0].paths, [str(self.home / "Downloads/beach (1).jpg")])
        self.assertEqual(dups[0].level, "aggressive")

    def test_deep_trees_are_walked_in_worker_processes(self):
        video = b"video" * 2000
        deep = self.home / "Videos" / "a" / "b" / "c" / "d" / "e" / "f"
        write(deep / "clip.mp4", video)
        write(self.home / "Downloads" / "x" / "y" / "z" / "w" / "v" / "clip.mp4", video)
        ctx = context(self.home)
        walk = scanners.walk_data(self.platform, ctx, [str(self.home)])
        self.assertEqual(walk.files, 2)
        self.assertEqual(len(walk.by_size[len(video)]), 2)
        self.assertFalse(any("Process pool unavailable" in n for n in ctx.notes), ctx.notes)

    def test_a_copy_in_a_backup_folder_is_kept_and_needs_yolo(self):
        data = b"contract" * 1000
        write(self.home / "Documents/contract.pdf", data)
        backup = write(self.home / "Backup 2024/contract.pdf", data)
        ctx = context(self.home)
        [dup] = [f for f in scanners.scan_data(self.platform, ctx)[0] if f.category == "duplicates"]
        self.assertEqual(dup.keep, backup)
        self.assertEqual(dup.level, "yolo")
        self.assertFalse(dup.auto)

    def test_build_folders_need_their_marker_and_stale_projects_are_aggressive(self):
        write(self.home / "old-app/package.json", b"{}", age_days=400)
        write(self.home / "old-app/node_modules/lib/index.js", b"x" * 5000, age_days=400)
        os.utime(self.home / "old-app", (time.time() - 400 * DAY,) * 2)
        os.utime(self.home / "old-app/node_modules", (time.time() - 400 * DAY,) * 2)
        write(self.home / "photos/build/IMG_1.jpg", b"y" * 5000)
        ctx = context(self.home)
        dev = [f for f in scanners.scan_data(self.platform, ctx)[0] if f.category == "dev"]
        self.assertEqual([os.path.basename(f.paths[0]) for f in dev], ["node_modules"])
        self.assertEqual(dev[0].level, "aggressive")

    def test_global_packages_extensions_and_hidden_folders_are_not_build_output(self):
        for path in (".nvm/versions/node/v22/lib/node_modules/pm2",
                     ".cursor/extensions/ms-azuretools.containers-2.4.5/",
                     ".npm/_npx/668c188756b835f3",
                     "nodejs/node_modules/pm2",
                     "app/node_modules/vite"):
            write(self.home / path / "package.json", b"{}", age_days=400)
            write(self.home / path / "node_modules/x/index.js", b"x" * 5000, age_days=400)
            write(self.home / path / "dist/index.js", b"x" * 5000, age_days=400)
        write(self.home / "app/package.json", b"{}", age_days=400)
        ctx = context(self.home)
        dev = [f for f in scanners.scan_data(self.platform, ctx)[0] if f.category == "dev"]
        self.assertEqual([f.paths[0] for f in dev], [str(self.home / "app/node_modules")])

    def test_dist_outside_a_git_repository_is_never_build_output(self):
        write(self.home / "site/package.json", b"{}", age_days=400)
        write(self.home / "site/dist/index.html", b"x" * 5000, age_days=400)
        ctx = context(self.home)
        dev = [f for f in scanners.scan_data(self.platform, ctx)[0] if f.category == "dev"]
        self.assertEqual(dev, [])

    def test_old_installers_in_downloads(self):
        write(self.home / "Downloads/setup.exe", b"z" * 4096, age_days=60)
        write(self.home / "Downloads/new.dmg", b"z" * 4096, age_days=1)
        write(self.home / "Downloads/photos.zip", b"z" * 4096, age_days=60)
        (self.home / "Downloads/photos").mkdir()
        ctx = context(self.home)
        found = {f.title: f for f in scanners.download_findings(self.platform, ctx)}
        installers = [f for t, f in found.items() if t.startswith("Installers") and f.level == "aggressive"][0]
        self.assertEqual([os.path.basename(p) for p in installers.paths], ["setup.exe"])
        self.assertTrue(any(t.startswith("Archives in Downloads already extracted") for t in found))
        self.assertFalse(any("new.dmg" in p for f in found.values() for p in f.paths))

    def test_emptying_a_temp_folder_keeps_recent_files_and_sockets_names(self):
        old = write(self.home / "tmp/old.log", b"a" * 100, age_days=10)
        new = write(self.home / "tmp/new.log", b"b" * 100)
        kept = write(self.home / "tmp/.X11-unix/X0", b"", age_days=10)
        freed, removed, errors = fsutil.empty_folder(self.home / "tmp", older_than_days=2)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))
        self.assertTrue(os.path.exists(kept))
        self.assertEqual((removed, errors), (1, []))


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.ctx = context(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def project_with_playwright(self, name, revisions):
        core = self.home / name / "node_modules/playwright-core"
        browsers = [{"name": n, "revision": r} for n, r in revisions.items()]
        write(core / "browsers.json", json.dumps({"browsers": browsers}).encode())
        return core

    def test_playwright_revisions_no_install_uses_are_safe_to_delete(self):
        cache = self.home / ".cache/ms-playwright"
        core = self.project_with_playwright("app", {"chromium": "1248", "chromium-headless-shell": "1248"})
        for folder in ("chromium-1248", "chromium_headless_shell-1248", "chromium-1200", "firefox-1400"):
            write(cache / folder / "chrome", b"x" * 4096)
        write(cache / ".links/aaa", str(core).encode())
        write(cache / ".links/bbb", str(self.home / "deleted-project/node_modules/playwright-core").encode())
        [finding] = packages.playwright_findings(cache, [], self.ctx)
        self.assertEqual(finding.level, "safe")
        self.assertEqual(sorted(os.path.basename(p) for p in finding.paths), ["chromium-1200", "firefox-1400"])

    def test_without_install_links_the_newest_and_referenced_revisions_stay(self):
        cache = self.home / ".cache/ms-playwright"
        self.project_with_playwright("old", {"chromium": "1100"})
        for folder in ("chromium-1100", "chromium-1150", "chromium-1248"):
            write(cache / folder / "chrome", b"x" * 4096)
        [finding] = packages.playwright_findings(cache, [str(self.home / "old/node_modules")], self.ctx)
        self.assertEqual(finding.level, "aggressive")
        self.assertEqual([os.path.basename(p) for p in finding.paths], ["chromium-1150"])

    def test_old_puppeteer_builds_go_but_the_newest_and_used_ones_stay(self):
        cache = self.home / ".cache/puppeteer"
        for build in ("linux-120.0.6099.109", "linux-125.0.6422.60", "linux-131.0.6778.85"):
            write(cache / "chrome" / build / "chrome", b"x" * 4096)
        write(self.home / "app/node_modules/puppeteer-core/lib/cjs/puppeteer/revisions.js",
              b"exports.PUPPETEER_REVISIONS = { chrome: '125.0.6422.60', firefox: 'stable_126.0' };")
        used = packages.used_puppeteer_builds([str(self.home / "app/node_modules")])
        [finding] = packages.versioned_cache_findings("Puppeteer", cache, [str(cache / "chrome")], used, self.ctx, "x")
        self.assertEqual([os.path.basename(p) for p in finding.paths], ["linux-120.0.6099.109"])

    def test_old_cypress_binaries_go_but_the_newest_and_used_ones_stay(self):
        cache = self.home / ".cache/Cypress"
        for version in ("12.0.0", "13.0.0", "13.6.0"):
            write(cache / version / "Cypress/cypress", b"x" * 4096)
        write(self.home / "app/node_modules/cypress/package.json", b'{"version": "12.0.0"}')
        [finding] = packages.cypress_findings(cache, [str(self.home / "app/node_modules")], self.ctx)
        self.assertEqual([os.path.basename(p) for p in finding.paths], ["13.0.0"])

    def test_node_versions_repeat_global_packages_and_old_ones_are_offered_but_never_automatic(self):
        from unittest import mock
        nvm = self.home / ".nvm"
        for version in ("v18.20.0", "v20.1.0", "v20.9.0", "v22.0.0", "v25.2.1", "v26.1.0"):
            write(nvm / "versions/node" / version / "lib/node_modules/pm2/index.js", b"x" * 4096)
            write(nvm / "versions/node" / version / "lib/node_modules/npm/index.js", b"x" * 4096)
        write(nvm / "alias/default", b"22")
        write(self.home / "legacy/.nvmrc", b"20\n")
        write(self.home / "legacy/node_modules/x/index.js", b"x")
        with mock.patch.dict(os.environ, {"NVM_DIR": str(nvm)}), \
                mock.patch.object(packages.fsutil, "run", return_value="v25.2.1\n"):
            findings = packages.node_version_findings("linux", self.home, self.ctx, [str(self.home / "legacy/node_modules")])
        report = [f for f in findings if f.action == "report"]
        commands = [f for f in findings if f.action == "command"]
        self.assertIn("pm2 in 6 versions", report[0].reason)
        self.assertNotIn("npm in", report[0].reason)
        # kept: v25.2.1 current, v26.1.0 newest, v22.0.0 default, v20.9.0 the newest match of the .nvmrc pin "20"
        self.assertEqual(sorted(f.title.split()[1] for f in commands), ["v18.20.0", "v20.1.0"])
        self.assertFalse(commands[0].auto)
        self.assertEqual(commands[0].level, "yolo")

    def test_versions_sort_by_number_not_by_text(self):
        self.assertGreater(packages.version_key("v26.1.0"), packages.version_key("v18.20.0"))
        self.assertGreater(packages.version_key("linux-131.0.6778.85"), packages.version_key("linux-125.0.6422.60"))

    def test_heavy_packages_copied_into_projects_are_reported_and_hardlinks_are_free(self):
        from unittest import mock
        for project in ("a", "b"):
            write(self.home / project / "node_modules/electron/dist/electron", b"x" * 8192)
        shared = write(self.home / "c/node_modules/electron/dist/electron", b"y" * 8192)
        os.link(shared, self.home / "store-copy")
        nm = [str(self.home / p / "node_modules") for p in ("a", "b", "c")]
        with mock.patch.object(packages, "COPY_MIN", 1):
            [finding] = packages.copied_package_findings(nm, [], self.ctx)
        self.assertEqual(finding.title, "electron copied into 3 projects")
        self.assertEqual(finding.action, "report")
        self.assertEqual(finding.size, 2 * packages.single_link_size(self.home / "a/node_modules/electron"))


@unittest.skipUnless(fsutil.run_exists("git"), "git is not installed")
class WorktreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.repo = self.home / "repo"
        self.git("init", "-q", "-b", "main", str(self.repo))
        write(self.repo / "README.md", b"hello")
        self.git("-C", str(self.repo), "add", ".")
        self.git("-C", str(self.repo), "commit", "-q", "-m", "first")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        import subprocess
        subprocess.run(["git", *args], check=True, env=self.env, capture_output=True)

    def add(self, name, *extra):
        path = self.home / "worktrees" / name
        self.git("-C", str(self.repo), "worktree", "add", "-q", *extra, str(path))
        return path

    def age(self, path, days):
        old = time.time() - days * DAY
        gitdir = worktrees.read_gitdir(str(path))

        def touch(p):
            try:
                os.utime(p, (old, old), follow_symlinks=False)
            except NotImplementedError:
                # Windows has no utime without following symlinks; regular files behave the same either way.
                os.utime(p, (old, old))

        for folder in (path, Path(gitdir)):
            for root, dirs, files in os.walk(folder):
                for name in dirs + files:
                    touch(os.path.join(root, name))
            os.utime(folder, (old, old))

    def scan(self):
        walk = scanners.WalkResult()
        walk.worktrees = [str(p) for p in (self.home / "worktrees").iterdir()] if (self.home / "worktrees").exists() else []
        walk.worktrees.append(str(self.repo))  # the main repository has a .git folder, not a file: ignored
        return {Path(f.paths[0]).name if f.action == "command" else f.title: f
                for f in worktrees.worktree_findings(walk, context(self.home), set(scanners.ARTIFACTS))}

    def test_only_a_stale_clean_worktree_is_removed_and_its_branch_stays(self):
        stale = self.add("old-feature", "-b", "old-feature")
        self.add("recent", "-b", "recent")
        self.age(stale, 60)
        found = self.scan()
        self.assertEqual(list(found), ["old-feature"])
        finding = found["old-feature"]
        self.assertEqual((finding.level, finding.auto), ("aggressive", True))
        self.assertEqual(finding.command[-3:], ["worktree", "remove", str(stale)])
        self.assertIn("branch old-feature stays", finding.reason)

    def test_uncommitted_work_detached_commits_orphans_and_locks_are_never_removed(self):
        dirty = self.add("dirty", "-b", "dirty")
        write(dirty / "notes.txt", b"work in progress")
        detached = self.add("detached", "--detach")
        write(detached / "new.txt", b"x")
        self.git("-C", str(detached), "add", ".")
        self.git("-C", str(detached), "commit", "-q", "-m", "only here")
        locked = self.add("locked", "-b", "locked")
        self.git("-C", str(self.repo), "worktree", "lock", str(locked))
        for path in (dirty, detached, locked):
            self.age(path, 60)
        orphan = self.home / "worktrees" / "orphan"
        write(orphan / ".git", f"gitdir: {self.home}/gone/.git/worktrees/orphan".encode())
        found = self.scan()
        self.assertFalse(any(f.action == "command" for f in found.values()), list(found))
        titles = " | ".join(found)
        self.assertIn("uncommitted changes (1)", titles)
        self.assertIn("commits on no branch (1)", titles)
        self.assertIn("repository is gone (1)", titles)
        self.assertNotIn("locked", " ".join(p for f in found.values() for p in f.paths))

    def test_removing_through_the_cleaner_keeps_the_branch(self):
        stale = self.add("done", "-b", "done")
        self.age(stale, 60)
        finding = self.scan()["done"]
        from cleanup.clean import run_command
        result = run_command(finding, None, lambda entry: None)
        self.assertEqual(result["problems"], [])
        self.assertFalse(stale.exists())
        branches = __import__("subprocess").run(["git", "-C", str(self.repo), "branch", "--list", "done"],
                                                capture_output=True, text=True, env=self.env).stdout
        self.assertIn("done", branches)


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.platform = FakePlatform(self.home)
        drive = Drive(id="T", mountpoints=[str(self.home)], system=True)
        self.guard = Guard(self.platform, [drive], ["T"])

    def tearDown(self):
        self.tmp.cleanup()

    def finding(self, **kw):
        base = dict(category="caches", title="cache", action="delete_contents", level="safe", auto=True)
        return Finding(**{**base, **kw})

    def test_nothing_is_chosen_without_ids_categories_or_auto(self):
        chosen, _ = choose([self.finding()], "yolo")
        self.assertEqual(chosen, [])

    def test_auto_mode_takes_only_auto_findings_within_the_level(self):
        safe = self.finding(title="a")
        yolo = self.finding(title="b", level="yolo")
        volumes = self.finding(title="c", action="command", command=["docker", "volume", "prune"], auto=False)
        setting = self.finding(title="d", action="setting", category="config", command=["x"])
        admin = self.finding(title="e", admin=True)
        chosen, skipped = choose([safe, yolo, volumes, setting, admin], "aggressive", auto=True, run_commands=True)
        self.assertEqual([f.title for f in chosen], ["a"])
        reasons = {f.title: r for f, r in skipped}
        self.assertNotIn("b", reasons)  # above the level: out of scope, not pending
        self.assertIn("explicit yes", reasons["c"])
        self.assertIn("never in automatic mode", reasons["d"])
        self.assertIn("administrator", reasons["e"])

    def test_an_id_the_user_named_runs_whatever_its_level(self):
        yolo = self.finding(title="y", level="yolo")
        chosen, skipped = choose([yolo], "safe", ids=[yolo.id])
        self.assertEqual(chosen, [yolo])
        self.assertEqual(choose([yolo], "safe", categories=["caches"])[0], [])

    def test_a_setting_runs_only_by_id_with_the_system_flag(self):
        setting = self.finding(action="setting", category="config", command=["x"])
        self.assertEqual(choose([setting], "yolo", ids=[setting.id])[0], [])
        self.assertEqual(choose([setting], "yolo", ids=[setting.id], allow_system=True)[0], [setting])

    def test_manual_steps_are_never_run(self):
        manual = self.finding(action="setting", category="config", command="Settings > Storage", manual=True)
        chosen, skipped = choose([manual], "yolo", ids=[manual.id], allow_system=True)
        self.assertEqual(chosen, [])
        self.assertIn("manual", skipped[0][1])

    def test_guard_refuses_protected_denied_linked_and_foreign_paths(self):
        write(self.home / ".ssh/id_ed25519")
        write(self.home / "Documents/a.txt")
        self.assertIn("protected", self.guard.check(str(self.home / "Documents")))
        self.assertIn("never touched", self.guard.check(str(self.home / ".ssh/id_ed25519")))
        self.assertIsNone(self.guard.check(str(self.home / "Documents/a.txt")))
        if hasattr(os, "symlink"):
            os.symlink(self.home / "Documents", self.home / "link")
            self.assertIn("link", self.guard.check(str(self.home / "link")))
        other = tempfile.mkdtemp()
        try:
            self.assertIn("not on any known drive", self.guard.check(other))
        finally:
            os.rmdir(other)

    def test_emptying_a_protected_folder_is_allowed_but_deleting_it_is_not(self):
        write(self.home / "tmp/old.log")
        guard = Guard(self.platform, [Drive(id="T", mountpoints=[str(self.home)], system=True)], ["T"])
        guard.protected.append(str(self.home / "tmp"))
        self.assertIsNone(guard.check(str(self.home / "tmp"), contents=True))
        self.assertIn("protected", guard.check(str(self.home / "tmp")))
        self.assertIn("protected", guard.check(str(self.home), contents=True))

    def test_guard_refuses_an_excluded_drive_and_user_exclusions(self):
        gdrive = classify(Drive(id="G", mountpoints=[str(self.home / "gd")], label="Google Drive"))
        guard = Guard(self.platform, [Drive(id="T", mountpoints=[str(self.home)], system=True), gdrive], ["T", "G"],
                      exclude=[str(self.home / "keep")])
        write(self.home / "gd/file.txt")
        write(self.home / "keep/file.txt")
        self.assertIn("Google Drive", guard.check(str(self.home / "gd/file.txt")))
        self.assertIn("preferences", guard.check(str(self.home / "keep/file.txt")))

    def test_a_duplicate_is_deleted_only_while_both_copies_still_match(self):
        keep = write(self.home / "Documents/a.pdf", b"same" * 100)
        copy = write(self.home / "Downloads/a.pdf", b"same" * 100)
        changed = write(self.home / "Downloads/b.pdf", b"same" * 100)
        digest = fsutil.hash_file(keep)
        f1 = Finding(category="duplicates", title="a", action="delete", level="aggressive", paths=[copy], keep=keep,
                     digest=digest, auto=True)
        f2 = Finding(category="duplicates", title="b", action="delete", level="aggressive", paths=[changed], keep=keep,
                     digest=digest, auto=True)
        write(changed, b"edited after the scan")
        manifest = self.home / "out/manifest.jsonl"
        results = execute([f1, f2], self.guard, manifest)
        self.assertFalse(os.path.exists(copy))
        self.assertTrue(os.path.exists(changed))
        self.assertTrue(os.path.exists(keep))
        problems = {r["title"]: r["problems"] for r in results}
        self.assertIn("changed", problems["b"][0])
        lines = [json.loads(line) for line in manifest.read_text().splitlines()]
        self.assertTrue(any(line.get("path") == copy and line["action"] == "delete" for line in lines))


    def test_excluded_and_denied_paths_inside_a_folder_being_emptied_stay(self):
        write(self.home / "tmp/repo/deep/work.txt")
        write(self.home / "tmp/pref/a.txt")
        write(self.home / "tmp/junk/a.txt")
        self.guard.exclude.append(str(self.home / "tmp/pref"))
        f = self.finding(paths=[str(self.home / "tmp")])
        result = execute([f], self.guard, self.home / "out/manifest.jsonl",
                         exclude_paths=[str(self.home / "tmp/repo/deep")])[0]
        self.assertEqual(sorted(os.listdir(self.home / "tmp")), ["pref", "repo"])
        self.assertEqual(len(result["problems"]), 2)

    def test_the_scan_promises_only_what_emptying_a_temp_folder_deletes(self):
        write(self.home / "tmp/idle/a.bin", b"x" * 8000, age_days=9)
        write(self.home / "tmp/busy/old.bin", b"x" * 8000, age_days=9)
        write(self.home / "tmp/busy/new.bin", b"x")
        for name in ("idle", "busy"):  # old folder, but listed just now, as the scan does
            old = time.time() - 9 * DAY
            os.utime(self.home / "tmp" / name, (time.time(), old))
        promised = fsutil.disposable_size(str(self.home / "tmp"), 2)
        freed, _, _ = fsutil.empty_folder(str(self.home / "tmp"), 2)
        self.assertEqual(promised, freed)
        self.assertGreaterEqual(freed, 8000)
        self.assertEqual(os.listdir(self.home / "tmp"), ["busy"])

    def test_a_command_that_removes_its_own_folder_still_reports_the_space_it_freed(self):
        gone = os.path.dirname(write(self.home / "old/data.bin"))
        f = self.finding(action="command", command=["tool"], paths=[gone])
        measured = []

        def usage(path):
            measured.append(os.path.isdir(path))
            return {"total": 10, "used": 0, "free": 5 if len(measured) == 1 else 9}

        def run(*_, **__):
            fsutil.remove(gone)
            return subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(fsutil, "disk_usage", side_effect=usage), mock.patch("cleanup.clean.subprocess.run", run):
            result = execute([f], self.guard, self.home / "out/manifest.jsonl")[0]
        self.assertEqual((measured, result["freed"]), ([True, True], 4))


class HardlinkTests(unittest.TestCase):
    """uv, pnpm, and Bun link the files of their cache into every environment: deleting the cache keeps the data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.cache = self.home / "uv/cache"
        shared = write(self.cache / "archive/torch.bin", b"t" * 80000)
        write(self.cache / "wheels/only-here.bin", b"w" * 20000)
        inside = write(self.cache / "archive/twice.bin", b"i" * 40000)
        os.link(inside, self.cache / "archive/twice-again.bin")
        (self.home / "project/.venv").mkdir(parents=True)
        os.link(shared, self.home / "project/.venv/torch.bin")

    def test_the_scan_leaves_out_files_an_environment_still_uses(self):
        class Uv(FakePlatform):
            def targets(self, ctx):
                return [Target("caches", "uv cache", (str(Path(self.home) / "uv/cache"),))]
        found = scanners.scan_targets(Uv(self.home), context(self.home))[0]
        self.assertGreaterEqual(found.size, 60000)
        self.assertLess(found.size, 80000)
        self.assertIn("environments", found.reason)
        self.assertGreaterEqual(found.details["linked"], 80000)

    def test_a_virtual_environment_is_sized_without_the_files_the_cache_also_holds(self):
        venv = self.home / "project/.venv"
        write(venv / "pyvenv.cfg", b"uv = 0.9")
        write(venv / "own.bin", b"o" * 70000)
        findings, _ = scanners.scan_data(FakePlatform(self.home), context(self.home))
        found = next(f for f in findings if f.title == ".venv in project")
        self.assertGreaterEqual(found.size, 70000)
        self.assertLess(found.size, 80000)

    def test_the_cleaner_reports_only_what_came_back(self):
        freed, _, errors = fsutil.empty_folder(str(self.cache))
        self.assertEqual(errors, [])
        self.assertGreaterEqual(freed, 60000)
        self.assertLess(freed, 80000)
        self.assertEqual((self.home / "project/.venv/torch.bin").stat().st_size, 80000)


class ProgramTests(unittest.TestCase):
    def test_a_program_without_a_last_use_date_is_never_called_unused(self):
        ctx = context(Path(tempfile.gettempdir()))
        self.assertIsNone(unused_program(ctx, "FL Studio", 2 * 1024 ** 3, None, "", "uninstall.exe"))
        self.assertEqual(ctx.unknown_programs, [("FL Studio", 2 * 1024 ** 3)])

    def test_only_a_real_old_date_lists_a_program(self):
        ctx = context(Path(tempfile.gettempdir()))
        now = time.time()
        old = unused_program(ctx, "Old Game", 10 ** 9, now - 400 * DAY, "Windows Prefetch", "u.exe", now=now)
        recent = unused_program(ctx, "Daily App", 10 ** 9, now - 3 * DAY, "Windows Prefetch", "u.exe", now=now)
        empty = unused_program(ctx, "Stub", 0, now - 400 * DAY, "Windows Prefetch", "u.exe", now=now)
        self.assertEqual((old.level, old.details["idle_days"], old.auto), ("aggressive", 400, False))
        self.assertIsNone(recent)
        self.assertIsNone(empty)

    def test_runtimes_updates_drivers_and_sync_clients_are_not_programs(self):
        for name in ("Microsoft Windows Desktop Runtime 10.0.2 (x64)", "Update for x64-based Windows Systems (KB5001716)",
                     "NVIDIA Software do sistema PhysX 9.23.1019", "Google Drive", "Gerenciador de Senhas do Google",
                     "Microsoft Visual Basic/C++ Runtime (x86)", "Riot Vanguard", "Microsoft GameInput", "vs_CoreEditorFonts"):
            self.assertTrue(SKIP_PROGRAMS.search(name), name)
        for name in ("FL Studio 2025", "League of Legends", "Docker Desktop", "REAPER (x64)", "Cities: Skylines"):
            self.assertFalse(SKIP_PROGRAMS.search(name), name)

    def test_userassist_value_gives_the_exe_and_its_last_run(self):
        import codecs
        name = codecs.encode("{6D809377-6AF0-444B-8957-A3773F02200E}\\Image-Line\\FL Studio 2025\\FL64.exe", "rot13")
        when = 1_760_000_000
        filetime = int((when + 11644473600) * 1e7)
        data = bytes(60) + filetime.to_bytes(8, "little") + bytes(4)
        exe, seen = parse_userassist(name, data)
        self.assertEqual(exe, "FL64.EXE")
        self.assertAlmostEqual(seen, when, delta=1)
        self.assertEqual(parse_userassist(codecs.encode("Microsoft.Windows.Explorer", "rot13"), data), (None, None))


class DockerTests(unittest.TestCase):
    def test_dangling_images_a_container_uses_are_not_counted(self):
        from unittest import mock
        from platforms import linux

        def fake(argv, timeout=60, shell=False):
            if argv[1] == "images":
                return "sha256:aaa 1.2GB\nsha256:bbb 300MB\n"
            if argv[1] == "ps":
                return "c1\nc2\n"
            if argv[1] == "inspect":
                return "sha256:aaa\nsha256:ccc\n"
            return None

        with mock.patch.object(linux.fsutil, "run", side_effect=fake):
            size, estimate, _ = linux.DockerProbe("docker").dangling_unused()
        self.assertEqual(size, 300 * 1024 ** 2)
        self.assertTrue(estimate)


class UninstallTests(unittest.TestCase):
    def programs(self, *names):
        return [Finding(category="programs", title=n, action="uninstall", level="safe", command=["x"]) for n in names]

    def test_names_match_one_program_ignoring_case_accents_and_versions(self):
        import disk_cleanup
        progs = self.programs("Immersed Agent", "Gunfire Reborn", "SideQuest 0.10.42", "Insomnia", "Touché")
        chosen, problems = disk_cleanup.match_programs(progs, ["immersed agent", "SIDEQUEST", "touche", "gunfire"])
        self.assertEqual([p.title for p in chosen], ["Immersed Agent", "SideQuest 0.10.42", "Touché", "Gunfire Reborn"])
        self.assertEqual(problems, [])

    def test_an_ambiguous_or_missing_name_is_reported_not_guessed(self):
        import disk_cleanup
        progs = self.programs("FL Studio 2025", "FL Studio 2026", "Insomnia")
        chosen, problems = disk_cleanup.match_programs(progs, ["fl studio", "insomnai"])
        self.assertEqual(chosen, [])
        self.assertIn("several", problems[0][1])
        self.assertIn("Insomnia", problems[1][1])

    def test_all_programs_mode_lists_programs_with_no_date_and_system_parts(self):
        ctx = context(Path(tempfile.gettempdir()))
        ctx.all_programs = True
        found = unused_program(ctx, "Immersed Agent", 10 ** 8, None, "", "u.exe", details={"system_part": True})
        self.assertEqual(found.title, "Immersed Agent")
        self.assertEqual(ctx.unknown_programs, [])

    def test_windows_uninstallers_start_through_shell_execute_for_uac(self):
        self.assertEqual(uac_launch('MsiExec.exe /X{ABC}'), 'start "" /wait MsiExec.exe /X{ABC}')


class LinuxProbeTests(unittest.TestCase):
    def test_kernels_come_from_the_apt_dry_run_not_from_every_modules_folder(self):
        from unittest import mock
        from platforms import linux

        def fake(argv, timeout=60, shell=False):
            if argv[:2] == ["apt-get", "-s"]:
                return "Reading package lists...\nPurg linux-image-6.8.0-40-generic [6.8.0-40.40]\nPurg linux-modules-6.8.0-40-generic\n"
            if argv[0] == "dpkg-query":
                return "14000\tlinux-image-6.8.0-40-generic\n120000\tlinux-modules-6.8.0-40-generic\n"
            return None

        with mock.patch.object(linux.fsutil, "run", side_effect=fake), \
                mock.patch.object(linux.fsutil, "run_exists", return_value=True):
            size, estimate, details = linux.old_kernels(None)
        self.assertEqual(size, 134000 * 1024)
        self.assertFalse(estimate)
        self.assertEqual(len(details["packages"]), 2)
        with mock.patch.object(linux.fsutil, "run", return_value="Reading package lists...\n0 upgraded, 0 to remove\n"), \
                mock.patch.object(linux.fsutil, "run_exists", return_value=True):
            self.assertIsNone(linux.old_kernels(None))

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs a non-root POSIX user")
    def test_a_root_only_folder_is_reported_with_an_unknown_size(self):
        from platforms.base import Target
        with tempfile.TemporaryDirectory() as home:
            locked = Path(home) / "cache"
            write(locked / "a.snap", b"x" * 4096)
            os.chmod(locked, 0)
            try:
                platform = FakePlatform(home)
                platform.targets = lambda ctx: [Target("system", "snapd download cache", (str(locked),), admin=True)]
                [finding] = scanners.scan_targets(platform, context(Path(home)))
            finally:
                os.chmod(locked, 0o755)
        self.assertTrue(finding.estimate)
        self.assertEqual(finding.size, 0)
        self.assertIn("Only root", finding.reason)


class ElevateTests(unittest.TestCase):
    env = {"HOME": "/home/u", "GTI_HOME": "/home/u/.gti"}

    def test_linux_uses_pkexec_and_passes_the_environment_through_env(self):
        command = elevate.build("pkexec", "/usr/bin/python3", "/s/disk_cleanup.py", ["clean", "--ids", "a"], self.env, "p")
        self.assertEqual(command[:4], ["pkexec", "env", "HOME=/home/u", "GTI_HOME=/home/u/.gti"])
        self.assertEqual(command[4:], ["/usr/bin/python3", "/s/disk_cleanup.py", "clean", "--ids", "a"])

    def test_macos_uses_the_administrator_prompt_and_quotes_paths(self):
        [_, _, script] = elevate.build("osascript", "/usr/bin/python3", "/Users/u/My Skills/disk_cleanup.py",
                                       ["clean"], self.env, 'Disk "Cleanup"')
        self.assertTrue(script.startswith("do shell script "))
        self.assertIn("with administrator privileges", script)
        self.assertIn("'/Users/u/My Skills/disk_cleanup.py'", script)
        self.assertIn('with prompt "Disk \\"Cleanup\\""', script)

    def test_windows_uses_uac_and_waits_for_the_exit_code(self):
        command = elevate.build("uac", r"C:\Python\python.exe", r"C:\s\disk_cleanup.py", ["clean", "--ids", "a b"],
                                self.env, "p")
        self.assertEqual(command[0], "powershell")
        self.assertIn("-Verb RunAs -Wait -PassThru", command[-1])
        self.assertIn("exit $p.ExitCode", command[-1])
        self.assertIn("'\"a b\"'", command[-1])

    def test_a_cancelled_dialog_is_explained(self):
        self.assertIn("closed", elevate.explain("pkexec", 126, ""))
        self.assertIn("agent", elevate.explain("pkexec", 127, ""))
        self.assertIn("cancelled", elevate.explain("osascript", 1, "execution error: User canceled. (-128)"))
        self.assertIn("UAC", elevate.explain("uac", 1, "The operation was canceled by the user."))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
    def test_no_dialog_without_a_graphical_session(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": ""}):
            kind, reason = elevate.method()
        self.assertIsNone(kind)
        self.assertIn("graphical session", reason)

    def test_with_elevate_admin_items_are_chosen_instead_of_pending(self):
        journal = Finding(category="logs", title="journal", action="command", level="aggressive", admin=True, auto=True,
                          command=["journalctl", "--vacuum-size=200M"])
        self.assertEqual(choose([journal], "aggressive", categories=["logs"], run_commands=True)[0], [])
        self.assertEqual(choose([journal], "aggressive", categories=["logs"], run_commands=True, elevated=True)[0], [journal])


class HuggingFaceTests(unittest.TestCase):
    HASH_A, HASH_B = "a" * 64, "b" * 64

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(os.path.realpath(self.tmp.name))
        self.root = self.home / ".cache/huggingface"
        self.hub = self.root / "hub"
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("HF_", "HUGGINGFACE_", "XDG_CACHE"))}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(patcher.stop)
        write(self.root / "token", b"hf_secret")
        write(self.root / "stored_tokens", b"hf_secret")

    def repo(self, name, blob=None, revision="r1", ref="main", store=None):
        folder = self.hub / f"models--org--{name}"
        if blob:
            write(folder / "blobs/etag", blob)
        if ref:
            write(folder / "refs" / ref, revision.encode())
        if store:
            (folder / "blobs").mkdir(parents=True, exist_ok=True)
            try:
                os.symlink(Path("../../blobs") / store[:2] / store, folder / "blobs" / f"link-{store[:2]}")
            except OSError:
                self.skipTest("symlinks are not allowed for this user")
        return folder

    def store(self, digest, data):
        write(self.hub / "blobs/.huggingface-shared-blobs", b"1\n")
        write(self.hub / "blobs" / digest[:2] / digest, data)

    def find(self, hf="hf"):
        ctx = context(self.home)
        ctx.home = self.home
        with mock.patch.object(huggingface, "hf_command", return_value=hf):
            return {f.title: f for f in huggingface.findings(ctx)}

    def test_the_login_token_is_never_deleted_or_emptied_with_its_folder(self):
        write(self.root / "xet/chunk", b"x" * 5000)
        drive = Drive(id="T", mountpoints=[str(self.home)], system=True)
        guard = Guard(FakePlatform(self.home), [drive], ["T"])
        self.assertIsNotNone(guard.check(str(self.root / "token")))
        self.assertIn("protected", guard.check(str(self.root), contents=True))
        self.assertIsNone(guard.check(str(self.root / "xet"), contents=True))
        for f in self.find().values():
            self.assertNotIn(str(self.root), f.paths)

    def test_no_platform_empties_the_whole_cache(self):
        for name in ("windows", "linux", "macos"):
            text = (SCRIPTS / "platforms" / f"{name}.py").read_text(encoding="utf-8")
            self.assertNotIn("huggingface", text)

    def test_a_model_counts_only_the_shared_files_no_other_model_uses(self):
        self.store(self.HASH_A, b"a" * 50000)
        self.store(self.HASH_B, b"b" * 70000)
        self.repo("one", b"o" * 100, store=self.HASH_A)
        self.repo("two", b"t" * 100, store=self.HASH_A)
        self.repo("two", store=self.HASH_B)
        found = self.find()
        one, two = found["Hugging Face model org/one"], found["Hugging Face model org/two"]
        self.assertLess(one.size, 50000)
        self.assertGreaterEqual(two.size, 70000)
        self.assertLess(two.size, 120000)
        self.assertEqual((one.level, one.action), ("yolo", "command"))
        self.assertEqual(one.command[:4], ["hf", "cache", "rm", "model/org/one"])

    def test_without_hf_a_model_with_shared_files_is_only_reported(self):
        self.store(self.HASH_A, b"a" * 50000)
        self.repo("linked", b"o" * 100, store=self.HASH_A)
        self.repo("plain", b"p" * 9000)
        found = self.find(hf=None)
        self.assertEqual(found["Hugging Face model org/linked"].action, "report")
        self.assertEqual(found["Hugging Face model org/plain"].action, "delete")

    def test_only_old_unfinished_downloads_are_deleted(self):
        folder = self.repo("half", b"o" * 100)
        old = write(folder / "blobs/x.1.incomplete", b"i" * 9000, age_days=5)
        write(folder / "blobs/y.2.incomplete", b"i" * 9000)
        f = self.find()["Unfinished Hugging Face downloads (1)"]
        self.assertEqual((f.paths, f.level, f.action), ([old], "safe", "delete"))

    def test_old_revisions_and_unlinked_shared_files_are_pruned_but_never_automatically(self):
        self.store(self.HASH_A, b"a" * 50000)
        folder = self.repo("multi", b"o" * 100, revision="new")
        write(folder / "snapshots/new/model.bin", b"n" * 4000)
        write(folder / "snapshots/old/model.bin", b"p" * 6000)
        f = self.find()["Old Hugging Face revisions and files no model uses"]
        self.assertFalse(f.auto)
        self.assertGreaterEqual(f.size, 56000)
        self.assertIn("org/multi (1)", f.reason)

    def test_the_cache_follows_its_environment_variables(self):
        with mock.patch.dict(os.environ, {"HF_HOME": str(self.home / "models")}):
            self.assertEqual(huggingface.hub_dir(self.home), self.home / "models/hub")
            self.assertIn(str(self.home / "models/token"), huggingface.secret_paths(self.home))
        with mock.patch.dict(os.environ, {"HF_HUB_CACHE": str(self.home / "h")}):
            self.assertEqual(huggingface.hub_dir(self.home), self.home / "h")


class VirtualDiskTests(unittest.TestCase):
    GB = 1024 ** 3

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def find(self, distros, size, used=None):
        df = f"Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sde 999 {(used or 0) // 1024} 1 5% /mnt/x\n"

        def fake(argv, timeout=60, shell=False):
            if "--running" in argv:
                return "docker-desktop\0\nUbuntu\n" if used is not None else ""
            return df
        with mock.patch.object(windows_disks, "size_on_disk", return_value=size), \
                mock.patch.object(windows_disks.fsutil, "run", side_effect=fake):
            return windows_disks.virtual_disk_findings(context(self.home), self.home / "local", self.home / "roaming",
                                                       self.home / "pd", distros)

    def test_docker_data_shows_how_much_comes_back_and_how(self):
        main = self.home / "local/Docker/wsl/main"
        write(main / "ext4.vhdx")
        disk = write(self.home / "local/Docker/wsl/disk/docker_data.vhdx")
        found = self.find([("docker-desktop", "\\\\?\\" + str(main), "ext4.vhdx")], 70 * self.GB, 46 * self.GB)
        data = next(f for f in found if "docker_data" in f.title)
        self.assertEqual((data.paths, data.size), ([disk], 24 * self.GB))
        self.assertTrue(data.manual)
        self.assertIn("compact vdisk", data.command)
        self.assertIn("fstrim /mnt/docker-desktop-disk", data.command)
        self.assertNotIn("sparse", data.command)

    def test_docker_disk_moved_to_another_folder_is_found_through_its_distribution(self):
        write(self.home / "elsewhere/DockerDesktopWSL/main/ext4.vhdx")
        disk = write(self.home / "elsewhere/DockerDesktopWSL/disk/docker_data.vhdx")
        found = self.find([("docker-desktop", str(self.home / "elsewhere/DockerDesktopWSL/main"), "")], 20 * self.GB)
        self.assertIn(disk, [f.paths[0] for f in found])

    def test_a_stopped_distribution_is_never_started_and_an_unregistered_disk_is_called_a_leftover(self):
        write(self.home / "local/wsl/a/ext4.vhdx")
        write(self.home / "local/Docker/wsl/data/ext4.vhdx")
        found = self.find([("Debian", str(self.home / "local/wsl/a"), "ext4.vhdx")], 20 * self.GB, 5 * self.GB)
        by_path = {f.paths[0]: f for f in found}
        self.assertEqual(by_path[str(self.home / "local/wsl/a/ext4.vhdx")].size, 0)
        self.assertIn("No registered", by_path[str(self.home / "local/Docker/wsl/data/ext4.vhdx")].reason)

    def test_small_disks_are_not_listed(self):
        write(self.home / "local/Docker/wsl/disk/docker_data.vhdx")
        self.assertEqual(self.find([], 2 * self.GB), [])


class ArchiveTests(unittest.TestCase):
    TEXT = b"the same line of a log file, again and again\n" * 40000   # 1.8 MB, compresses well

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def old(self, path, data=None):
        return write(self.home / path, self.TEXT if data is None else data, age_days=400)

    def find(self, **prefs):
        ctx = context(self.home, min_archive_mb=1, **prefs)
        ctx.categories = {"archive"}
        ctx.drives[0].free = 1024 ** 4
        self.ctx = ctx
        # Files written by a test were created today, so their real arrival time would never look old.
        with mock.patch.object(fsutil, "arrived", side_effect=lambda st: st.st_mtime), \
                mock.patch.object(scanners, "walk_data", side_effect=self.walk):
            findings, _ = scanners.scan_data(FakePlatform(self.home), ctx)
        return {os.path.relpath(f.paths[0], self.home).replace(os.sep, "/"): f for f in findings if f.category == "archive"}

    @staticmethod
    def walk(platform, ctx, roots):
        walker, result = scanners.Walker(platform, ctx), scanners.WalkResult()
        result.merge(walker.walk_many([(r, r, None, True, None, True) for r in roots]))
        return result

    def test_cold_folders_are_offered_whole_and_active_or_program_folders_are_not(self):
        self.old("Documents/reports/2019/a.log")
        self.old("Documents/reports/2020/b.log")
        self.old("work/active/data/dump.sql")
        write(self.home / "work/active/package.json", b"{}")
        self.old("tools/app/app.exe")
        self.old("tools/app/data/pack.txt")
        self.old(".ssh/huge.log")
        self.old("unity/Assets/textures/a.txt")
        write(self.home / "unity/ProjectSettings/p.asset")
        self.old("server/world/dump.txt")
        write(self.home / "server/server.jar")
        found = self.find()
        self.assertEqual(list(found), ["Documents/reports"])
        f = found["Documents/reports"]
        self.assertTrue(f.manual and not f.auto)
        self.assertLess(f.details["packed_size"], f.details["original_size"] / 2)

    def test_a_folder_that_arrived_today_is_not_old(self):
        self.old("Documents/copied/a.log")
        ctx = context(self.home, min_archive_mb=1)
        findings, _ = scanners.scan_data(FakePlatform(self.home), ctx)
        self.assertEqual([f for f in findings if f.category == "archive"], [])

    def test_content_already_compressed_is_only_worth_moving(self):
        from cleanup import archive
        noise = random.Random(1).randbytes(3 * 1024 * 1024)
        self.old("Videos/trip/a.mp4", noise)
        with mock.patch.object(archive, "MOVE_MIN", 1024):
            f = self.find()["Videos/trip"]
        self.assertEqual(f.details["kind"], "move")
        self.assertIsNone(f.command)
        self.assertIn("connect an external drive", f.reason)

    def test_an_archive_finding_is_never_run_by_the_cleaner(self):
        self.old("Documents/reports/a.log")
        f = self.find()["Documents/reports"]
        chosen, skipped = choose([f], "yolo", ids=[f.id], run_commands=True, allow_system=True)
        self.assertEqual(chosen, [])
        self.assertIn("manual", skipped[0][1])

    def test_every_archiver_on_this_machine_makes_a_valid_archive_without_node_modules(self):
        tools = archivers.find()
        if not tools:
            self.skipTest("no archiver on this machine")
        source = self.home / "my project's data"
        write(source / "src/build/kept.txt", b"kept" * 100)
        write(source / "node_modules/x/dropped.txt", b"dropped" * 100)
        write(source / "app/node_modules/y/dropped.txt", b"dropped" * 100)
        for tool in tools:
            with self.subTest(tool.name):
                archive = str(self.home / "out dir" / f"copy{tool.kind}{tool.ext}")
                line = archivers.command_line(os.path.dirname(archive), *tool.commands(str(source), archive))
                shell = ["powershell", "-NoProfile", "-Command", line + "; exit $LASTEXITCODE"] if os.name == "nt" \
                    else ["sh", "-c", line]
                done = subprocess.run(shell, capture_output=True, text=True, errors="replace")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                listing = [tool.exe, "-tf", archive] if tool.kind == "tar" else [tool.exe, "l", archive]
                names = subprocess.run(listing, capture_output=True, text=True, errors="replace").stdout
                self.assertIn("kept.txt", names)
                self.assertNotIn("dropped.txt", names)
                self.assertTrue((source / "node_modules/x/dropped.txt").exists())


class PrefsTests(unittest.TestCase):
    def test_set_shows_old_and_new_value_and_unset_restores_the_default(self):
        import disk_cleanup
        with tempfile.TemporaryDirectory() as home:
            os.environ["GTI_HOME"] = home
            try:
                buffer = io.StringIO()
                with redirect_stdout(buffer):
                    disk_cleanup.main(["prefs", "set", "level", "agressivo"])
                    disk_cleanup.main(["prefs", "unset", "level"])
                text = buffer.getvalue()
                self.assertIn('level: "safe" -> "aggressive"', text)
                self.assertIn('level: "aggressive" -> "safe"', text)
            finally:
                del os.environ["GTI_HOME"]


if __name__ == "__main__":
    unittest.main()
