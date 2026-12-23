import asyncio

import pymupdf
from sqlalchemy import select, update

from app.core.database import get_session
from app.core.logging import get_logger
from app.ingestion.embedder import delete_chunks_for_source, embed_and_store
from app.ingestion.errors import IngestionError
from app.ingestion.pageindex_builder import build_pageindex_tree
from app.ingestion.pdf_extractor import extract_pdf
from app.ingestion.url_extractor import extract_url
from app.ingestion.vision_extractor import augment_pages_with_vision
from app.models.db_models import KnowledgeSource

logger = get_logger(__name__)


async def _update(source_id: str, **values) -> None:
    async with get_session() as session:
        await session.execute(
            update(KnowledgeSource).where(KnowledgeSource.id == source_id).values(**values)
        )
        await session.commit()


async def _extract(file_path: str | None, url: str | None, title: str):
    """Return (pages, page_count, title) for a PDF or a web page."""
    if file_path is None:
        page = await extract_url(url)
        return (
            [{"page_number": None, "text": page["text"], "has_images": False}],
            page["page_count"],
            page["title"],
        )
    try:
        pages, meta = await asyncio.to_thread(extract_pdf, file_path)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, ValueError) as exc:
        raise IngestionError(
            "This file could not be opened. It may be damaged or password protected."
        ) from exc
    pages = await augment_pages_with_vision(pages, file_path)
    if not pages:
        raise IngestionError(
            "No text was found. This looks like a scanned book; "
            "try a version where you can select the text."
        )
    return pages, meta["total_pages"], title


async def run_ingestion(
    source_id: str, file_path: str | None, url: str | None, title: str
) -> None:
    """Index a source in the background. Never raises.

    The source is ready as soon as its text is searchable. The PageIndex outline takes
    minutes for a long book, so it is added afterwards.
    """
    try:
        pages, page_count, title = await _extract(file_path, url, title)
        await _update(
            source_id, page_count=page_count, title=title, status="indexing_vectors", error=None
        )
        await asyncio.to_thread(delete_chunks_for_source, source_id)  # safe to run again
        count = await embed_and_store(pages, source_id, title)
        logger.info("Stored %d chunks for %s", count, source_id)
        await _update(source_id, status="ready")
    except IngestionError as exc:
        await _update(source_id, status="failed", error=str(exc))
        return
    except Exception:
        logger.exception("Ingestion failed for %s", source_id)
        await _update(
            source_id,
            status="failed",
            error="Something went wrong while reading this source. Remove it and try again.",
        )
        return

    if doc_id := await build_pageindex_tree(file_path, title, source_id=source_id):
        await _update(source_id, pageindex_doc_id=doc_id)


async def resume_ingestion() -> None:
    """Index sources left unfinished by a restart or an embedding model change."""
    async with get_session() as session:
        rows = (
            await session.execute(
                select(KnowledgeSource).where(KnowledgeSource.status.not_in(("ready", "failed")))
            )
        ).scalars().all()
    for row in rows:
        await run_ingestion(row.id, row.file_path, row.url, row.title)
