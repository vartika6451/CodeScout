"""Obtain a real checkout to scan: a local path under a configured root, or a shallow clone.

Nothing here runs repository code. Git is invoked with an argv list (shell=False), hooks and
LFS filters disabled, submodules not fetched, a scrubbed environment and a timeout.
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
import tempfile
from typing import Callable, Iterator, Optional

NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
SKIP_DIRS = {".git"}

MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_FILE_COUNT = 20000
MAX_FILE_BYTES = 1024 * 1024  # larger files are not read by built-in rules
CLONE_TIMEOUT = 120

ENV_ROOT = "SECURITY_SCAN_ROOT_DIR"
ENV_ALLOW_CLONE = "SECURITY_ALLOW_CLONE"


class CheckoutError(Exception):
    """Raised with an HTTP-style status so the route can map it directly."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def validate_repo_name(owner: str, repo: str) -> None:
    for part in (owner, repo):
        if not NAME_RE.match(part or "") or part in (".", "..") or part.endswith(".git"):
            raise CheckoutError(400, "Invalid repository name")


def github_url(owner: str, repo: str) -> str:
    return f"https://github.com/{owner}/{repo}.git"


def resolve_local(owner: str, repo: str, root: Optional[str] = None) -> Optional[str]:
    """Return the real path of root/owner/repo, or None if it does not exist.

    Returns None when SECURITY_SCAN_ROOT_DIR is unset (local scanning disabled). A path that
    resolves outside the root (traversal or symlink escape) raises CheckoutError(400).
    """
    validate_repo_name(owner, repo)
    root = root if root is not None else os.environ.get(ENV_ROOT, "")
    if not root:
        return None
    real_root = os.path.realpath(root)
    candidate = os.path.join(real_root, owner, repo)
    if not os.path.lexists(candidate):
        return None
    real = os.path.realpath(candidate)
    if os.path.commonpath([real_root, real]) != real_root or real == real_root:
        raise CheckoutError(400, "Repository path escapes the configured scan root")
    if not os.path.isdir(real):
        return None
    return real


def _inside(root: str, path: str) -> bool:
    real = os.path.realpath(path)
    return os.path.commonpath([root, real]) == root


def enforce_limits(root: str, max_bytes: int = MAX_TOTAL_BYTES, max_files: int = MAX_FILE_COUNT,
                   max_file_bytes: Optional[int] = None, remove_escaping_symlinks: bool = False) -> None:
    """Reject checkouts that are too large and handle symlinks that leave the checkout.

    max_file_bytes, when set, makes any single larger file a rejection (clone cap).
    Symlinks are never counted or followed; escaping ones are removed (clone) or rejected.
    """
    real_root = os.path.realpath(root)
    total = count = 0
    for dirpath, dirnames, filenames in os.walk(real_root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in list(dirnames) + filenames:
            path = os.path.join(dirpath, name)
            if os.path.islink(path):
                if _inside(real_root, path):
                    continue
                if remove_escaping_symlinks:
                    os.unlink(path)
                    continue
                raise CheckoutError(400, "Checkout contains a symlink that escapes the repository")
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            size = os.path.getsize(path)
            count += 1
            total += size
            if max_file_bytes is not None and size > max_file_bytes:
                raise CheckoutError(413, f"Repository contains a file larger than {max_file_bytes} bytes")
            if count > max_files:
                raise CheckoutError(413, f"Repository has more than {max_files} files")
            if total > max_bytes:
                raise CheckoutError(413, f"Repository is larger than {max_bytes} bytes")


def clone_argv(url: str, dest: str, allow_file_protocol: bool = False) -> list:
    argv = [
        "git",
        "-c", "core.hooksPath=/dev/null",
        "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false",
        "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
    ]
    if allow_file_protocol:  # test seam only; never enabled by the route
        argv += ["-c", "protocol.file.allow=always"]
    argv += ["clone", "--depth", "1", "--no-tags", "--single-branch",
             "--no-recurse-submodules", "--", url, dest]
    return argv


def _clone_env(home: str) -> dict:
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home,
            "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C"}


@contextlib.contextmanager
def shallow_clone(url: str, timeout: int = CLONE_TIMEOUT, allow_file_protocol: bool = False,
                  max_bytes: int = MAX_TOTAL_BYTES, max_files: int = MAX_FILE_COUNT,
                  max_file_bytes: int = 50 * 1024 * 1024,
                  runner: Callable = subprocess.run) -> Iterator[str]:
    """Clone url into a temp dir, yield the checkout path, always delete the temp dir."""
    with tempfile.TemporaryDirectory(prefix="codescout-clone-") as tmp:
        dest = os.path.join(tmp, "repo")
        home = os.path.join(tmp, "home")
        os.mkdir(home)
        try:
            proc = runner(clone_argv(url, dest, allow_file_protocol), capture_output=True, text=True,
                          timeout=timeout, shell=False, env=_clone_env(home), cwd=tmp)
        except subprocess.TimeoutExpired:
            raise CheckoutError(504, f"git clone timed out after {timeout}s")
        except OSError as exc:
            raise CheckoutError(500, f"git is not available: {exc}")
        if proc.returncode != 0:
            raise CheckoutError(502, "git clone failed (repository missing, private, or unreachable)")
        enforce_limits(dest, max_bytes, max_files, max_file_bytes, remove_escaping_symlinks=True)
        yield dest


@contextlib.contextmanager
def open_checkout(owner: str, repo: str, allow_clone: Optional[bool] = None,
                  root: Optional[str] = None, url_builder: Callable = github_url,
                  **clone_kwargs) -> Iterator[str]:
    """Yield a checkout path: local root first, then a clone if explicitly enabled."""
    validate_repo_name(owner, repo)
    local = resolve_local(owner, repo, root)
    if local is not None:
        enforce_limits(local)
        yield local
        return
    if allow_clone is None:
        allow_clone = os.environ.get(ENV_ALLOW_CLONE) == "1"
    if not allow_clone:
        raise CheckoutError(
            404, f"No local checkout under {ENV_ROOT} and cloning is disabled (set {ENV_ALLOW_CLONE}=1)")
    with shallow_clone(url_builder(owner, repo), **clone_kwargs) as path:
        yield path
