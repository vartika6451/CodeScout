"""Input validation helpers for untrusted request data.

Kept free of third-party imports so they can be unit-tested anywhere.
"""

import re
from typing import Tuple

# GitHub owner: alphanumerics and single hyphens. Repo: alphanumerics, '-', '_', '.'
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_GITHUB_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s?#]+)/?(?:[?#].*)?$"
)


def parse_github_repo_url(repo_url: str) -> Tuple[str, str]:
    """Return (owner, repo) from a github.com URL, or raise ValueError."""
    if not isinstance(repo_url, str) or not repo_url.strip():
        raise ValueError("Repository URL is required")

    candidate = repo_url.strip()
    # Also accept the short "owner/repo" form
    if re.match(r"^[^/\s:]+/[^/\s]+$", candidate):
        candidate = f"https://github.com/{candidate}"

    match = _GITHUB_URL_RE.match(candidate)
    if not match:
        raise ValueError(
            "Invalid GitHub repository URL. Expected https://github.com/<owner>/<repo>"
        )

    owner, repo = match.group(1), match.group(2)
    if repo.endswith(".git"):
        repo = repo[: -len(".git")]

    if not _OWNER_RE.match(owner) or not _REPO_RE.match(repo) or repo in (".", ".."):
        raise ValueError("Invalid GitHub owner or repository name")

    return owner, repo
