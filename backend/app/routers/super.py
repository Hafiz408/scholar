from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from app.agents.grounded_chat import load_messages
from app.agents.super_agent import stream_super_chat
from app.models.schemas import SuperThreadDetail, SuperThreadSummary
from app.repositories.super_threads_repo import delete_thread, list_threads, get_thread, upsert_thread_on_message

router = APIRouter(prefix="/super", tags=["super"])


class SuperChatRequest(BaseModel):
    message: str
    thread_id: str = Field(min_length=1)  # UUID from frontend localStorage — server never generates this


@router.post("/chat/stream")
async def super_chat_stream(body: SuperChatRequest, request: Request):
    """Stream a super-agent chat response grounded in ALL ready knowledge sources.

    Accepts {message, thread_id} and returns SSE token/citations/done events.
    thread_id must be a non-empty UUID provided by the frontend (from localStorage).
    """
    checkpointer = request.app.state.checkpointer

    # Record/refresh thread metadata so it appears in GET /super/threads.
    await upsert_thread_on_message(body.thread_id, body.message)

    async def event_generator():
        async for event in stream_super_chat(
            message=body.message,
            thread_id=body.thread_id,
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


@router.get("/threads", response_model=list[SuperThreadSummary])
async def get_super_threads() -> list[dict]:
    """List all super-agent threads, most recently updated first."""
    return await list_threads()


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_super_thread(thread_id: str) -> None:
    """Delete a conversation and its saved messages."""
    if not await delete_thread(thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found")


@router.get("/threads/{thread_id}", response_model=SuperThreadDetail)
async def get_super_thread(thread_id: str, request: Request) -> dict:
    """Load a thread's title and message history (messages from the checkpointer)."""
    meta = await get_thread(thread_id)

    messages = await load_messages(request.app.state.checkpointer, thread_id)

    if meta is None and not messages:
        raise HTTPException(status_code=404, detail="Thread not found")

    return {
        "thread_id": thread_id,
        "title": meta["title"] if meta else None,
        "messages": messages,
    }
