"""Lightweight credential and configuration guard; never print matched values."""

from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLIENT_CONFIG = "custom_components/locus_home/environment.py"
FORBIDDEN_PATH = re.compile(
    r"(?:^|/)(?:\.storage|\.env(?:\.[^/]+)?|secrets\.ya?ml|home-assistant_v2\.db[^/]*)(?:/|$)"
    r"|(?:\.pem|\.key|\.p12|\.pfx|\.sqlite3?)$"
    r"|(?:firebase-adminsdk|service-account)[^/]*\.json$",
    re.IGNORECASE,
)
PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    "cloud access key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "repository token": re.compile(r"\b(?:ghp_|github_pat_|gho_|ghs_)[A-Za-z0-9_]{20,}\b"),
    "token-shaped value": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "service account key": re.compile(r'"private_key"\s*:\s*"[^"\n]{20,}'),
}
CLIENT_KEY = re.compile(r"\bAIza[A-Za-z0-9_-]{35}\b")


class RepositorySecurityTests(unittest.TestCase):
    def test_tracked_files_do_not_contain_common_credential_material(self):
        if not (ROOT / ".git").exists():
            self.skipTest("Repository metadata not available")
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        problems = []
        for name in names.decode().split("\0"):
            if not name:
                continue
            if FORBIDDEN_PATH.search(name):
                problems.append(f"{name}: credential/configuration file")
            path = ROOT / name
            if not path.is_file():
                continue
            try:
                contents = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for label, pattern in PATTERNS.items():
                if pattern.search(contents):
                    problems.append(f"{name}: {label}")
            clients = CLIENT_KEY.findall(contents)
            if clients and name != CLIENT_CONFIG:
                problems.append(f"{name}: client key outside environment configuration")
            if name == CLIENT_CONFIG and len(clients) != 1:
                problems.append(f"{name}: expected exactly one production client key")
        self.assertEqual(problems, [], "Review potential sensitive material (values omitted)")
