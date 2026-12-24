from sqlalchemy import select

from app.agents.grounded_chat import sse, stream_grounded_chat
from app.core.database import get_session
from app.models.db_models import KnowledgeSource


async def stream_super_chat(message: str, thread_id: str, checkpointer):
    """Chat grounded in every ready source. thread_id is supplied by the client."""
    async with get_session() as session:
        rows = (
            await session.execute(
                select(KnowledgeSource).where(KnowledgeSource.status == "ready")
            )
        ).scalars().all()
    source_ids = [row.id for row in rows]

    if not source_ids:
        yield sse("error", content="No books indexed yet")
        return

    # Larger source pool than a session, so a higher top_k.
    async for event in stream_grounded_chat(
        message, thread_id, source_ids, checkpointer, top_k=8
    ):
        yield event
