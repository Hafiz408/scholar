"""A compact view of what a book contains, so plans follow the book and not just its title."""
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.core.database import get_session
from app.core.logging import get_logger
from app.ingestion.pdf_extractor import extract_pdf
from app.models.db_models import KnowledgeChunk, KnowledgeSource
from app.retrieval.pageindex_retriever import load_sections

logger = get_logger(__name__)

MAX_OUTLINE_CHARS = 24_000
MAX_SAMPLES = 80
MAX_SESSION_CHARS = 40_000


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
        sources = sorted(sources, key=lambda s: source_ids.index(s.id))
        for number, source in enumerate(sources, 1):
            lines = [
                f"p.{s['start_index']}-{s['end_index']}: {s['title']}. {s['summary'][:150]}"
                for s in load_sections(source.pageindex_doc_id)
            ] or await _sampled_pages(session, source.id)
            text = "\n".join(lines)[: MAX_OUTLINE_CHARS // len(sources)]
            parts.append(f"## Book {number}: {source.title} ({source.page_count} pages)\n{text}")
    return "\n\n".join(parts)


async def session_pages(pages_json: str | None) -> list[dict]:
    """Text of the book pages planned for a session: [{"source_id", "page_number", "text"}]."""
    found, size = [], 0
    for part in json.loads(pages_json or "[]"):
        pdf = Path(settings.upload_dir) / f"{part['source_id']}.pdf"
        if not pdf.exists():
            continue
        try:
            pages, _ = await asyncio.to_thread(extract_pdf, str(pdf), max(1, part["start"]), part["end"])
        except Exception:
            logger.exception("Could not read pages of %s", part["source_id"])
            continue  # callers fall back to the stored passages
        for page in pages:
            size += len(page["text"])
            if size > MAX_SESSION_CHARS:
                return found
            found.append({"source_id": part["source_id"], **page})
    return found
