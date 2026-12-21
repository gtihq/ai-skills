"""The Hugging Face cache, model by model. It also holds the login token, so it is never emptied as a whole.

hub/<type>s--<org>--<name>/ keeps blobs, snapshots (links to the blobs), and refs. Since huggingface_hub 2, large files
live once in hub/blobs/<xx>/<hash> and each repository links to them, so deleting a repository folder by hand frees
almost nothing: only `hf cache rm` also removes the shared files nobody else uses.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import time
from pathlib import Path

from cleanup import fsutil
from cleanup.model import COMMAND, DELETE, DELETE_CONTENTS, REPORT, Finding

MB = 1024 * 1024
REPO_DIR = re.compile(r"^([a-z]+)s--(.+)$")
SECRETS = ("token", "stored_tokens")
AGAIN = "Downloaded again from the Hub on next use, if the repository still exists and your account can read it."


def hf_home(home):
    if os.environ.get("HF_HOME"):
        return Path(os.path.expandvars(os.path.expanduser(os.environ["HF_HOME"])))
    return Path(os.environ.get("XDG_CACHE_HOME") or Path(home) / ".cache") / "huggingface"


def hub_dir(home):
    value = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    return Path(os.path.expandvars(os.path.expanduser(value))) if value else hf_home(home) / "hub"


def secret_paths(home):
    """The login tokens: never deleted, and no folder that holds them is ever emptied."""
    paths = [hf_home(home) / name for name in SECRETS]
    if os.environ.get("HF_TOKEN_PATH"):
        token = Path(os.path.expandvars(os.path.expanduser(os.environ["HF_TOKEN_PATH"])))
        paths += [token, token.parent / "stored_tokens"]
    return [str(p) for p in paths]


def hf_command():
    """The `hf` executable when it has `cache rm` and `cache prune` (huggingface_hub 1.0 or newer), else None."""
    exe = shutil.which("hf")
    if not exe:
        return None
    os.environ.setdefault("HF_HUB_DISABLE_UPDATE_CHECK", "1")  # the scan and the cleanup stay offline
    return exe if fsutil.run([exe, "cache", "rm", "--help"], timeout=60) else None


def entries(folder):
    try:
        return list(os.scandir(folder))
    except OSError:
        return []


def link_target(path):
    """The file a link points at, normalized, or None when it is not a link or its target is gone."""
    st = fsutil.lstat(path)
    if st is None or not stat.S_ISLNK(st.st_mode) or not os.path.isfile(path):
        return None
    return fsutil.norm(os.path.realpath(path))


def size_of(path):
    st = fsutil.lstat(path)
    return fsutil.allocated(st) if st else 0


class Repo:
    def __init__(self, folder, kind, name):
        self.folder, self.kind, self.name = folder, kind, name
        self.shared = set()        # shared store files its blobs link to
        self.incomplete = []       # (path, size, mtime) of unfinished downloads
        self.downloaded = 0.0      # newest blob: when the repository was last downloaded or updated
        for entry in entries(os.path.join(folder, "blobs")):
            st = fsutil.lstat(entry.path)
            if st is None:
                continue
            if entry.name.endswith(".incomplete"):
                self.incomplete.append((entry.path, fsutil.allocated(st), st.st_mtime))
                continue
            self.downloaded = max(self.downloaded, st.st_mtime)
            target = link_target(entry.path)
            if target:
                self.shared.add(target)
        self.own = fsutil.tree(folder).size  # links are skipped, so this is only what lives in the folder

    def detached(self):
        """(revisions no ref names, bytes only they use inside this repository)."""
        named = set()
        for folder, _, files in os.walk(os.path.join(self.folder, "refs")):
            for file in files:
                try:
                    named.add(Path(folder, file).read_text(encoding="utf-8").strip())
                except (OSError, UnicodeDecodeError):
                    continue
        used, loose, revisions = set(), {}, []
        for revision in entries(os.path.join(self.folder, "snapshots")):
            if revision.name not in named:
                revisions.append(revision.name)
            for folder, _, files in os.walk(revision.path):
                for file in files:
                    path = os.path.join(folder, file)
                    blob = link_target(path) or fsutil.norm(path)
                    if revision.name in named:
                        used.add(blob)
                    else:
                        loose[blob] = size_of(blob)
        return revisions, {blob: size for blob, size in loose.items() if blob not in used}


def read_hub(hub):
    repos = []
    for entry in entries(hub):
        match = REPO_DIR.match(entry.name)
        if match and entry.is_dir(follow_symlinks=False):
            repos.append(Repo(entry.path, match.group(1), match.group(2).replace("--", "/")))
    return repos


def shared_store(hub):
    """{normalized path: size} of the shared files. Empty unless the marker says the folder is that store."""
    store = os.path.join(hub, "blobs")
    if not os.path.isfile(os.path.join(store, ".huggingface-shared-blobs")):
        return {}
    return {fsutil.norm(f.path): size_of(f.path) for prefix in entries(store) if prefix.is_dir(follow_symlinks=False)
            for f in entries(prefix.path) if re.fullmatch(r"[0-9a-f]{64}", f.name)}


def findings(ctx):
    home, hub = hf_home(ctx.home), str(hub_dir(ctx.home))
    found = folder_findings(home, ctx)
    if not os.path.isdir(hub) or not ctx.on_selected(hub):
        return found
    repos, store = read_hub(hub), shared_store(hub)
    if not repos:
        return found
    hf = hf_command()
    if not hf:
        ctx.note("The hf command (huggingface_hub 1.0 or newer) is not installed, so Hugging Face models that share files "
                 "and old revisions are only reported. `pip install -U huggingface_hub` adds it.")
    found += incomplete_findings(repos, ctx)
    found += prune_findings(repos, store, hub, hf, ctx)
    found += repo_findings(repos, store, hub, hf, ctx)
    return found


def drive_id(path, ctx):
    return getattr(ctx.drive_of(str(path)), "id", None)


def folder_findings(home, ctx):
    rows = (
        ("xet", "safe", "Hugging Face transfer cache (xet)", "Pieces of files already downloaded, kept to speed up the "
         "next download.", "", "Rebuilt by the next download."),
        ("datasets", "yolo", "Hugging Face processed datasets", "Arrow files the datasets library builds from the "
         "original data, including the result of map and filter steps.",
         "Processing runs again, which can take hours; a dataset built from local files needs those files.",
         "load_dataset builds it again."),
        ("assets", "yolo", "Hugging Face library assets", "Files other libraries keep in the Hugging Face cache.",
         "The library that wrote them downloads them again.", "Downloaded again on next use."),
    )
    found = []
    for name, level, title, reason, risk, restore in rows:
        path = str(home / name)
        if not os.path.isdir(path) or not ctx.on_selected(path):
            continue
        size = fsutil.fast_size(path)
        if size >= ctx.pref("min_finding_mb") * MB:
            found.append(Finding(category="caches", title=title, action=DELETE_CONTENTS, level=level, auto=True, size=size,
                                 paths=[path], reason=reason, risk=risk, restore=restore, drive=drive_id(path, ctx)))
    return found


def incomplete_findings(repos, ctx):
    cutoff = time.time() - ctx.pref("temp_age_days") * fsutil.DAY
    old = [(path, size) for repo in repos for path, size, mtime in repo.incomplete if mtime < cutoff]
    size = sum(s for _, s in old)
    if not old or size < ctx.pref("min_finding_mb") * MB:
        return []
    return [Finding(
        category="caches", title=f"Unfinished Hugging Face downloads ({len(old)})", action=DELETE, level="safe", auto=True,
        size=size, paths=[path for path, _ in old],
        reason=f"Downloads that stopped over {ctx.pref('temp_age_days')} days ago; no model uses these pieces.",
        restore="The next download starts that file again.", drive=drive_id(old[0][0], ctx))]


def prune_findings(repos, store, hub, hf, ctx):
    """Revisions no branch or tag names, and shared files no repository links to: what `hf cache prune` removes."""
    linked = set().union(*(repo.shared for repo in repos))
    loose = {path: size for path, size in store.items() if path not in linked}
    names = []
    for repo in repos:
        revisions, blobs = repo.detached()
        if revisions:
            names.append(f"{repo.name} ({len(revisions)})")
            loose.update(blobs)
    size = sum(loose.values())
    if not loose or size < ctx.pref("min_finding_mb") * MB:
        return []
    return [Finding(
        category="caches", title="Old Hugging Face revisions and files no model uses", level="aggressive",
        action=COMMAND if hf else REPORT, size=size, estimate=True, paths=[hub],
        command=[hf, "cache", "prune", "--cache-dir", hub, "-y"] if hf else None,
        reason="An updated model keeps its old files too." + (f" Old revisions: {', '.join(names[:8])}." if names else ""),
        risk="Code that pins a revision by its commit hash downloads it again. It also drops unfinished downloads, so "
             "never run it while a model is downloading.", restore=AGAIN, drive=drive_id(hub, ctx))]


def repo_findings(repos, store, hub, hf, ctx):
    found = []
    for repo in repos:
        others = set().union(*(r.shared for r in repos if r is not repo))
        size = repo.own - sum(s for _, s, _ in repo.incomplete) + sum(store.get(p, 0) for p in repo.shared - others)
        if size < ctx.pref("min_finding_mb") * MB:
            continue
        # Without hf, a folder that links to shared files cannot be deleted by hand: the big files would stay behind.
        action = COMMAND if hf else REPORT if repo.shared else DELETE
        days = int((time.time() - repo.downloaded) / fsutil.DAY) if repo.downloaded else None
        found.append(Finding(
            category="caches", title=f"Hugging Face {repo.kind} {repo.name}", action=action, level="yolo", auto=True,
            size=size, paths=[repo.folder],
            command=[hf, "cache", "rm", f"{repo.kind}/{repo.name}", "--cache-dir", hub, "-y"] if hf else None,
            reason=(f"Downloaded {days} days ago. " if days is not None else "") + "The last use is not recorded reliably: "
                   "ask the user which models they still run.",
            risk="Programs that use it offline fail until it is downloaded again; a repository that was removed or made "
                 "private cannot be downloaded again.",
            restore=AGAIN, drive=drive_id(repo.folder, ctx), details={"repo": repo.name, "downloaded_days": days}))
    return found
