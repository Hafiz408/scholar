"""Vector retriever — cosine similarity search against knowledge_chunks in pgvector.

Implements RETR-04: embed the query via OpenAI-compatible client, then run a
cosine similarity SQL query filtered to the provided source_ids.

Returns a list of RetrievedChunk sorted by similarity (highest first).
Returns [] on empty source_ids or any failure.
"""
import asyncio
from app.core.logging import get_logger

import numpy as np
import psycopg2
from pgvector.psycopg2 import register_vector
from openai import OpenAI

from app.config import settings
from app.models.schemas import RetrievedChunk

logger = get_logger(__name__)

# The closest passages overall, plus the best two of each book so that a question spanning
# several books isn't answered from only one.
# ponytail: exact scan, fine to ~100k chunks; add an HNSW index and drop the window if slower
_VECTOR_SEARCH_SQL = """
    SELECT source_id, source_title, content, page_number, 1 - distance
    FROM (
        SELECT *, row_number() OVER (ORDER BY distance) AS overall,
               row_number() OVER (PARTITION BY source_id ORDER BY distance) AS in_book
        FROM (
            SELECT source_id, source_title, content, page_number,
                   embedding <=> %s AS distance
            FROM knowledge_chunks WHERE source_id = ANY(%s)
        ) scored
    ) ranked
    WHERE overall <= %s OR in_book <= 2
    ORDER BY distance
    LIMIT %s
"""

# Passages sharing the question's rarest words. Embeddings blur names and technical terms,
# but a word (or combination of words) found in only a few passages is strong evidence.
# Dots become spaces, or Postgres would index a name like Heap.replace as one word.
_KEYWORD_SQL = """
    WITH chunks AS (
        SELECT source_id, source_title, content, page_number,
               to_tsvector('english', replace(content, '.', ' ')) AS words,
               embedding <=> %s AS distance
        FROM knowledge_chunks WHERE source_id = ANY(%s)
    ), hits AS (
        SELECT term, chunks.*, count(*) OVER (PARTITION BY term) AS uses
        FROM unnest(tsvector_to_array(to_tsvector('english', replace(%s, '.', ' ')))) AS term
        JOIN chunks ON words @@ quote_literal(term)::tsquery
    )
    SELECT source_id, source_title, content, page_number, 0.9
    FROM hits GROUP BY source_id, source_title, content, page_number, distance
    ORDER BY sum(1.0 / uses) DESC, distance LIMIT 8
"""


def _get_embedding_client() -> OpenAI:
    """Build an OpenAI-compatible client for embeddings from settings."""
    return OpenAI(
        api_key=settings.embedding_api_key or settings.openai_api_key or "none",
        base_url=settings.embedding_base_url or None,
    )


def embed_query(query: str) -> list:
    """Embed a single query string using the configured embedding model.

    Args:
        query: The natural language query to embed.

    Returns:
        List of floats representing the embedding vector.
    """
    client = _get_embedding_client()
    resp = client.embeddings.create(
        input=[query],
        model=settings.embedding_model,
    )
    return resp.data[0].embedding


def _vector_search_sync(keywords: str, query_embedding: list, source_ids: list, top_k: int) -> list:
    """Return (source_id, source_title, content, page_number, score) rows, best first."""
    conn = psycopg2.connect(settings.database_url)
    register_vector(conn)
    try:
        with conn.cursor() as cur:
            vector = np.array(query_embedding)
            cur.execute(_KEYWORD_SQL, (vector, source_ids, keywords))
            rows = cur.fetchall()
            cur.execute(
                _VECTOR_SEARCH_SQL, (vector, source_ids, top_k, top_k + 8)
            )
            rows += cur.fetchall()
    finally:
        conn.close()
    # Keep the first of any passage found both ways.
    return list({(r[0], r[3], r[2]): r for r in reversed(rows)}.values())[::-1]


async def vector_search(
    query: str,
    source_ids: list,
    top_k: int = 5,
    keywords: str = "",
) -> list:
    """Embed query and run cosine similarity search against knowledge_chunks.

    Implements RETR-04:
    1. Embed query string.
    2. Run SQL cosine similarity search filtered to source_ids.
    3. Map result rows to RetrievedChunk list.

    Args:
        query: Natural language query.
        source_ids: List of knowledge source UUID strings to search within.
        top_k: Maximum number of chunks to return.

    Returns:
        List of RetrievedChunk sorted by cosine similarity (highest first).
        Returns [] if source_ids is empty or on any error.
    """
    if not source_ids:
        return []

    try:
        query_embedding = await asyncio.to_thread(embed_query, query)
        rows = await asyncio.to_thread(
            _vector_search_sync, keywords or query, query_embedding, source_ids, top_k
        )
        return [
            RetrievedChunk(
                source_id=row[0],
                source_title=row[1],
                content=row[2],
                page_number=row[3],
                relevance_score=float(row[4]),
                retrieval_method="vector",
            )
            for row in rows
        ]
    except Exception:
        logger.exception("vector_search failed for source_ids=%s", source_ids)
        return []
