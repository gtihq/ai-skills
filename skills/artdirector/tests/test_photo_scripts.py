"""Tests for the Art Director photo scripts. Run from the repository root:

    python -m unittest discover -s skills/artdirector/tests -v
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts" / "photos"))

import banks  # noqa: E402
import find_photos  # noqa: E402
import remove_background  # noqa: E402


def answer(data):
    """Encode a bank's JSON answer the way fetch returns it."""
    return json.dumps(data).encode("utf-8")


def params_of(url):
    """Read the query parameters of a requested URL."""
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


class BankTests(unittest.TestCase):
    """Each adapter asks its API the right question and returns the shared fields."""

    def search(self, name, data, key="", **query):
        """Run one adapter against a fixed answer. Returns the results, the URL, and the headers it sent."""
        with mock.patch.object(banks, "fetch", return_value=answer(data)) as fetch:
            results = banks.BANKS[name].search(banks.Query("red shoes", **query), key)

        url, headers = (fetch.call_args[0] + (None,))[:2]

        return results, url, headers

    def test_openverse_builds_the_query_and_caps_the_page(self):
        results, url, _ = self.search("openverse", {"results": [
            {"id": "1", "title": "Shoes", "creator": "Ana", "license": "cc0", "url": "https://x/a.jpg", "foreign_landing_url": "https://x/a", "source": "stocksnap"},
            {"id": "2", "title": "No url"},
            {"id": "3", "license": "by", "url": "https://x/b.png"},
        ]}, limit=50, aspect="tall", source="stocksnap", licenses=("cc0", "by"))
        query = params_of(url)
        self.assertEqual((query["q"], query["license"], query["page_size"]), ("red shoes", "cc0,by", "20"))
        self.assertEqual((query["aspect_ratio"], query["source"], query["mature"]), ("tall", "stocksnap", "false"))
        self.assertEqual([item["id"] for item in results], ["1", "3"])
        self.assertEqual(results[0]["landing"], "https://x/a")
        self.assertEqual((results[1]["title"], results[1]["creator"]), ("untitled", "unknown"))
        self.assertEqual([item["creditRequired"] for item in results], [False, True])

    def wikimedia_page(self, index, code, **info):
        """Build one Commons search result."""
        return {"pageid": index, "index": index, "title": "File:Shoes %d.jpg" % index, "imageinfo": [{
            "url": "https://x/%d.jpg" % index, "width": 1200, "height": 900, "descriptionurl": "https://x/page",
            "extmetadata": {"License": {"value": code}, "Artist": {"value": "<a href='#'>Ana &amp; Bia</a>"}}, **info,
        }]}

    def test_wikimedia_keeps_only_the_asked_licenses_and_scales_large_photos(self):
        results, url, _ = self.search("wikimedia", {"query": {"pages": [
            self.wikimedia_page(2, "pd"),
            self.wikimedia_page(1, "cc0", width=6000, height=4000, thumburl="https://x/t.jpg", thumbwidth=1920, thumbheight=1280),
            self.wikimedia_page(3, "cc-by-sa-4.0"),
            self.wikimedia_page(4, "fal"),
        ]}})
        self.assertIn("P275=Q6938433|P6216=Q19652", params_of(url)["gsrsearch"])
        self.assertEqual([item["id"] for item in results], [1, 2])
        self.assertEqual((results[0]["url"], results[0]["width"], results[0]["height"]), ("https://x/t.jpg", 1920, 1280))
        self.assertEqual((results[0]["title"], results[0]["creator"]), ("Shoes 1", "Ana & Bia"))

    def test_wikimedia_retries_when_commons_is_busy_and_then_gives_up(self):
        busy, good = answer({"error": {"info": "too busy"}}), answer({"query": {"pages": [self.wikimedia_page(1, "cc0")]}})

        with mock.patch.object(banks.time, "sleep"):
            with mock.patch.object(banks, "fetch", side_effect=[busy, good]):
                self.assertEqual(len(banks.BANKS["wikimedia"].search(banks.Query("shoes"), "")), 1)

            with mock.patch.object(banks, "fetch", return_value=busy) as fetch, self.assertRaisesRegex(RuntimeError, "too busy"):
                banks.BANKS["wikimedia"].search(banks.Query("shoes"), "")

        self.assertEqual(fetch.call_count, len(banks.WIKIMEDIA_WAITS) + 1)

    def test_wikimedia_license_codes(self):
        codes = {"cc0": "cc0", "pd": "pdm", "cc-by-4.0": "by", "cc-by-sa-3.0": "by-sa", "cc-by-nc-4.0": None, "fal": None, "": None}
        self.assertEqual({code: banks.wikimedia_license(code) for code in codes}, codes)

    def test_cleveland_keeps_cc0_works_only(self):
        images = {"web": {"url": "https://x/w.jpg", "width": "900", "height": "700"}, "print": {"url": "https://x/p.jpg", "width": "3400", "height": "2653"}}
        results, _, _ = self.search("cleveland", {"data": [
            {"id": 1, "title": "Dish", "share_license_status": "CC0", "images": images, "creators": [{"description": "Ana"}]},
            {"id": 2, "title": "Vase", "share_license_status": "Copyrighted", "images": images},
        ]}, kind="illustration")
        self.assertEqual([(item["id"], item["url"], item["width"]) for item in results], [(1, "https://x/p.jpg", 3400)])

    def test_iconify_puts_colored_sets_first_and_flags_credit(self):
        results, _, _ = self.search("iconify", {"icons": ["mdi:shoe", "twemoji:running-shoe"], "collections": {
            "mdi": {"name": "MDI", "license": {"spdx": "Apache-2.0"}, "palette": False},
            "twemoji": {"name": "Twemoji", "license": {"spdx": "CC-BY-4.0"}, "palette": True},
        }}, kind="icon")
        self.assertEqual([item["id"] for item in results], ["twemoji:running-shoe", "mdi:shoe"])
        self.assertEqual(results[0]["url"], "https://api.iconify.design/twemoji/running-shoe.svg")
        self.assertEqual([item["creditRequired"] for item in results], [True, False])

    def test_pexels(self):
        results, url, headers = self.search("pexels", {"photos": [{
            "id": 5, "width": 4000, "height": 6000, "url": "https://www.pexels.com/photo/5/", "photographer": "Ana", "alt": "Red shoes",
            "src": {"original": "https://images.pexels.com/5.jpeg", "medium": "https://images.pexels.com/5m.jpeg"},
        }]}, key="secret", aspect="tall")
        self.assertEqual(headers, {"Authorization": "secret"})
        self.assertEqual(params_of(url), {"query": "red shoes", "per_page": "8", "orientation": "portrait"})
        self.assertEqual((results[0]["url"], results[0]["creator"]), ("https://images.pexels.com/5.jpeg", "Ana"))

    def test_pixabay_reports_the_real_size_and_drops_ai_pictures(self):
        hit = {"id": 1, "tags": "shoes, red", "user": "Ana", "imageWidth": 4000, "imageHeight": 2000, "largeImageURL": "https://x/l_1280.jpg"}
        results, url, _ = self.search("pixabay", {"hits": [hit, {**hit, "id": 2, "isAiGenerated": True}]}, key="secret", kind="illustration", aspect="wide")
        self.assertEqual((params_of(url)["image_type"], params_of(url)["orientation"]), ("vector", "horizontal"))
        self.assertEqual([(item["id"], item["width"], item["height"]) for item in results], [(1, 1280, 640)])

    def test_unsplash_reports_the_download_only_to_its_own_api(self):
        data = {"results": [{
            "id": "u1", "width": 3000, "height": 3000, "alt_description": "shoes", "user": {"name": "Ana"},
            "urls": {"full": "https://images.unsplash.com/u1", "small": "https://images.unsplash.com/u1s"},
            "links": {"html": "https://unsplash.com/photos/u1", "download_location": "https://api.unsplash.com/photos/u1/download"},
        }]}
        results, _, headers = self.search("unsplash", data, key="secret", aspect="square")
        self.assertEqual(headers["Authorization"], "Client-ID secret")

        with mock.patch.object(banks, "fetch", return_value=b"{}") as fetch:
            self.assertEqual(banks.unsplash_file_url(results[0], "secret"), "https://images.unsplash.com/u1")
            self.assertEqual(fetch.call_args[0][0], "https://api.unsplash.com/photos/u1/download")
            fetch.reset_mock()
            banks.unsplash_file_url({**results[0], "downloadLocation": "https://evil.example/download"}, "secret")
            fetch.assert_not_called()

    def test_freepik_asks_for_free_pictures_without_ai(self):
        results, url, headers = self.search("freepik", {"data": [{
            "id": 7, "title": "Shoes", "url": "https://www.freepik.com/7.htm", "author": {"name": "Ana"}, "image": {"source": {"url": "https://img.freepik.com/7.jpg"}},
        }]}, key="secret", kind="illustration")
        query = params_of(url)
        self.assertEqual((query["filters[license][freemium]"], query["filters[ai-generated][excluded]"], query["filters[content_type][vector]"]), ("1", "1", "1"))
        self.assertEqual(headers, {"x-magnific-api-key": "secret"})
        self.assertTrue(results[0]["creditRequired"])

        with mock.patch.object(banks, "fetch", return_value=answer({"data": {"url": "https://x/7.zip"}})):
            self.assertEqual(banks.freepik_file_url(results[0], "secret"), "https://x/7.zip")

    def test_matches_aspect(self):
        shapes = {"tall": (900, 1600), "wide": (1600, 900), "square": (1000, 1050)}

        for aspect in banks.ASPECTS:
            for name, (width, height) in shapes.items():
                self.assertEqual(banks.matches_aspect({"width": width, "height": height}, aspect), aspect == name)

        self.assertTrue(banks.matches_aspect({"width": None, "height": None}, "tall"))


class FindPhotosTests(unittest.TestCase):
    def setUp(self):
        """Use an empty GTI_HOME and no bank keys, so no test reads the real machine."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        clean = {name: value for name, value in os.environ.items() if name not in {bank.key_env for bank in banks.BANKS.values()}}
        patcher = mock.patch.dict(os.environ, {**clean, "GTI_HOME": folder.name}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, *args):
        """Run the command line. Returns the exit code, the parsed output, and the notes on stderr."""
        out, err = io.StringIO(), io.StringIO()

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = find_photos.main(list(args))

        return code, json.loads(out.getvalue() or "null"), err.getvalue()

    def with_banks(self, **searches):
        """Replace the search of some banks and leave the others out."""
        return mock.patch.dict(banks.BANKS, {name: banks.BANKS[name]._replace(search=search) for name, search in searches.items()}, clear=True)

    def test_slugify_and_extension(self):
        self.assertEqual(find_photos.slugify("Mulher Sorrindo, com Violão!"), "mulher-sorrindo-com-viol-o")
        self.assertEqual(find_photos.slugify("!!!"), "photo")
        self.assertEqual(find_photos.extension_from_url("https://x/a.JPEG?w=1"), ".jpg")
        self.assertEqual(find_photos.extension_from_url("https://x/a.webp"), ".webp")
        self.assertEqual(find_photos.extension_from_url("https://x/a.svg?utm=1"), ".svg")
        self.assertEqual(find_photos.extension_from_url("https://x/download?id=3"), ".jpg")

    def test_download_writes_files_and_credits(self):
        results = [{"bank": "openverse", "title": "Red shoes", "url": "https://x/a.png", "creator": "Ana"}]
        with mock.patch.object(banks, "fetch", return_value=b"png"):
            credits = find_photos.download(results, self.home / "out")
        self.assertEqual(credits[0]["file"], "01-red-shoes.png")
        self.assertEqual((self.home / "out" / "01-red-shoes.png").read_bytes(), b"png")
        self.assertEqual(json.loads((self.home / "out" / "credits.json").read_text(encoding="utf-8"))[0]["creator"], "Ana")

    def test_rejects_unknown_license_and_bank(self):
        self.assertEqual(self.run_main("x", "--license", "all-rights-reserved")[0], 1)
        self.assertEqual(self.run_main("x", "--bank", "shutterstock")[0], 1)
        self.assertEqual(self.run_main()[0], 1)

    def test_banks_without_a_key_are_skipped_with_a_way_forward(self):
        with self.with_banks(pexels=mock.Mock(), wikimedia=lambda query, key: [{"id": 1}]):
            code, results, notes = self.run_main("red shoes")
        self.assertEqual((code, results), (0, [{"id": 1}]))
        self.assertIn("PEXELS_API_KEY", notes)
        self.assertIn("https://www.pexels.com/search/red%20shoes/", notes)

    def test_only_a_missing_key_is_an_error(self):
        self.assertEqual(self.run_main("shoes", "--bank", "pexels")[0], 1)

    def test_one_failing_bank_does_not_hide_the_others(self):
        limit = urllib.error.HTTPError("https://x/?key=secret", 429, "Too Many", {}, None)
        self.addCleanup(limit.close)

        with self.with_banks(openverse=mock.Mock(side_effect=limit), wikimedia=lambda query, key: [{"id": 1}]):
            code, results, notes = self.run_main("shoes")
            self.assertEqual(self.run_main("shoes", "--bank", "openverse")[0], 1)

        self.assertEqual((code, len(results)), (0, 1))
        self.assertIn("free limit", notes)
        self.assertNotIn("secret", notes)

    def test_no_match_exits_with_2(self):
        with self.with_banks(wikimedia=lambda query, key: []):
            self.assertEqual(self.run_main("shoes")[:2], (2, []))

    def test_results_are_cached_for_a_day_without_the_key(self):
        search = mock.Mock(return_value=[{"id": 1}])

        with self.with_banks(pexels=search), mock.patch.dict(os.environ, {"PEXELS_API_KEY": "secret"}):
            self.run_main("shoes")
            self.run_main("shoes")
            self.assertEqual(search.call_count, 1)
            cached = list((self.home / "artdirector" / "cache" / "photos").iterdir())
            self.assertEqual(len(cached), 1)
            self.assertNotIn("secret", cached[0].name + cached[0].read_text(encoding="utf-8"))
            os.utime(cached[0], (0, 0))
            self.run_main("shoes")
            self.assertEqual(search.call_count, 2)

    def test_list_banks_never_shows_the_key(self):
        with mock.patch.dict(os.environ, {"PEXELS_API_KEY": "secret"}):
            code, listed, _ = self.run_main("--list-banks")
        ready = {bank["bank"]: bank["ready"] for bank in listed}
        self.assertEqual(code, 0)
        self.assertEqual((ready["pexels"], ready["pixabay"], ready["wikimedia"]), (True, False, True))
        self.assertNotIn("secret", json.dumps(listed))


class RemoveBackgroundTests(unittest.TestCase):
    def test_output_path(self):
        self.assertEqual(remove_background.output_path(Path("a/b/photo.jpg"), None), Path("a/b/photo-cutout.png"))
        self.assertEqual(remove_background.output_path(Path("a/photo.jpg"), Path("out")), Path("out/photo-cutout.png"))

    def test_missing_file_fails(self):
        self.assertEqual(remove_background.main(["definitely-missing.jpg"]), 1)

    def test_asks_for_install_when_rembg_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "p.jpg"
            image.write_bytes(b"jpg")
            with mock.patch.object(remove_background, "has_rembg", return_value=False):
                self.assertEqual(remove_background.main([str(image)]), 127)
                with mock.patch.object(remove_background, "install_rembg", return_value=False):
                    self.assertEqual(remove_background.main([str(image), "--install"]), 1)


if __name__ == "__main__":
    unittest.main()
