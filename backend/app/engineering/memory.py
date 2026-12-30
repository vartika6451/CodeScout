"""Version-aware memory records bound to a commit SHA, invalidated when files change."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


def file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@dataclass
class MemoryRecord:
    key: str
    value: str
    commit_sha: str
    file_hashes: dict[str, str] = field(default_factory=dict)  # path -> hash it depended on
    valid: bool = True
    invalidated_reason: str = ""


class MemoryStore:
    def __init__(self) -> None:
        self._records: dict[tuple[str, str], MemoryRecord] = {}

    def put(self, key: str, value: str, commit_sha: str, files: dict[str, bytes] | None = None) -> MemoryRecord:
        rec = MemoryRecord(key, value, commit_sha, {p: file_hash(c) for p, c in (files or {}).items()})
        self._records[(commit_sha, key)] = rec
        return rec

    def get(self, key: str, commit_sha: str) -> MemoryRecord | None:
        """Only returns valid records for exactly the requested commit."""
        rec = self._records.get((commit_sha, key))
        return rec if rec and rec.valid else None

    def invalidate_changed(self, commit_sha: str, current_files: dict[str, bytes]) -> list[str]:
        """Invalidate records at commit_sha whose dependent files changed or were removed."""
        out = []
        for (sha, key), rec in self._records.items():
            if sha != commit_sha or not rec.valid:
                continue
            for path, h in rec.file_hashes.items():
                if path not in current_files or file_hash(current_files[path]) != h:
                    rec.valid, rec.invalidated_reason = False, f"changed: {path}"
                    out.append(key)
                    break
        return out

    def invalidate_other_commits(self, head_sha: str) -> list[str]:
        out = []
        for (sha, key), rec in self._records.items():
            if sha != head_sha and rec.valid:
                rec.valid, rec.invalidated_reason = False, f"superseded by {head_sha[:12]}"
                out.append(key)
        return out
