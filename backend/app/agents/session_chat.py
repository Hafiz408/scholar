def session_thread_id(session_id: str) -> str:
    """Checkpoint key for a session's chat; prefixed so it can't collide with Super Agent threads."""
    return f"session:{session_id}"
