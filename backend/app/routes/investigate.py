from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.agents.investigation import bug_investigation_graph
from app.auth.deps import get_current_user, require_repository

router = APIRouter()


class InvestigateRequest(BaseModel):
    repository: str
    bug_report: str
    repo_path: Optional[str] = None


@router.post("/investigate")
async def investigate_bug(
    request: InvestigateRequest,
    http_request: Request,
    user=Depends(get_current_user),
):
    """Investigates a reported bug systematically using CodeGraph and RAG evidence."""
    require_repository(user, request.repository, http_request)
    try:
        initial_state = {
            "bug_report": request.bug_report,
            "repository": request.repository,
            "user_id": user["id"],
            "repo_path": request.repo_path,
        }

        result = bug_investigation_graph.invoke(initial_state)
        return result.get("final_report", {})

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e),
        )
