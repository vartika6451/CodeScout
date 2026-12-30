"""Size limits for files and repositories."""

from dataclasses import dataclass

MAX_FILE_BYTES = 1_000_000
MAX_REPO_BYTES = 200_000_000
MAX_FILE_COUNT = 5_000


@dataclass(frozen=True)
class LimitResult:
    allowed: bool
    reason: str = ""


def check_file_size(size_bytes: int, max_bytes: int = MAX_FILE_BYTES) -> LimitResult:
    if size_bytes < 0:
        return LimitResult(False, "invalid size")
    if size_bytes > max_bytes:
        return LimitResult(False, f"file is {size_bytes} bytes, limit is {max_bytes}")
    return LimitResult(True)


def check_repo_size(
    total_bytes: int,
    file_count: int,
    max_bytes: int = MAX_REPO_BYTES,
    max_files: int = MAX_FILE_COUNT,
) -> LimitResult:
    if total_bytes > max_bytes:
        return LimitResult(False, f"repository is {total_bytes} bytes, limit is {max_bytes}")
    if file_count > max_files:
        return LimitResult(False, f"repository has {file_count} files, limit is {max_files}")
    return LimitResult(True)
