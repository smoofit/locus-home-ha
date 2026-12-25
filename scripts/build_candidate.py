"""Build a local installation archive with an exact runtime file allowlist."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = Path("custom_components/locus_home")
# New runtime files must be deliberately added here after review.
FILES = (
    "__init__.py",
    "api.py",
    "auth.py",
    "brand/icon.png",
    "brand/icon@2x.png",
    "config_flow.py",
    "const.py",
    "device_mapping.py",
    "device_store.py",
    "environment.py",
    "light.py",
    "manifest.json",
    "mqtt_client.py",
    "protocol.py",
    "strings.json",
    "switch.py",
    "translations/en.json",
)


def validate_release_metadata(expected_version):
    """Check that the requested version, release notes and metadata agree."""
    manifest = json.loads((ROOT / COMPONENT / "manifest.json").read_text(
        encoding="utf-8"
    ))
    version = manifest["version"]
    if not isinstance(version, str) or not re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+(?:[.-][A-Za-z0-9]+)*", version
    ):
        raise ValueError("Invalid manifest version")
    if version != expected_version:
        raise ValueError("Requested version differs from manifest.json")
    if manifest["domain"] != COMPONENT.name:
        raise ValueError("Integration domain does not match the folder")
    for key in ("name", "documentation", "issue_tracker", "codeowners"):
        if not manifest.get(key):
            raise ValueError(f"Missing integration manifest field: {key}")
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    if hacs.get("name") != manifest["name"]:
        raise ValueError("HACS name differs from the integration name")
    if hacs.get("content_in_root", False) or hacs.get("zip_release", False):
        raise ValueError("Expected standard repository layout, not a zip release")
    notes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## (\S+)(?:\s|$)", notes, re.MULTILINE)
    if headings.count(version) != 1:
        raise ValueError("Expected exactly one release-notes section for this version")

    # Also verifies the website version and the embedded approved banner.
    subprocess.run(
        [sys.executable, str(ROOT / "website/sync.py"), "--check"],
        cwd=ROOT, check=True,
    )
    return version


def archive_files():
    expected = {str(COMPONENT / name) for name in FILES}
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", str(COMPONENT)], cwd=ROOT
    ).decode().split("\0")
    if set(filter(None, tracked)) != expected:
        # Never report file contents or unapproved filenames in automation logs.
        raise ValueError("Tracked integration files differ from the approved list")
    return sorted(expected)


def build_candidate(expected_version, output_directory):
    """Return a ZIP for private testing with an exact runtime file allowlist."""
    version = validate_release_metadata(expected_version)
    paths = archive_files()
    directory = Path(output_directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"locus-home-{version}-candidate.zip"
    payloads = []
    for path in paths:
        source = ROOT / path
        if not source.is_file() or source.is_symlink() or source.resolve() != source:
            raise ValueError("Unexpected integration file type or path")
        payloads.append((path, source.read_bytes()))
    # Exclusive creation prevents accidentally replacing an earlier candidate.
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as archive:
        for path, contents in payloads:
            info = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, contents)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="Exact manifest version")
    parser.add_argument("--output", required=True, help="Local output directory")
    args = parser.parse_args()
    target = build_candidate(args.version, args.output)
    print(f"Built installation candidate: {target.name}")


if __name__ == "__main__":
    main()
