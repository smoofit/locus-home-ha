"""Check Marketplace metadata and candidate archive contents offline."""
import json
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts import build_candidate


class DistributionTests(unittest.TestCase):
    def setUp(self):
        manifest_file = (
            build_candidate.ROOT / build_candidate.COMPONENT / "manifest.json"
        )
        self.version = json.loads(manifest_file.read_text(encoding="utf-8"))["version"]

    def test_release_metadata(self):
        self.assertEqual(
            self.version, build_candidate.validate_release_metadata(self.version)
        )

    def test_version_mismatch_is_rejected(self):
        with TemporaryDirectory() as output:
            with self.assertRaisesRegex(ValueError, "differs from manifest"):
                build_candidate.build_candidate("999.999.999", output)

    def test_candidate_contains_only_reviewed_runtime_files(self):
        with TemporaryDirectory() as output:
            target = build_candidate.build_candidate(self.version, output)
            self.assertEqual(
                target.name, f"locus-home-{self.version}-candidate.zip"
            )
            with ZipFile(target) as archive:
                expected = {
                    str(build_candidate.COMPONENT / name)
                    for name in build_candidate.FILES
                }
                self.assertEqual(set(archive.namelist()), expected)
                self.assertEqual(len(archive.namelist()), len(expected))
                self.assertIsNone(archive.testzip())
                for path in expected:
                    self.assertEqual(
                        archive.read(path),
                        (build_candidate.ROOT / path).read_bytes(),
                    )
            with self.assertRaises(FileExistsError):
                build_candidate.build_candidate(self.version, output)
