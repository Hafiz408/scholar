"""A compact view of what a book contains, so plans follow the book and not just its title."""
from sqlalchemy import select

from app.core.database import get_session
from app.models.db_models import KnowledgeChunk, KnowledgeSource
from app.retrieval.pageindex_retriever import load_sections

MAX_OUTLINE_CHARS = 24_000
MAX_SAMPLES = 80


async def _sampled_pages(session, source_id: str) -> list[str]:
    """Openings of evenly spread passages, for books whose outline isn't built yet."""
    rows = (
        await session.execute(
            select(KnowledgeChunk.page_number, KnowledgeChunk.content)
            .where(KnowledgeChunk.source_id == source_id)
            .order_by(KnowledgeChunk.page_number, KnowledgeChunk.chunk_index)
        )
    ).all()
    step = max(1, len(rows) // MAX_SAMPLES)
    return [
        f"p.{page or '?'}: {' '.join(content.split())[:200]}" for page, content in rows[::step]
    ]


async def books_outline(source_ids: list[str]) -> str:
    """Describe the contents of each source, sharing the space equally between them."""
    parts = []
    async with get_session() as session:
        sources = (
            await session.execute(select(KnowledgeSource).where(KnowledgeSource.id.in_(source_ids)))
        ).scalars().all()
        for source in sources:
            lines = [
                f"p.{s['start_index']}-{s['end_index']}: {s['title']}. {s['summary'][:150]}"
                for s in load_sections(source.pageindex_doc_id)
            ] or await _sampled_pages(session, source.id)
            text = "\n".join(lines)[: MAX_OUTLINE_CHARS // len(sources)]
            parts.append(f"## {source.title} ({source.page_count} pages)\n{text}")
    return "\n\n".join(parts)
