"""SQL builders for every statement that touches code_chunks.

user_id is a required positional argument of each builder, and every
statement filters or sets user_id. Rows with NULL user_id (legacy) never
match, because `user_id = %s` is never true for NULL.
"""

from typing import NamedTuple, Sequence, Tuple


class Query(NamedTuple):
    kind: str
    sql: str
    params: Tuple


def _check_user_id(user_id) -> int:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("a valid user_id is required")
    return user_id


def insert_chunk(
    user_id: int,
    repository: str,
    file_path: str,
    content: str,
    chunk_index: int,
    embedding: Sequence[float],
) -> Query:
    _check_user_id(user_id)
    return Query(
        "insert",
        """
        INSERT INTO code_chunks
            (user_id, repository, file_path, content, chunk_index, embedding)
        VALUES (%s, %s, %s, %s, %s, %s::vector)
        """,
        (user_id, repository, file_path, content, chunk_index, str(list(embedding))),
    )


def delete_repository(user_id: int, repository: str) -> Query:
    _check_user_id(user_id)
    return Query(
        "delete",
        "DELETE FROM code_chunks WHERE user_id = %s AND repository = %s",
        (user_id, repository),
    )


def search_similar(
    user_id: int, repository: str, query_embedding: Sequence[float], limit: int
) -> Query:
    _check_user_id(user_id)
    emb = str(list(query_embedding))
    return Query(
        "search",
        """
        SELECT file_path, content, chunk_index,
               1 - (embedding <=> %s::vector) AS similarity
        FROM code_chunks
        WHERE user_id = %s AND repository = %s
        ORDER BY embedding <=> %s::vector
        LIMIT %s
        """,
        (emb, user_id, repository, emb, limit),
    )


def list_repositories(user_id: int) -> Query:
    _check_user_id(user_id)
    return Query(
        "list",
        """
        SELECT repository,
               COUNT(*) AS total_chunks,
               COUNT(DISTINCT file_path) AS total_files
        FROM code_chunks
        WHERE user_id = %s
        GROUP BY repository
        ORDER BY repository ASC
        """,
        (user_id,),
    )


def repository_exists(user_id: int, repository: str) -> Query:
    _check_user_id(user_id)
    return Query(
        "exists",
        """
        SELECT 1 FROM code_chunks
        WHERE user_id = %s AND repository = %s
        LIMIT 1
        """,
        (user_id, repository),
    )


def load_files(user_id: int, repository: str) -> Query:
    _check_user_id(user_id)
    return Query(
        "load",
        """
        SELECT file_path, content FROM code_chunks
        WHERE user_id = %s AND repository = %s
        ORDER BY file_path, chunk_index
        """,
        (user_id, repository),
    )
