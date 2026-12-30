"""Restrict client-supplied repository paths to a per-user workspace."""

from pathlib import Path
from typing import Optional


class RepoPathError(ValueError):
    """The requested repo_path is not allowed."""


def resolve_user_repo_path(
    workspace_root: str, user_id: int, repo_path: Optional[str]
) -> Optional[str]:
    """Return a resolved path under <workspace_root>/<user_id>, or None.

    None means no path was requested (callers keep their default). Any path
    outside the user's root (absolute, '..', or symlink escape) is rejected.
    """
    if repo_path is None or not repo_path.strip():
        return None
    if not workspace_root:
        raise RepoPathError("repo_path is not enabled")
    if "\0" in repo_path:
        raise RepoPathError("invalid repo_path")
    user_root = (Path(workspace_root) / str(int(user_id))).resolve()
    candidate = (user_root / repo_path).resolve()
    if candidate != user_root and user_root not in candidate.parents:
        raise RepoPathError("repo_path is outside the allowed workspace")
    return str(candidate)
