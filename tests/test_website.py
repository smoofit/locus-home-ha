"""Check the self-contained landing page stays in sync with the integration."""
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WebsiteTests(unittest.TestCase):
    def test_version_and_banner_are_current(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "website/sync.py"), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode, 0,
            "Landing page is out of sync; run python website/sync.py",
        )
