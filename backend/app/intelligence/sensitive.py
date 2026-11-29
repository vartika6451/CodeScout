"""Detect sensitive files by path and secret-like content."""

import fnmatch
import re
from pathlib import PurePosixPath

_NAME_PATTERNS = [
    ".env",
    ".env.*",
    "*.env",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_rsa.*",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials",
    "credentials.*",
    "*secret*",
    ".netrc",
    ".npmrc",
    ".pgpass",
]

# Template files that are meant to be committed.
_SAFE_SUFFIXES = (".example", ".sample", ".template")

_CONTENT_PATTERNS = {
    "private_key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "generic_secret_assignment": re.compile(
        r"""(?ix)\b(?:api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*["'][A-Za-z0-9_\-/+=]{16,}["']"""
    ),
}


def is_sensitive_path(path: str) -> bool:
    """Return True if the path looks like it holds secrets."""
    parts = PurePosixPath(path.replace("\\", "/")).parts
    if not parts:
        return False
    name = parts[-1].lower()
    if name.endswith(_SAFE_SUFFIXES):
        return False
    if any(p.lower() in {".ssh", ".aws", ".gnupg"} for p in parts[:-1]):
        return True
    return any(fnmatch.fnmatch(name, pat) for pat in _NAME_PATTERNS)


def find_secret_patterns(content: str) -> list[str]:
    """Return names of secret patterns found in content (values are never returned)."""
    return [name for name, rx in _CONTENT_PATTERNS.items() if rx.search(content)]


def contains_secrets(content: str) -> bool:
    return bool(find_secret_patterns(content))
