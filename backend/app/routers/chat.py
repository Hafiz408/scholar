import json
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.database import get_session
from app.models.db_models import StudySession, StudyGoal
from app.agents.grounded_chat import load_messages
from app.agents.session_chat import session_thread_id, stream_chat
from app.models.schemas import ThreadMessage

router = APIRouter(prefix="/sessions", tags=["chat"])


class ChatMessageRequest(BaseModel):
    message: str


@router.get("/{session_id}/chat", response_model=list[ThreadMessage])
async def get_session_chat(session_id: str, request: Request):
    """Return the saved chat of a session."""
    return await load_messages(request.app.state.checkpointer, session_thread_id(session_id))


@router.post("/{session_id}/chat")
async def chat_in_session(
    session_id: str,
    body: ChatMessageRequest,
    request: Request,
):
    """Send a chat message — streams token/citations/done SSE events."""
    async with get_session() as session:
        result = (
            await session.execute(
                select(StudySession, StudyGoal)
                .join(StudyGoal, StudySession.goal_id == StudyGoal.id)
                .where(StudySession.id == session_id)
            )
        ).one_or_none()

    if result is None:
        raise HTTPException(status_code=404, detail="Session not found")

    _, goal_obj = result
    source_ids = json.loads(goal_obj.knowledge_source_ids or "[]")
    checkpointer = request.app.state.checkpointer

    async def event_generator():
        async for event in stream_chat(
            session_id=session_id,
            message=body.message,
            source_ids=source_ids,
            checkpointer=checkpointer,
        ):
            if await request.is_disconnected():
                break
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
