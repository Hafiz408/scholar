import json
import asyncio
from app.core.logging import get_logger
from sqlalchemy import update
from app.core.database import get_session
from app.models.db_models import StudySession
from app.core.llm_factory import chunk_text, get_llm
from app.agents.prompts import NOTE_SYSTEM_PROMPT
from app.agents.grounded_chat import format_context
from app.retrieval.hybrid_retriever import retrieve

logger = get_logger(__name__)


async def stream_notes(
    session_id: str,
    topic: str,
    source_ids: list[str],
    level: str,
):
    """Async generator yielding SSE-formatted strings for note generation."""
    try:
        retrieval = await retrieve(topic, source_ids, top_k=8)
        context = format_context(retrieval.chunks)

        llm = get_llm(temperature=0, streaming=True)
        messages = [
            {"role": "system", "content": NOTE_SYSTEM_PROMPT.format(level=level)},
            {"role": "user", "content": f"Topic: {topic}\n\nContext:\n{context}"},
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
