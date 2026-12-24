"""Hybrid retriever — merge PageIndex and vector results with weighted fusion.

Implements RETR-05:
- merge_results: takes turns between ranked lists, without repeats.
- retrieve: single public orchestrator that dispatches to the correct retriever
  based on classify_query output, running both concurrently in hybrid mode.
"""
import asyncio
import time
from itertools import zip_longest
from app.core.logging import get_logger

from sqlalchemy import select

from app.config import settings
from app.core.database import get_session
from app.models.db_models import KnowledgeSource
from app.models.schemas import RetrievedChunk, RetrievalResult
from app.retrieval.router import classify_query
from app.retrieval.pageindex_retriever import fetch_pageindex_chunks
from app.retrieval.vector_retriever import vector_search

logger = get_logger(__name__)


def merge_results(*ranked: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Take turns between ranked lists, dropping repeats, so that none crowds out another."""
    merged: dict[tuple, RetrievedChunk] = {}
    for c in (c for turn in zip_longest(*ranked) for c in turn if c):
        merged.setdefault((c.source_id, c.content), c)
    return list(merged.values())


async def _get_sources_with_pageindex(
    source_ids: list[str],
) -> list[tuple[str, str, str]]:
    """Query Postgres for (pageindex_doc_id, source_id, source_title) triples.

    Returns only sources that have a non-null pageindex_doc_id.

    Args:
        source_ids: List of knowledge source UUID strings.

    Returns:
        List of (doc_id, source_id, source_title) tuples.
    """
    if not source_ids:
        return []

    stmt = (
        select(KnowledgeSource.pageindex_doc_id, KnowledgeSource.id, KnowledgeSource.title)
        .where(
            KnowledgeSource.id.in_(source_ids),
            KnowledgeSource.pageindex_doc_id.is_not(None),
        )
    )
    async with get_session() as session:
        rows = (await session.execute(stmt)).mappings().all()

    return [(row["pageindex_doc_id"], row["id"], row["title"]) for row in rows]


async def retrieve(
    query: str,
    source_ids: list[str],
    top_k: int = 5,
) -> RetrievalResult:
    """Orchestrate retrieval across the full stack (RETR-05).

    1. classify_query determines the routing strategy.
    2. Dispatch to the correct retriever(s):
       - 'pageindex': fetch_pageindex_chunks for each source with a pageindex_doc_id.
       - 'vector': vector_search across all source_ids.
       - 'hybrid': both concurrently via asyncio.gather, then merge_results.
    3. Return RetrievalResult with the top_k chunks.

    Args:
        query: Natural language query string.
        source_ids: List of knowledge source UUID strings.
        top_k: Maximum number of chunks to return.

    Returns:
        RetrievalResult with strategy_used, chunks, and latency_ms.
    """
    start_ms = time.monotonic()

    # RETRIEVAL_STRATEGY pins the strategy; "auto" (default) defers to the router.
    configured = (settings.retrieval_strategy or "auto").lower().strip()
    if configured in ("hybrid", "pageindex", "vector"):
        strategy, key_terms = configured, []
    else:
        decision = await classify_query(query, source_ids)
        strategy, key_terms = decision.strategy, decision.key_terms
        if strategy == "pageindex":
            strategy = "hybrid"  # an outline can miss "Exercise 7", which a word search finds
    keywords = " ".join(key_terms)

    chunks: list[RetrievedChunk] = []
    if strategy != "vector":
        pi_sources = await _get_sources_with_pageindex(source_ids)
        # Web pages and some PDFs have no tree; only vector search can see those.
        if len(pi_sources) < len(source_ids):
            strategy = "hybrid"
        searches = [
            fetch_pageindex_chunks(doc_id, query, sid, title) for doc_id, sid, title in pi_sources
        ]
        if strategy == "hybrid":
            searches.append(vector_search(query, source_ids, top_k, keywords))
        results = await asyncio.gather(*searches)
        if strategy == "hybrid":
            chunks = merge_results(merge_results(*results[:-1]), results[-1])
        else:
            chunks = merge_results(*results)

    if not chunks:
        # Also the fallback when section navigation finds nothing.
        strategy = "vector"
        chunks = await vector_search(query, source_ids, top_k, keywords)

    latency_ms = int((time.monotonic() - start_ms) * 1000)

    return RetrievalResult(
        strategy_used=strategy,
        chunks=chunks[: top_k + 8],  # room for whole sections and rare-word matches
        latency_ms=latency_ms,
    )
