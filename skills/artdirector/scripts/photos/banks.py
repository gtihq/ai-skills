"""Image banks searched by find_photos.py, one adapter per bank.

Every adapter turns a Query into a list of candidates with the same fields, so the caller never
needs to know which bank a picture came from. Banks that need a key read it from an environment
variable; the key is sent only to that bank's own API and is never printed or saved.
Uses only the Python standard library.
"""
from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

USER_AGENT = "gti-skills-artdirector/1.0 (+https://github.com/gtihq/ai-skills)"
LICENSES = ("cc0", "pdm", "by", "by-sa")
ASPECTS = ("tall", "wide", "square")
KINDS = ("photo", "illustration", "icon")

Item = Dict[str, Any]


class Query(NamedTuple):
    """What the user is looking for, in the terms every adapter understands."""

    text: str
    kind: str = "photo"
    limit: int = 8
    aspect: Optional[str] = None
    licenses: Tuple[str, ...] = ("cc0", "pdm")
    source: Optional[str] = None


class Bank(NamedTuple):
    """One image bank: what it offers, how to search it, and how to get the final file."""

    name: str
    kinds: Tuple[str, ...]
    search: Callable[[Query, str], List[Item]]
    key_env: Optional[str] = None
    key_page: Optional[str] = None
    browse: Optional[str] = None
    file_url: Optional[Callable[[Item, str], str]] = None

    def key(self) -> str:
        """Return the bank's key from the environment, or an empty string."""
        return os.environ.get(self.key_env, "").strip() if self.key_env else ""

    def ready(self) -> bool:
        """Tell whether the bank can be searched right now."""
        return not self.key_env or bool(self.key())

    def browse_url(self, text: str) -> Optional[str]:
        """Return the public search page for the text, for picking a picture by hand."""
        return self.browse % urllib.parse.quote(text) if self.browse else None


# region HTTP and shared helpers

def fetch(url: str, headers: Optional[Dict[str, str]] = None) -> bytes:
    """Download a URL with the tool's user agent."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})

    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read()


def fetch_json(url: str, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Download a URL and parse it as JSON."""
    return json.loads(fetch(url, headers).decode("utf-8"))


def with_params(url: str, params: Dict[str, str]) -> str:
    """Append encoded query parameters to a URL."""
    return url + "?" + urllib.parse.urlencode(params)


def plain_text(value: Optional[str]) -> str:
    """Strip the HTML that some banks put in names and titles."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def matches_aspect(item: Item, aspect: Optional[str]) -> bool:
    """Check the shape locally, for banks whose API cannot filter by it."""
    width, height = item.get("width"), item.get("height")

    if not aspect or not width or not height:
        return True

    ratio = width / height

    if aspect == "tall":
        return ratio < 0.9

    if aspect == "wide":
        return ratio > 1.1

    return 0.9 <= ratio <= 1.1


def candidate(bank: str, **fields: Any) -> Item:
    """Build one result with the fields needed to pick a picture and credit it."""
    title = plain_text(fields.get("title")) or "untitled"
    creator = plain_text(fields.get("creator")) or "unknown"
    source = fields.get("source") or bank

    return {
        "bank": bank,
        "id": fields.get("id"),
        "title": title,
        "creator": creator,
        "license": fields.get("license"),
        "licenseUrl": fields.get("license_url"),
        "creditRequired": bool(fields.get("credit_required")),
        "credit": "%s, by %s (%s, %s)" % (title, creator, source, fields.get("license")),
        "source": source,
        "landing": fields.get("landing"),
        "url": fields.get("url"),
        "thumbnail": fields.get("thumbnail"),
        "width": fields.get("width"),
        "height": fields.get("height"),
    }

# endregion


# region Banks that need no key

# Wikidata ids of the licenses that Wikimedia Commons stores on each file.
WIKIMEDIA_LICENSES = {
    "cc0": ("P275=Q6938433",),
    "pdm": ("P6216=Q19652",),
    "by": ("P275=Q20007257", "P275=Q14947546", "P275=Q19125117"),
    "by-sa": ("P275=Q18199165", "P275=Q14946043", "P275=Q19068220"),
}
WIKIMEDIA_WAITS = (2, 3, 4, 5, 5, 5, 5)


def wikimedia_license(code: str) -> Optional[str]:
    """Map a Commons license code such as cc-by-sa-4.0 to one of LICENSES."""
    code = code.lower()

    if code.startswith("cc0") or code == "cc-zero":
        return "cc0"

    if code.startswith("cc-by-sa"):
        return "by-sa"

    if re.match(r"cc-by-\d", code):
        return "by"

    return "pdm" if code.startswith(("pd", "cc-pd")) else None


def search_wikimedia(query: Query, key: str) -> List[Item]:
    """Search Wikimedia Commons. Illustrations are SVG drawings; photos come up to 1920 px wide."""
    statements = "|".join(entry for name in query.licenses for entry in WIKIMEDIA_LICENSES[name])
    drawing = query.kind == "illustration"
    file_filter = "filetype:drawing" if drawing else "filetype:bitmap fileres:>1000"
    url = with_params("https://commons.wikimedia.org/w/api.php", {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": "%s %s haswbstatement:%s" % (query.text, file_filter, statements),
        "gsrlimit": "50",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1920",
        "iiextmetadatafilter": "License|LicenseUrl|Artist|ObjectName",
    })

    data = fetch_json(url)

    # Commons often answers "too busy" at once to anonymous searches, and accepts the same one seconds later.
    for seconds in WIKIMEDIA_WAITS:
        if "error" not in data:
            break

        time.sleep(seconds)
        data = fetch_json(url)

    if "error" in data:
        raise RuntimeError(data["error"].get("info", "search failed"))

    results = []

    for page in sorted(data.get("query", {}).get("pages", []), key=lambda entry: entry.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = {name: entry.get("value") for name, entry in info.get("extmetadata", {}).items()}
        license_name = wikimedia_license(str(meta.get("License") or ""))

        if license_name not in query.licenses or not info.get("url"):
            continue

        scaled = not drawing and info.get("width", 0) > 1920 and bool(info.get("thumburl"))
        results.append(candidate(
            "wikimedia",
            id=page.get("pageid"),
            title=meta.get("ObjectName") or re.sub(r"^File:|\.\w+$", "", page.get("title", "")),
            creator=meta.get("Artist"),
            license=license_name,
            license_url=meta.get("LicenseUrl"),
            credit_required=license_name in ("by", "by-sa"),
            landing=info.get("descriptionurl"),
            url=info["thumburl"] if scaled else info["url"],
            thumbnail=info.get("thumburl"),
            width=info.get("thumbwidth") if scaled else info.get("width"),
            height=info.get("thumbheight") if scaled else info.get("height"),
        ))

    return results


def build_openverse_url(query: Query) -> str:
    """Build the Openverse search URL. Anonymous searches return at most 20 results."""
    params = {
        "q": query.text,
        "license": ",".join(query.licenses),
        "page_size": str(max(1, min(query.limit, 20))),
        "mature": "false",
    }

    if query.kind == "illustration":
        params["category"] = "illustration,digitized_artwork"

    if query.aspect:
        params["aspect_ratio"] = query.aspect

    if query.source:
        params["source"] = query.source

    return with_params("https://api.openverse.org/v1/images/", params)


def search_openverse(query: Query, key: str) -> List[Item]:
    """Search Openverse, which indexes Flickr, StockSnap, Rawpixel, NASA, and museum collections."""
    return [
        candidate(
            "openverse",
            id=item.get("id"),
            title=item.get("title"),
            creator=item.get("creator"),
            license=item.get("license"),
            license_url=item.get("license_url"),
            credit_required=item.get("license") not in ("cc0", "pdm"),
            source=item.get("source"),
            landing=item.get("foreign_landing_url"),
            url=item["url"],
            thumbnail=item.get("thumbnail"),
            width=item.get("width"),
            height=item.get("height"),
        )
        for item in fetch_json(build_openverse_url(query)).get("results", []) if item.get("url")
    ]


def search_cleveland(query: Query, key: str) -> List[Item]:
    """Search the CC0 paintings, prints, and objects of the Cleveland Museum of Art."""
    if "cc0" not in query.licenses:
        return []

    url = with_params("https://openaccess-api.clevelandart.org/api/artworks/", {
        "q": query.text,
        "cc0": "1",
        "has_image": "1",
        "limit": "50",
        "fields": "id,title,creators,images,url,share_license_status",
    })
    results = []

    for item in fetch_json(url).get("data", []):
        images = item.get("images") or {}
        image = images.get("print") or images.get("web") or {}

        if item.get("share_license_status") != "CC0" or not image.get("url"):
            continue

        results.append(candidate(
            "cleveland",
            id=item.get("id"),
            title=item.get("title"),
            creator=", ".join(entry.get("description") or "" for entry in item.get("creators") or []),
            license="cc0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            source="Cleveland Museum of Art",
            landing=item.get("url"),
            url=image["url"],
            thumbnail=(images.get("web") or image).get("url"),
            width=int(image.get("width") or 0) or None,
            height=int(image.get("height") or 0) or None,
        ))

    return results


def search_iconify(query: Query, key: str) -> List[Item]:
    """Search the open-source icon and emoji sets of Iconify, colored sets first. Returns SVG files."""
    data = fetch_json(with_params("https://api.iconify.design/search", {
        "query": query.text,
        "limit": "96",
    }))
    sets = data.get("collections", {})
    results = []

    for name in sorted(data.get("icons", []), key=lambda entry: not sets.get(entry.split(":")[0], {}).get("palette")):
        prefix, icon = name.split(":", 1)
        info = sets.get(prefix, {})
        license_info = info.get("license") or {}
        license_name = license_info.get("spdx") or license_info.get("title")
        results.append(candidate(
            "iconify",
            id=name,
            title=icon.replace("-", " "),
            creator=(info.get("author") or {}).get("name"),
            license=license_name,
            license_url=license_info.get("url"),
            credit_required=str(license_name).upper().startswith("CC-BY"),
            source=info.get("name"),
            landing="https://icon-sets.iconify.design/%s/%s/" % (prefix, icon),
            url="https://api.iconify.design/%s/%s.svg" % (prefix, icon),
            thumbnail="https://api.iconify.design/%s/%s.svg" % (prefix, icon),
        ))

    return results

# endregion


# region Banks that need a key

def search_pexels(query: Query, key: str) -> List[Item]:
    """Search Pexels photos."""
    params = {"query": query.text, "per_page": str(min(query.limit, 80))}

    if query.aspect:
        params["orientation"] = {"tall": "portrait", "wide": "landscape", "square": "square"}[query.aspect]

    data = fetch_json(with_params("https://api.pexels.com/v1/search", params), {"Authorization": key})

    return [
        candidate(
            "pexels",
            id=item.get("id"),
            title=item.get("alt"),
            creator=item.get("photographer"),
            license="Pexels License",
            license_url="https://www.pexels.com/license/",
            source="Pexels",
            landing=item.get("url"),
            url=item["src"]["original"],
            thumbnail=item["src"].get("medium"),
            width=item.get("width"),
            height=item.get("height"),
        )
        for item in data.get("photos", [])
    ]


def search_pixabay(query: Query, key: str) -> List[Item]:
    """Search Pixabay photos or vector graphics. Standard keys get files up to 1280 px."""
    params = {
        "key": key,
        "q": query.text[:100],
        "image_type": "photo" if query.kind == "photo" else "vector",
        "safesearch": "true",
        "per_page": "100",
    }

    if query.aspect in ("tall", "wide"):
        params["orientation"] = "vertical" if query.aspect == "tall" else "horizontal"

    results = []

    for item in fetch_json(with_params("https://pixabay.com/api/", params)).get("hits", []):
        # The API marks AI pictures with a field that its documentation does not list.
        if item.get("isAiGenerated"):
            continue

        width, height = item.get("imageWidth") or 0, item.get("imageHeight") or 0
        scale = 1 if item.get("imageURL") else min(1, 1280 / max(width, height, 1))
        results.append(candidate(
            "pixabay",
            id=item.get("id"),
            title=item.get("tags"),
            creator=item.get("user"),
            license="Pixabay Content License",
            license_url="https://pixabay.com/service/license-summary/",
            source="Pixabay",
            landing=item.get("pageURL"),
            url=item.get("imageURL") or item.get("largeImageURL"),
            thumbnail=item.get("webformatURL"),
            width=round(width * scale) or None,
            height=round(height * scale) or None,
        ))

    return results


def unsplash_headers(key: str) -> Dict[str, str]:
    """Return the headers of an Unsplash API call."""
    return {"Authorization": "Client-ID " + key, "Accept-Version": "v1"}


def search_unsplash(query: Query, key: str) -> List[Item]:
    """Search Unsplash photos."""
    params = {"query": query.text, "per_page": str(min(query.limit, 30)), "content_filter": "high"}

    if query.aspect:
        params["orientation"] = {"tall": "portrait", "wide": "landscape", "square": "squarish"}[query.aspect]

    data = fetch_json(with_params("https://api.unsplash.com/search/photos", params), unsplash_headers(key))
    results = []

    for item in data.get("results", []):
        result = candidate(
            "unsplash",
            id=item.get("id"),
            title=item.get("description") or item.get("alt_description"),
            creator=(item.get("user") or {}).get("name"),
            license="Unsplash License",
            license_url="https://unsplash.com/license",
            source="Unsplash",
            landing=item["links"].get("html"),
            url=item["urls"]["full"],
            thumbnail=item["urls"].get("small"),
            width=item.get("width"),
            height=item.get("height"),
        )
        result["downloadLocation"] = item["links"].get("download_location")
        results.append(result)

    return results


def unsplash_file_url(item: Item, key: str) -> str:
    """Report the download to Unsplash, as its API guidelines require, and return the image URL."""
    location = item.get("downloadLocation") or ""

    # The location comes from the response, so the key goes out only when it points at the Unsplash API.
    if urllib.parse.urlparse(location).hostname == "api.unsplash.com":
        fetch(location, unsplash_headers(key))

    return item["url"]


def search_freepik(query: Query, key: str) -> List[Item]:
    """Search the free photos and vectors of Freepik, whose API is now called Magnific, without AI pictures."""
    params = {
        "term": query.text,
        "limit": str(query.limit),
        "filters[license][freemium]": "1",
        "filters[ai-generated][excluded]": "1",
        "filters[content_type][%s]" % ("photo" if query.kind == "photo" else "vector"): "1",
    }

    if query.aspect:
        orientation = {"tall": "portrait", "wide": "landscape", "square": "square"}[query.aspect]
        params["filters[orientation][%s]" % orientation] = "1"

    data = fetch_json(with_params("https://api.magnific.com/v1/resources", params), {"x-magnific-api-key": key})

    return [
        candidate(
            "freepik",
            id=item.get("id"),
            title=item.get("title"),
            creator=(item.get("author") or {}).get("name"),
            license="Freepik free license",
            license_url="https://www.magnific.com/legal/terms-of-use",
            credit_required=True,
            source="Freepik",
            landing=item.get("url"),
            url=item["image"]["source"]["url"],
            thumbnail=item["image"]["source"]["url"],
        )
        for item in data.get("data", [])
    ]


def freepik_file_url(item: Item, key: str) -> str:
    """Ask Freepik for the download link of the full file. Vectors arrive as a zip."""
    data = fetch_json("https://api.magnific.com/v1/resources/%s/download" % item["id"], {"x-magnific-api-key": key})

    return data["data"]["url"]

# endregion


# Searched in this order. Add a bank here and every option of find_photos.py works with it.
BANKS: Dict[str, Bank] = {
    bank.name: bank
    for bank in (
        Bank("pexels", ("photo",), search_pexels, "PEXELS_API_KEY", "https://www.pexels.com/api/", "https://www.pexels.com/search/%s/"),
        Bank("unsplash", ("photo",), search_unsplash, "UNSPLASH_ACCESS_KEY", "https://unsplash.com/developers", "https://unsplash.com/s/photos/%s", unsplash_file_url),
        Bank("pixabay", ("photo", "illustration"), search_pixabay, "PIXABAY_API_KEY", "https://pixabay.com/api/docs/", "https://pixabay.com/images/search/%s/"),
        Bank("freepik", ("photo", "illustration"), search_freepik, "FREEPIK_API_KEY", "https://www.magnific.com/user/organization/api-keys", "https://www.freepik.com/search?query=%s", freepik_file_url),
        Bank("wikimedia", ("photo", "illustration"), search_wikimedia),
        Bank("openverse", ("photo", "illustration"), search_openverse),
        Bank("cleveland", ("illustration",), search_cleveland),
        Bank("iconify", ("icon",), search_iconify),
    )
}
