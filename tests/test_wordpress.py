"""Check public website manifest and ZIP packaging without WordPress."""
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from website.wordpress import build_plugin

ROOT = Path(__file__).resolve().parents[1]


class WordPressTests(unittest.TestCase):
    def test_release_info_matches_integration(self):
        manifest = json.loads(
            (ROOT / "custom_components/locus_home/manifest.json").read_text("utf-8")
        )
        info = json.loads((ROOT / "website/release-info.json").read_text("utf-8"))
        self.assertEqual(info["schema_version"], 1)
        self.assertEqual(info["version"], manifest["version"])
        self.assertIsInstance(info["catalog_listed"], bool)
        self.assertTrue(info["highlights_sv"])
        self.assertEqual(len({p["id"] for p in info["products"]}), len(info["products"]))

    def test_release_faq_has_unique_plain_text_entries(self):
        info = json.loads((ROOT / "website/release-info.json").read_text("utf-8"))
        faq = info["faq_sv"]
        self.assertTrue(1 <= len(faq) <= 20)
        self.assertEqual(len({item["question"] for item in faq}), len(faq))
        for item in faq:
            self.assertEqual(set(item), {"question", "answer"})
            for field, limit in (("question", 250), ("answer", 1500)):
                value = item[field]
                self.assertTrue(value.strip())
                self.assertLessEqual(len(value.encode("utf-8")), limit)
                self.assertNotRegex(value, r"[<>\x00-\x1f\x7f]")
        discovery = next(item for item in faq if "ny Locus-Home-enhet" in item["question"])
        self.assertIn("normalt inom 15 minuter", discovery["answer"])
        self.assertIn("Ladda om (Reload)", discovery["answer"])
        self.assertIn("1.0.3", discovery["answer"])

    def test_bundled_baseline_stays_initial_release(self):
        baseline = json.loads((build_plugin.SOURCE / "baseline.json").read_text("utf-8"))
        self.assertEqual(baseline["version"], "1.0.0")
        self.assertFalse(baseline["catalog_listed"])

    def test_plugin_archive_is_installable_and_public_only(self):
        with tempfile.TemporaryDirectory() as output:
            target = build_plugin.build(output)
            with ZipFile(target) as archive:
                expected = {f"{build_plugin.SLUG}/{name}" for name in build_plugin.FILES}
                self.assertEqual(set(archive.namelist()), expected)
                self.assertEqual(len(archive.namelist()), len(expected))
                self.assertIsNone(archive.testzip())
                for name, path in build_plugin.FILES.items():
                    self.assertEqual(
                        archive.read(f"{build_plugin.SLUG}/{name}"), path.read_bytes()
                    )
            with self.assertRaises(FileExistsError):
                build_plugin.build(output)
