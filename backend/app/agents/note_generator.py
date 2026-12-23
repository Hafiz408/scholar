import json
import asyncio
from app.core.logging import get_logger
from sqlalchemy import select, update
from app.core.database import get_session
from app.models.db_models import KnowledgeSource, StudySession
from app.core.llm_factory import chunk_text, get_llm
from app.agents.prompts import NOTE_SYSTEM_PROMPT
from app.agents.grounded_chat import format_context
from app.models.schemas import RetrievedChunk
from app.retrieval.hybrid_retriever import retrieve
from app.retrieval.outline import session_pages

logger = get_logger(__name__)


def covered_elsewhere(topics: list[str]) -> str:
    """Tell the model what other sessions teach, so sessions don't repeat each other."""
    if not topics:
        return ""
    return "Other sessions cover these, so leave them out:\n- " + "\n- ".join(topics) + "\n\n"


async def stream_notes(
    session_id: str,
    topic: str,
    source_ids: list[str],
    level: str,
    other_topics: list[str],
    pages: str | None = None,
):
    """Async generator yielding SSE-formatted strings for note generation."""
    try:
        planned = await session_pages(pages)
        scope = ""
        chunks = (await retrieve(topic, source_ids, top_k=8)).chunks
        if planned:
            # Read the planned pages in full; search alone misses parts of a broad topic.
            seen = {(p["source_id"], p["page_number"]) for p in planned}
            async with get_session() as session:
                rows = await session.execute(
                    select(KnowledgeSource.id, KnowledgeSource.title)
                    .where(KnowledgeSource.id.in_({p["source_id"] for p in planned}))
                )
                titles = dict(rows.all())
            chunks = [
                RetrievedChunk(
                    source_id=p["source_id"], source_title=titles.get(p["source_id"]) or "Untitled", content=p["text"],
                    page_number=p["page_number"], relevance_score=1, retrieval_method="pageindex",
                )
                for p in planned
            ] + [c for c in chunks if (c.source_id, c.page_number) not in seen]
            scope = (
                "This session teaches every page listed first in the context, up to "
                f"p.{planned[-1]['page_number']}, including parts the topic doesn't name.\n\n"
            )
        context = format_context(chunks)

        llm = get_llm(temperature=0, streaming=True)
        messages = [
            {"role": "system", "content": NOTE_SYSTEM_PROMPT.format(level=level)},
            {"role": "user", "content": f"Topic: {topic}\n\n{covered_elsewhere(other_topics)}{scope}Context:\n{context}"},
        ]

        full_notes: list[str] = []
        async for chunk in llm.astream(messages):
            token = chunk_text(chunk)
            if token:
                full_notes.append(token)
                payload = json.dumps({"type": "notes_chunk", "content": token})
                yield f"event: notes_chunk\ndata: {payload}\n\n"

        notes_markdown = "".join(full_notes)

        # Persist to Postgres — update session status to in_progress and save notes
        async with get_session() as session:
            await session.execute(
                update(StudySession)
                .where(StudySession.id == session_id)
                .values(notes_markdown=notes_markdown, status="in_progress")
            )
            await session.commit()

        done_payload = json.dumps({
            "type": "notes_done",
            "total_chars": len(notes_markdown),
        })
        yield f"event: notes_done\ndata: {done_payload}\n\n"

    except asyncio.CancelledError:
        # Client disconnected — clean exit, no re-raise needed for SSE generators
        return
    except Exception:
        logger.exception("Notes stream failed for session %s", session_id)
        payload = json.dumps({"type": "error", "content": "The notes could not be generated. Please try again."})
        yield f"event: error\ndata: {payload}\n\n"
