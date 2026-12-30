from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.deps import client_ip, get_current_user, require_repository
from app.auth.service import runtime
from app.rag.vector_store import (
    delete_repository_chunks,
    list_user_repositories,
)

router = APIRouter()


@router.get("/repositories")
async def list_repositories(user=Depends(get_current_user)):
    """
    List the current user's indexed repositories with chunk and file counts.
    """
    try:
        return {"repositories": list_user_repositories(user["id"])}

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch repositories: {str(e)}",
        )


@router.delete("/repositories/{owner}/{repo}")
async def delete_repository(
    owner: str,
    repo: str,
    request: Request,
    user=Depends(get_current_user),
):
    """
    Delete the current user's indexed chunks for a given repository.
    """
    repository_name = f"{owner}/{repo}"
    require_repository(user, repository_name, request)
    try:
        delete_repository_chunks(user["id"], repository_name)
        runtime.store.record_audit(
            "delete",
            user_id=user["id"],
            repository=repository_name,
            ip=client_ip(request),
        )
        return {
            "message": f"Successfully deleted vectors for repository '{repository_name}'",
            "repository": repository_name,
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete repository chunks: {str(e)}",
        )
