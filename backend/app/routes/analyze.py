import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from app.rag.vector_store import (
    delete_repository_chunks,
    store_chunks,
)

from app.services.github_service import (
    get_repository,
    get_repository_tree,
    get_file_content,
)

from app.services.file_filter import should_analyze_file

from app.rag.chunker import chunk_code
from app.rag.embeddings import create_embeddings
from app.rag.vector_store import store_chunks

from app.auth.crypto import CipherError
from app.auth.deps import client_ip, get_current_user
from app.auth.service import runtime


router = APIRouter()
logger = logging.getLogger(__name__)


class AnalyzeInputError(Exception):
    """Validation problem safe to show to the client."""


class AnalyzeRequest(BaseModel):
    repo_url: str


@router.post("/analyze")
async def analyze_repository(
    request: AnalyzeRequest,
    http_request: Request,
    user=Depends(get_current_user),
):

    user_id = user["id"]
    github_token = None
    encrypted = runtime.store.get_encrypted_token(user_id)
    if encrypted:
        try:
            github_token = runtime.cipher.decrypt(encrypted)
        except CipherError:
            logger.warning("Could not decrypt stored GitHub token for user %s", user_id)
            github_token = None  # fall back to public access

    try:
        # -----------------------------------
        # 1. Extract owner and repository name
        # -----------------------------------

        parts = request.repo_url.rstrip("/").split("/")

        if len(parts) < 2:
            raise AnalyzeInputError("Invalid GitHub repository URL")

        owner = parts[-2]
        repo = parts[-1]

        repository_name = f"{owner}/{repo}"


        # -----------------------------------
        # 2. Get repository information
        # -----------------------------------

        repository = await get_repository(owner, repo, github_token)


        # -----------------------------------
        # 3. Get repository file tree
        # -----------------------------------

        tree = await get_repository_tree(owner, repo, github_token)


        # -----------------------------------
        # 4. Filter files
        # -----------------------------------

        files = [
            item["path"]
            for item in tree["tree"]
            if item["type"] == "blob"
            and should_analyze_file(item["path"])
        ]


        # -----------------------------------
        # 5. Fetch and chunk source code
        # -----------------------------------

        source_chunks = []

        for path in files:

            try:
                content = await get_file_content(
                    owner,
                    repo,
                    path,
                    github_token,
                )

                chunks = chunk_code(
                    path,
                    content
                )

                source_chunks.extend(chunks)

            except Exception as e:
                print(
                    f"Skipping {path}: {e}"
                )
                continue


        # -----------------------------------
        # 6. Make sure we have chunks
        # -----------------------------------

        if not source_chunks:
            raise AnalyzeInputError(
                "No analyzable source code found"
            )


        # -----------------------------------
        # 7. Generate embeddings
        # -----------------------------------

        texts = [
            chunk["content"]
            for chunk in source_chunks
        ]

        embeddings = create_embeddings(texts)

        delete_repository_chunks(user_id, repository_name)


        # -----------------------------------
        # 8. Store chunks + embeddings
        # -----------------------------------

        store_chunks(
            user_id=user_id,
            repository=repository_name,
            chunks=source_chunks,
            embeddings=embeddings,
        )

        runtime.store.record_audit(
            "analyze",
            user_id=user_id,
            repository=repository_name,
            ip=client_ip(http_request),
        )

        # -----------------------------------
        # 9. Return analysis information
        # -----------------------------------

        return {
            "message": "Repository analyzed successfully",
            "repository": repository["name"],
            "owner": repository["owner"]["login"],
            "language": repository["language"],
            "stars": repository["stargazers_count"],
            "total_files": len(files),
            "total_chunks": len(source_chunks),
            "embeddings_created": len(embeddings),
        }


    except AnalyzeInputError as e:
        # Our own validation messages (bad URL, nothing to analyze)
        raise HTTPException(status_code=400, detail=str(e))

    except Exception:
        logger.exception("Repository analysis failed")
        raise HTTPException(
            status_code=502,
            detail="Repository analysis failed. Check the repository URL and try again.",
        )
