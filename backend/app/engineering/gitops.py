"""Git operations via subprocess argv lists. Refuses default branches and force pushes."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

PROTECTED_BRANCHES = {"main", "master", "develop", "trunk"}
_BRANCH_RE = re.compile(r"^codescout/[a-z0-9]+(?:-[a-z0-9]+)*-\d{4}-\d{3}$")


class GitOpsError(Exception):
    pass


def slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:max_len].strip("-")
    return slug or "change"


def make_branch_name(description: str, year: int, number: int) -> str:
    if not (1 <= number <= 999):
        raise GitOpsError("sequence number must be 1..999")
    return f"codescout/{slugify(description)}-{year:04d}-{number:03d}"


def validate_branch_name(name: str) -> None:
    if name in PROTECTED_BRANCHES:
        raise GitOpsError(f"refusing to operate on protected branch {name}")
    if not _BRANCH_RE.match(name):
        raise GitOpsError(f"branch name does not match codescout/<slug>-<year>-<nnn>: {name}")


@dataclass
class CommitResult:
    sha: str
    branch: str
    base_sha: str
    rollback: str


class GitRepo:
    def __init__(self, path: str, default_branch: str = "main"):
        self.path = path
        self.default_branch = default_branch

    def _git(self, *args: str) -> str:
        proc = subprocess.run(["git", *args], cwd=self.path, capture_output=True,
                              text=True, shell=False, timeout=60)
        if proc.returncode != 0:
            raise GitOpsError(f"git {args[0]} failed: {proc.stderr.strip()}")
        return proc.stdout

    def current_branch(self) -> str:
        return self._git("rev-parse", "--abbrev-ref", "HEAD").strip()

    def head_sha(self) -> str:
        return self._git("rev-parse", "HEAD").strip()

    def _is_protected(self, name: str) -> bool:
        return name in PROTECTED_BRANCHES or name == self.default_branch

    def create_branch(self, name: str) -> str:
        validate_branch_name(name)
        if self._is_protected(name):
            raise GitOpsError(f"refusing to operate on default branch {name}")
        self._git("checkout", "-b", name)
        return name

    def diff(self, base: str | None = None) -> str:
        self._git("add", "-N", ".")
        return self._git("diff", base) if base else self._git("diff", "HEAD")

    def commit(self, message: str, paths: list[str] | None = None) -> CommitResult:
        branch = self.current_branch()
        if self._is_protected(branch):
            raise GitOpsError(f"refusing to commit on default branch {branch}")
        validate_branch_name(branch)
        base = self.head_sha()
        self._git("add", "--", *(paths or ["."]))
        self._git("commit", "-m", message)
        sha = self.head_sha()
        return CommitResult(sha, branch, base, rollback_instructions(branch, base, sha))

    def rollback(self, base_sha: str) -> None:
        """Reset the codescout branch to base_sha. Refuses protected branches."""
        branch = self.current_branch()
        if self._is_protected(branch):
            raise GitOpsError(f"refusing to roll back default branch {branch}")
        self._git("reset", "--hard", base_sha)

    def push_args(self, branch: str, force: bool = False) -> list[str]:
        """Return the argv for pushing. Force pushes and protected branches are refused."""
        if force:
            raise GitOpsError("force push is not allowed")
        if self._is_protected(branch):
            raise GitOpsError(f"refusing to push default branch {branch}")
        validate_branch_name(branch)
        return ["git", "push", "origin", branch]


def rollback_instructions(branch: str, base_sha: str, commit_sha: str) -> str:
    return (f"To undo commit {commit_sha[:12]} on {branch}: git revert {commit_sha} "
            f"(keeps history), or on the unpushed branch: git reset --hard {base_sha}. "
            f"To discard the branch: git checkout <default> && git branch -D {branch}.")
