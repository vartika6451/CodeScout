import re

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.securityintel.checkout import CheckoutError, open_checkout
from app.securityintel.service import reassemble_chunks, scan_checkout, scan_files

router = APIRouter()

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def load_indexed_files(repository: str) -> dict:
    """Return {file_path: reassembled content} from the code_chunks table."""
    from app.services.database import get_connection  # imported lazily: needs DATABASE_URL

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT file_path, content FROM code_chunks "
                "WHERE repository = %s ORDER BY file_path, chunk_index",
                (repository,),
            )
            rows = cursor.fetchall()
    grouped: dict = {}
    for path, content in rows:
        grouped.setdefault(path, []).append(content)
    return {p: reassemble_chunks(c) for p, c in grouped.items()}


def _scan_checkout_blocking(owner: str, repo: str) -> dict:
    with open_checkout(owner, repo) as path:
        return scan_checkout(path)


@router.get("/security/{owner}/{repo}")
async def security_report(owner: str, repo: str, source: str = "indexed"):
    """Static security findings. Does not execute repository code.

    source=indexed (default) scans stored chunks; source=checkout scans a real checkout so
    external scanners can run (local path under SECURITY_SCAN_ROOT_DIR, or an opt-in clone).
    """
    repository = f"{owner}/{repo}"
    if not REPO_RE.match(repository):
        raise HTTPException(status_code=400, detail="Invalid repository name")
    if source not in ("indexed", "checkout"):
        raise HTTPException(status_code=400, detail="source must be 'indexed' or 'checkout'")
    if source == "checkout":
        try:
            report = await run_in_threadpool(_scan_checkout_blocking, owner, repo)
        except CheckoutError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Checkout scan failed: {e}")
        report["repository"] = repository
        return report
    try:
        files = load_indexed_files(repository)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load repository: {e}")
    if not files:
        raise HTTPException(status_code=404, detail="Repository is not indexed")
    report = scan_files(files, approximate_lines=True)
    report["repository"] = repository
    return report
