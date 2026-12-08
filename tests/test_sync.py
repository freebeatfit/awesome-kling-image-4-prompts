import contextlib
import io
import json
import re
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import build_readme, sync

PROMPT = (
    "Studio product photograph of a frosted amber glass perfume bottle on wet black slate, "
    "raking warm light from frame left, sharp water droplets, 100mm macro, no logos."
)
IMAGE_URL = "https://pbs.twimg.com/media/EXAMPLE123.jpg"


def candidate(post_id="42", title="Amber Perfume Bottle on Slate"):
    return sync.Candidate(f"https://x.com/Designer/status/{post_id}", "@Designer", title, "product", PROMPT)


def source_rows(rows):
    return rows


def verified(creator="Designer"):
    return {
        "status": "found",
        "creator": creator,
        "language": "en",
        "prompt": "",
        "likes": 19,
        "photos": [{"url": IMAGE_URL, "width": 2048, "height": 2048}],
    }


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def run_sync(self, *sources):
        return sync.sync(self.root, [(url, source_rows) for url in sources])

    def entries(self):
        return json.loads((self.root / "data/prompts.json").read_bytes())

    @patch.object(sync, "download_preview", return_value=b"preview")
    @patch.object(sync, "verify_post", return_value=verified())
    @patch.object(sync, "read_json")
    def test_dedupes_post_ids_and_skips_failed_source(self, read, verify, download):
        read.side_effect = [OSError("unavailable"), [candidate(), candidate(title="Alternate title")]]
        self.assertEqual(self.run_sync("unavailable-url", "working-url"), 0)
        verify.assert_called_once_with("42")
        download.assert_called_once_with(IMAGE_URL)
        self.assertEqual([entry["id"] for entry in self.entries()], ["x-42"])
        self.assertEqual((self.root / "data/prompts/x-42.txt").read_text(), PROMPT)
        self.assertIn("Source skipped unavailable-url", self.output.getvalue())

    @patch.object(sync, "download_preview", return_value=b"preview")
    @patch.object(sync, "verify_post", return_value=verified())
    @patch.object(sync, "read_json")
    def test_published_ids_and_entries_survive_refresh(self, read, verify, download):
        read.return_value = [candidate()]
        self.assertEqual(self.run_sync("working-url"), 0)
        path = self.root / "data/prompts.json"
        original = path.read_bytes(), path.stat().st_mtime_ns
        read.return_value = [candidate(title="Renamed upstream")]
        self.assertEqual(self.run_sync("working-url"), 0)
        read.return_value = []
        self.assertEqual(self.run_sync("working-url"), 0)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)
        verify.assert_called_once_with("42")
        download.assert_called_once_with(IMAGE_URL)

    @patch.object(sync, "read_json", side_effect=OSError("unavailable"))
    def test_all_sources_failing_keeps_files_untouched(self, read):
        path = self.root / "data/prompts.json"
        path.parent.mkdir()
        path.write_text("[]\n")
        original = path.read_bytes(), path.stat().st_mtime_ns
        self.assertEqual(self.run_sync("unavailable-url"), 1)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)
        self.assertFalse((path.parent / "verification.json").exists())

    @patch.object(sync, "download_preview")
    @patch.object(sync, "verify_post", return_value=verified("SomebodyElse"))
    @patch.object(sync, "read_json", return_value=[candidate()])
    def test_wrong_author_is_not_published_and_is_cached(self, read, verify, download):
        self.assertEqual(self.run_sync("working-url"), 0)
        self.assertEqual(self.run_sync("working-url"), 0)
        self.assertEqual(self.entries(), [])
        verify.assert_called_once_with("42")
        download.assert_not_called()
        self.assertIn("author mismatch: 1", self.output.getvalue())

    @patch.object(sync, "download_preview")
    @patch.object(sync, "verify_post", return_value=verified())
    @patch.object(sync, "read_json")
    def test_prompt_with_web_link_is_not_added(self, read, verify, download):
        ad_candidate = sync.Candidate(
            "https://x.com/Designer/status/42", "@Designer", "Amber Perfume Bottle", "product",
            PROMPT + "\n\nTry it here: https://platform.example.ai/r/abc123",
        )
        read.return_value = [ad_candidate]
        self.assertEqual(self.run_sync("working-url"), 0)
        self.assertEqual(self.entries(), [])
        self.assertFalse((self.root / "data/prompts/x-42.txt").exists())
        download.assert_not_called()
        self.assertIn("prompt contains web link: 1", self.output.getvalue())

        www_candidate = sync.Candidate(
            "https://x.com/Designer/status/43", "@Designer", "Amber Perfume Bottle", "product",
            PROMPT + " Visit www.example.com for more.",
        )
        self.assertEqual(
            sync.choose_entry("43", [www_candidate], verified(), {}, "2026-12-08"),
            ("prompt contains web link", None),
        )

        from_post = sync.Candidate(
            "https://x.com/Designer/status/44", "@Designer", "Amber Perfume Bottle", "product",
            "", from_post_text=True,
        )
        verified_with_link = {**verified(), "prompt": PROMPT + " https://example.com/ref"}
        self.assertEqual(
            sync.choose_entry("44", [from_post], verified_with_link, {}, "2026-12-08"),
            ("prompt contains web link", None),
        )

        clean_candidate = sync.Candidate(
            "https://x.com/Designer/status/45", "@Designer", "Amber Perfume Bottle", "product",
            PROMPT + " Rendered with matte glass and 35mm grain.",
        )
        status, entry = sync.choose_entry("45", [clean_candidate], verified(), {}, "2026-12-08")
        self.assertEqual(status, "ready")
        self.assertEqual(entry["id"], "x-45")

    def test_caption_requires_full_prompt(self):
        caption = "I tested Kling Image 4.0.\n\nPrompt → warm lighting on a ceramic cup."
        self.assertEqual(sync.prompt_from_caption(caption), "")
        self.assertEqual(sync.prompt_from_caption("Prompt 👇\n\n" + PROMPT + "\nhttps://t.co/img"), PROMPT)

    def test_every_readme_links_each_entry_with_prompt_id(self):
        _, entry = sync.choose_entry("42", [candidate()], verified(), {}, "2026-12-08")
        pages = build_readme.render_all([entry])
        for lang in build_readme.LABELS:
            path = build_readme.readme_path(lang)
            readme = pages[path]
            with self.subTest(path=path):
                urls = re.findall(r"https://freebeat\.ai/[^\s\"\)]+", readme)
                queries = [parse_qs(urlsplit(unescape(url)).query) for url in urls]
                self.assertEqual(sum(q.get("prompt_id") == ["x-42"] for q in queries), 3)
                self.assertTrue(all(q.get("utm_campaign") == ["kling-image-4"] for q in queries))

    def test_long_readmes_link_to_full_prompt(self):
        _, entry = sync.choose_entry("42", [candidate()], verified(), {}, "2026-12-08")
        entry["prompt"] = PROMPT * 7000
        pages = build_readme.render_all([entry])
        self.assertIn("(prompts/product.md#x-42)", pages[Path("README.md")])
        self.assertIn(entry["prompt"], pages[Path("prompts/product.md")])
        for path, readme in pages.items():
            if path.name.startswith("README"):
                self.assertLess(len(readme.encode()), build_readme.README_LIMIT)

    def test_categories_come_only_from_source_mapping_or_more(self):
        unmapped = sync.Candidate(
            "https://x.com/Designer/status/42", "@Designer", "Experimental collage", "brand-new-source-cat",
            PROMPT,
        )
        self.assertEqual(sync.prompt_category([unmapped]), "more")
        poster = sync.Candidate(
            "https://x.com/Designer/status/43", "@Designer", "Retro concert poster", "poster/typography",
            PROMPT,
        )
        self.assertEqual(sync.prompt_category([poster]), "posters-typography")
        _, entry = sync.choose_entry("42", [unmapped], verified(), {}, "2026-12-08")
        self.assertEqual(entry["category"], "more")
        pages = build_readme.render_all([entry])
        self.assertIn("- [More](#more) (1)", pages[Path("README.md")])
        self.assertIn("## More\n", pages[Path("README.md")])
        self.assertIn("- [更多](#more) (1)", pages[Path("README.zh-CN.md")])

    def test_chinese_language_normalizes_to_zh_cn(self):
        zh_prompt = "一张手绘风格的奶茶店价目表海报，米色牛皮纸背景，墨绿色和砖红色字体，所有文字准确无误。"
        self.assertEqual(sync.prompt_language(zh_prompt, "", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "zh", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "zh-CN", "zh"), "zh-CN")
        self.assertEqual(sync.prompt_language(PROMPT, "", "zh"), "en")

    def test_comparison_table_renders_five_rows_without_credit_numbers(self):
        _, entry = sync.choose_entry("42", [candidate()], verified(), {}, "2026-12-08")
        pages = build_readme.render_all([entry])
        en = pages[Path("README.md")]
        self.assertIn("## README vs one-click on Freebeat", en)
        self.assertIn("Try it on Freebeat →", en)
        self.assertNotIn("unofficial", en.lower())
        for lang, labels in build_readme.LABELS.items():
            page = pages[build_readme.readme_path(lang)]
            self.assertEqual(len(labels.rows), 5)
            for aspect, copy, click in labels.rows:
                self.assertIn(f"| **{aspect}** | {copy} | {click} |", page)
            self.assertNotRegex(page.split("## Contents")[0], r"\b\d[\d,\.]*\s*(?:free\s+)?(?:credits|créditos|crédits|クレジット|크레딧|积分)")

    def test_repository_data_and_previews_integrity(self):
        entries = sync.read_local(sync.ROOT / "data/prompts.json", [])
        self.assertGreater(len(entries), 0)
        seen_ids = set()
        for entry in entries:
            eid = entry["id"]
            self.assertRegex(eid, sync.ID_PATTERN)
            self.assertNotIn(eid, seen_ids)
            seen_ids.add(eid)
            self.assertIn(entry["watermark"], {"yes", "no"})
            self.assertIn(entry["mode"], {"text-to-image", "image-edit"})
            self.assertFalse(sync.prompt_has_web_link(entry["prompt"]))
            txt = sync.ROOT / "data/prompts" / f"{eid}.txt"
            self.assertTrue(txt.exists(), f"Missing {txt}")
            self.assertEqual(txt.read_text(encoding="utf-8"), entry["prompt"])
            preview = sync.ROOT / "previews" / f"{eid}.jpg"
            self.assertTrue(preview.exists() and preview.stat().st_size > 0, f"Missing {preview}")
            self.assertTrue(preview.read_bytes().startswith(b"\xff\xd8"))


if __name__ == "__main__":
    unittest.main()
