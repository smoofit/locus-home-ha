"""Keep the standalone marketing page in sync with approved assets, version and FAQ."""
import argparse
import base64
from html import escape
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
    info = json.loads((ROOT / "website/release-info.json").read_text(encoding="utf-8"))
    faq = info["faq_sv"]
    faq_html = "\n".join(
        "      <article>\n"
        f"        <h3>{escape(item['question'])}</h3>\n"
        f"        <p>{escape(item['answer'])}</p>\n"
        "      </article>"
        for item in faq
    )
    page, faqs = re.subn(
        r'(<!-- BEGIN FAQ \(managed by website/sync\.py\) -->).*?(<!-- END FAQ -->)',
        lambda match: f"{match[1]}\n{faq_html}\n      {match[2]}",
        page,
        flags=re.DOTALL,
    )
    if versions != 1 or images != 1 or faqs != 1:
        raise ValueError("Expected exactly one managed version, banner and FAQ")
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
