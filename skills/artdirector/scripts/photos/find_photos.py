#!/usr/bin/env python3
"""Search free image banks for photos, illustrations, and icons, and download them with credits.

Usage:
    python find_photos.py "smiling woman guitar"
    python find_photos.py "city at night" --aspect tall --limit 12 --download ./photos
    python find_photos.py "fireworks" --type illustration
    python find_photos.py "party popper" --type icon
    python find_photos.py "red sneakers" --bank pexels,pixabay
    python find_photos.py --list-banks

Prints a JSON list of candidates (bank, title, creator, license, credit, source page, image URL, size).
With --download, saves each image into the folder and writes credits.json next to them.
Banks that need a key are skipped, with a note on stderr, until their environment variable is set.
Uses only the Python standard library.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Optional, Tuple

import banks
from banks import ASPECTS, BANKS, KINDS, LICENSES, Bank, Item, Query

CACHE_SECONDS = 24 * 60 * 60


def use_utf8_console() -> None:
    """Write stdout and stderr as UTF-8, so titles with emoji do not crash a cp1252 Windows console."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)

        if reconfigure is not None and (stream.encoding or "").lower().replace("-", "") != "utf8":
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def slugify(text: str, fallback: str = "photo") -> str:
    """Turn a title into a short, safe file name stem."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

    return slug[:48].strip("-") or fallback


def extension_from_url(url: str) -> str:
    """Guess the file extension from a URL, defaulting to .jpg."""
    path = urllib.parse.urlparse(url).path.lower()

    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".zip"):
        if path.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext

    return ".jpg"


def cache_file(bank: Bank, query: Query) -> Path:
    """Return where the results of one search are kept. The name never contains the key."""
    home = Path(os.environ.get("GTI_HOME") or Path.home() / ".gti")
    digest = hashlib.sha256(json.dumps([bank.name, *query]).encode("utf-8")).hexdigest()

    return home / "artdirector" / "cache" / "photos" / (digest[:32] + ".json")


def search_bank(bank: Bank, query: Query) -> List[Item]:
    """Search one bank. Results are reused for 24 hours, as Pixabay asks and the free limits need."""
    path = cache_file(bank, query)

    if path.is_file() and time.time() - path.stat().st_mtime < CACHE_SECONDS:
        return json.loads(path.read_text(encoding="utf-8"))

    results = [item for item in bank.search(query, bank.key()) if banks.matches_aspect(item, query.aspect)][:query.limit]

    if results:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")

    return results


def describe_error(error: Exception) -> str:
    """Turn a network error into one line that says what to do."""
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 429:
            return "the free limit of this bank was reached, try again later"

        if error.code in (401, 403):
            return "access refused (HTTP %d), check the key" % error.code

    return str(error)


def search_all(selected: List[Bank], query: Query) -> Tuple[List[Item], int]:
    """Search the banks in parallel. Returns the results in bank order and how many banks failed."""
    def run(bank: Bank) -> Tuple[List[Item], Optional[str]]:
        try:
            return search_bank(bank, query), None
        except Exception as error:  # network errors differ per platform
            return [], describe_error(error)

    results: List[Item] = []
    failures = 0

    with ThreadPoolExecutor(max_workers=len(BANKS)) as pool:
        for bank, (found, problem) in zip(selected, pool.map(run, selected)):
            results.extend(found)

            if problem:
                failures += 1
                sys.stderr.write("Failed %s: %s\n" % (bank.name, problem))

    return results, failures


def download(results: List[Item], folder: Path) -> List[Item]:
    """Save every result into the folder and write credits.json. Returns the credited entries."""
    folder.mkdir(parents=True, exist_ok=True)

    def save(entry: Tuple[int, Item]) -> Optional[Item]:
        index, item = entry
        bank = BANKS[item["bank"]]

        try:
            url = bank.file_url(item, bank.key()) if bank.file_url else item["url"]
            name = "%02d-%s%s" % (index, slugify(item["title"]), extension_from_url(url))
            (folder / name).write_bytes(banks.fetch(url))
        except Exception as error:  # network errors differ per platform
            sys.stderr.write("Skipped %s: %s\n" % (item.get("landing") or item["url"], describe_error(error)))
            return None

        return {"file": name, **item}

    with ThreadPoolExecutor(max_workers=4) as pool:
        credits = [item for item in pool.map(save, enumerate(results, start=1)) if item]

    (folder / "credits.json").write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding="utf-8")

    return credits


def list_banks() -> List[Item]:
    """Describe every bank and whether it can be used now, without ever showing a key."""
    return [
        {
            "bank": bank.name,
            "types": list(bank.kinds),
            "ready": bank.ready(),
            "keyVariable": bank.key_env,
            "keyPage": bank.key_page,
        }
        for bank in BANKS.values()
    ]


def split_list(value: str) -> List[str]:
    """Split a comma separated option."""
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def main(argv: Optional[List[str]] = None) -> int:
    """Run the command line. Returns 0 with results, 1 on an error, and 2 when nothing matched."""
    use_utf8_console()
    parser = argparse.ArgumentParser(description="Search free image banks for photos, illustrations, and icons")
    parser.add_argument("query", nargs="?", help="What the picture should show, in English for best results")
    parser.add_argument("--bank", default="all", help="Comma separated: %s, or all (default: all)" % ", ".join(BANKS))
    parser.add_argument("--type", dest="kind", choices=KINDS, default="photo", help="Kind of picture (default: photo)")
    parser.add_argument("--license", default="cc0,pdm", help="For wikimedia and openverse, comma separated: cc0, pdm, by, by-sa (default: cc0,pdm)")
    parser.add_argument("--limit", type=int, default=8, help="Results per bank, 1 to 50 (default: 8)")
    parser.add_argument("--aspect", choices=ASPECTS, help="Only tall, wide, or square pictures")
    parser.add_argument("--source", help="Restrict openverse to one provider, for example stocksnap or flickr")
    parser.add_argument("--download", metavar="DIR", help="Save the images and credits.json into this folder")
    parser.add_argument("--list-banks", action="store_true", help="Show every bank, its types, and whether it is ready")
    args = parser.parse_args(argv)

    if args.list_banks:
        sys.stdout.write(json.dumps(list_banks(), indent=2) + "\n")
        return 0

    if not args.query:
        sys.stderr.write("Error: say what the picture should show.\n")
        return 1

    licenses = split_list(args.license)
    names = list(BANKS) if args.bank.strip().lower() == "all" else split_list(args.bank)

    for label, values, allowed in (("license", licenses, LICENSES), ("bank", names, tuple(BANKS))):
        unknown = [item for item in values if item not in allowed]

        if unknown or not values:
            sys.stderr.write("Error: unknown %s %s. Use %s.\n" % (label, ", ".join(unknown), ", ".join(allowed)))
            return 1

    selected = []

    for bank in (BANKS[name] for name in names):
        if args.kind not in bank.kinds:
            continue

        if bank.ready():
            selected.append(bank)
        else:
            sys.stderr.write("Skipped %s: set %s to search it (key: %s). By hand: %s\n" % (bank.name, bank.key_env, bank.key_page, bank.browse_url(args.query)))

    if not selected:
        sys.stderr.write("Error: no bank available for type %s.\n" % args.kind)
        return 1

    query = Query(args.query, args.kind, max(1, min(args.limit, 50)), args.aspect, tuple(licenses), args.source)
    results, failures = search_all(selected, query)

    if failures == len(selected):
        return 1

    if args.download:
        results = download(results, Path(args.download).expanduser())

    sys.stdout.write(json.dumps(results, indent=2, ensure_ascii=False) + "\n")

    return 0 if results else 2


if __name__ == "__main__":
    sys.exit(main())
