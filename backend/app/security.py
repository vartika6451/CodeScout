"""Input validation helpers for untrusted request data.

Kept free of third-party imports so they can be unit-tested anywhere.
"""

import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]

# GitHub owner: alphanumerics and single hyphens. Repo: alphanumerics, '-', '_', '.'
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_GITHUB_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s?#]+)/?(?:[?#].*)?$"
)


def get_allowed_origins() -> List[str]:
    """CORS origins from CORS_ALLOWED_ORIGINS (comma separated), else localhost defaults.

    A bare "*" is ignored: browsers reject it together with credentials, and it
    would let any website call this API.
    """
    raw = os.getenv("CORS_ALLOWED_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    origins = [o for o in origins if o != "*"]
    return origins or list(DEFAULT_CORS_ORIGINS)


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


def resolve_repo_path(
    repo_path: Optional[str], allowed_root: Optional[str] = None
) -> Optional[str]:
    """Validate a user-supplied local checkout path for the investigation agent.

    The agent reads files and runs tests inside this path, so it must not be an
    arbitrary location on the server. When INVESTIGATION_ROOT_DIR (or
    ``allowed_root``) is set, the path must resolve inside it (symlinks and ``..``
    are resolved first). When it is not set, custom paths are rejected and the
    agent falls back to its default repository.
    """
    if repo_path is None or not repo_path.strip():
        return None

    root = allowed_root or os.getenv("INVESTIGATION_ROOT_DIR")
    if not root:
        raise ValueError(
            "Custom repo_path is disabled. Set INVESTIGATION_ROOT_DIR on the server "
            "to allow investigating checkouts under that directory."
        )

    root_resolved = Path(root).expanduser().resolve()
    candidate = Path(repo_path).expanduser()
    if not candidate.is_absolute():
        candidate = root_resolved / candidate
    candidate = candidate.resolve()

    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError("repo_path must be inside the configured investigation root")
    if not candidate.is_dir():
        raise ValueError("repo_path does not exist or is not a directory")

    return str(candidate)
