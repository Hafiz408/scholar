import asyncio

from pydantic import BaseModel, Field
from typing import Literal

from sqlalchemy import select

from app.core.database import get_session
from app.core.logging import get_logger
from app.core.llm_factory import get_structured_llm
from app.models.db_models import KnowledgeSource

logger = get_logger(__name__)


class RouterDecision(BaseModel):
    strategy: Literal["pageindex", "vector", "hybrid"] = Field(
        description=(
            "Classification of the query into one of three retrieval strategies:\n"
            "- 'pageindex': query explicitly asks for chapter/section navigation, page numbers, "
            "or structured book outline — e.g. 'What does chapter 3 cover?' or "
            "'Summarise the introduction'\n"
            "- 'vector': query is a broad semantic or factual question not tied to a specific "
            "book structure — e.g. 'Explain photosynthesis' or 'Compare DNA replication methods'\n"
            "- 'hybrid': query combines structural navigation with semantic depth — "
            "e.g. 'What does chapter 2 say about mitosis and how does it relate to meiosis?'"
        )
    )
    key_terms: list[str] = Field(
        default_factory=list,  # OpenAI's strict schemas may refuse a "default"
        description=(
            "The words to look up in the book's index to answer this: names, technical terms, "
            "identifiers and code, spelled exactly as in the query. Leave out request words such "
            "as show, exact, code, function, explain, page, chapter or book."
        ),
    )


_router_chain = get_structured_llm(RouterDecision, temperature=0)


async def _get_pageindex_doc_ids(source_ids: list[str]) -> list[str]:
    """Query Postgres for non-null pageindex_doc_id values for the given source IDs."""
    if not source_ids:
        return []

    stmt = (
        select(KnowledgeSource.pageindex_doc_id)
        .where(
            KnowledgeSource.id.in_(source_ids),
            KnowledgeSource.pageindex_doc_id.is_not(None),
        )
    )
    async with get_session() as session:
        rows = (await session.execute(stmt)).mappings().all()
    return [row["pageindex_doc_id"] for row in rows]


async def classify_query(query: str, source_ids: list[str]) -> RouterDecision:
    """Classify a query into a retrieval strategy.

    Sources without a PageIndex outline can only use 'vector'.

    Args:
        query: The user's natural-language query.
        source_ids: List of knowledge source IDs to consider.

    Returns:
        The strategy, and the query's key terms for keyword search.
    """
    try:
        decision = await asyncio.to_thread(
            _router_chain.invoke,
            [{"role": "user", "content": f"Classify this query: {query}"}],
        )
    except Exception:
        # Search still works without the model's advice.
        logger.exception("Query classification failed")
        return RouterDecision(strategy="vector")
    if not await _get_pageindex_doc_ids(source_ids):
        decision.strategy = "vector"  # no outline to navigate yet; the key terms still help
    return decision
