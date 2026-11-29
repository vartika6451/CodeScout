from app.auth import tenancy
from app.services.database import get_connection


def delete_repository_chunks(user_id: int, repository: str):
    query = tenancy.delete_repository(user_id, repository)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query.sql, query.params)

        connection.commit()


def user_has_repository(user_id: int, repository: str) -> bool:
    query = tenancy.repository_exists(user_id, repository)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query.sql, query.params)
            return cursor.fetchone() is not None


def list_user_repositories(user_id: int) -> list[dict]:
    query = tenancy.list_repositories(user_id)
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query.sql, query.params)
            rows = cursor.fetchall()

    return [
        {"repository": r[0], "total_chunks": r[1], "total_files": r[2]}
        for r in rows
    ]


def store_chunks(
    user_id: int,
    repository: str,
    chunks: list[dict],
    embeddings: list[list[float]],
):
    if len(chunks) != len(embeddings):
        raise ValueError(
            "Number of chunks must match number of embeddings"
        )

    with get_connection() as connection:
        with connection.cursor() as cursor:

            for chunk, embedding in zip(chunks, embeddings):
                query = tenancy.insert_chunk(
                    user_id,
                    repository,
                    chunk["file_path"],
                    chunk["content"],
                    chunk["chunk_index"],
                    embedding,
                )
                cursor.execute(query.sql, query.params)

        connection.commit()
