"""Build the WordPress ZIP; package only approved public website artifacts."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
SLUG = "locus-home-ha-website"
SOURCE = ROOT / "website/wordpress" / SLUG
FILES = {
    "locus-home-ha-website.php": SOURCE / "locus-home-ha-website.php",
    "baseline.json": SOURCE / "baseline.json",
    "style.css": SOURCE / "style.css",
    "banner.webp": ROOT / "assets/locus-home-banner.webp",
    "LICENSE": ROOT / "LICENSE",
    "README.md": ROOT / "website/wordpress/README.md",
}


def build(output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{SLUG}.zip"
    with ZipFile(target, "x", ZIP_DEFLATED) as archive:
        for name, path in FILES.items():
            entry = ZipInfo(f"{SLUG}/{name}", date_time=(2020, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes())
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(ROOT / "dist"))
    print(build(parser.parse_args().output_dir))
