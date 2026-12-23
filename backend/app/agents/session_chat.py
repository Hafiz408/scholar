from app.agents.grounded_chat import stream_grounded_chat


def session_thread_id(session_id: str) -> str:
    """Checkpoint key for a session's chat; prefixed so it can't collide with Super Agent threads."""
    return f"session:{session_id}"


def stream_chat(session_id: str, message: str, source_ids: list[str], checkpointer):
    return stream_grounded_chat(
        message, session_thread_id(session_id), source_ids, checkpointer, top_k=5
    )
