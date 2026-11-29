from app.auth import tenancy
from app.services.database import get_connection


def search_similar_chunks(
    user_id: int,
    repository: str,
    query_embedding: list[float],
    limit: int = 5,
):
    query = tenancy.search_similar(user_id, repository, query_embedding, limit)

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query.sql, query.params)
            rows = cursor.fetchall()

    return [
        {
            "file_path": row[0],
            "content": row[1],
            "chunk_index": row[2],
            "similarity": float(row[3]),
        }
        for row in rows
    ]
