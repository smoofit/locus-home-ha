"""Keep the standalone marketing page in sync with approved assets/version."""
import argparse
import base64
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "website/index.html"


def synchronized_page():
    version = json.loads(
        (ROOT / "custom_components/locus_home/manifest.json").read_text(
            encoding="utf-8"
        )
    )["version"]
    if not re.fullmatch(r"[0-9A-Za-z.+-]+", version):
        raise ValueError("Invalid integration version")
    banner = base64.b64encode(
        (ROOT / "assets/locus-home-banner.webp").read_bytes()
    ).decode("ascii")
    source = PAGE.read_text(encoding="utf-8")
    page, versions = re.subn(
        r'(<span id="integration-version">)v[^<]+(</span>)',
        lambda match: f"{match[1]}v{version}{match[2]}",
        source,
    )
    page, images = re.subn(
        r'(<!-- BEGIN BRAND IMAGE \(managed by website/sync\.py\) -->\s*<img src=")[^"]+(")',
        lambda match: f"{match[1]}data:image/webp;base64,{banner}{match[2]}",
        page,
    )
    if versions != 1 or images != 1:
        raise ValueError("Expected exactly one managed version and banner")
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check without writing")
    args = parser.parse_args()
    page = synchronized_page()
    if args.check:
        if page != PAGE.read_text(encoding="utf-8"):
            parser.exit(1, "Website is out of sync. Run python website/sync.py\n")
    else:
        PAGE.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
