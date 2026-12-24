import asyncio
import uuid

from fastapi.testclient import TestClient

import app.core.database as _db
from app.main import app
from app.repositories import super_threads_repo as repo


def _reset_engine():
    """Drop the cached async engine so the next consumer (e.g. TestClient's
    lifespan loop) creates a fresh one. The async engine is bound to the loop it
    was created on; seeding via asyncio.run() binds it to a now-closed loop."""
    _db._async_engine = None
    _db._async_sessionmaker = None


def test_upsert_creates_then_increments():
    thread_id = str(uuid.uuid4())

    async def _run():
        await repo.upsert_thread_on_message(thread_id, "What is mitosis in detail?")
        first = await repo.list_threads()
        await repo.upsert_thread_on_message(thread_id, "second message")
        second = await repo.list_threads()
        return first, second

    first, second = asyncio.run(_run())

    f = next(t for t in first if t["thread_id"] == thread_id)
    s = next(t for t in second if t["thread_id"] == thread_id)
    assert f["message_count"] == 1
    assert f["title"] == "What is mitosis in detail?"
    assert s["message_count"] == 2
    assert s["title"] == "What is mitosis in detail?"   # title NOT overwritten


def test_title_truncated_for_long_first_message():
    thread_id = str(uuid.uuid4())
    long_msg = "x" * 200

    async def _run():
        await repo.upsert_thread_on_message(thread_id, long_msg)
        return await repo.list_threads()

    threads = asyncio.run(_run())
    t = next(t for t in threads if t["thread_id"] == thread_id)
    assert len(t["title"]) <= 60
    assert t["title"].endswith("...")


def test_list_threads_endpoint_returns_recorded_thread():
    thread_id = str(uuid.uuid4())

    async def _seed():
        await repo.upsert_thread_on_message(thread_id, "endpoint list test")

    asyncio.run(_seed())
    _reset_engine()

    with TestClient(app) as client:
        res = client.get("/super/threads")

    assert res.status_code == 200
    threads = res.json()
    assert any(t["thread_id"] == thread_id for t in threads)
    mine = next(t for t in threads if t["thread_id"] == thread_id)
    assert mine["title"] == "endpoint list test"
    assert mine["message_count"] == 1


def test_get_thread_detail_unknown_returns_404():
    with TestClient(app) as client:
        res = client.get(f"/super/threads/unknown-{uuid.uuid4().hex}")
    assert res.status_code == 404


def test_get_thread_detail_known_returns_messages_list():
    thread_id = str(uuid.uuid4())

    async def _seed():
        await repo.upsert_thread_on_message(thread_id, "detail test")

    asyncio.run(_seed())
    _reset_engine()

    with TestClient(app) as client:
        res = client.get(f"/super/threads/{thread_id}")

    assert res.status_code == 200
    body = res.json()
    assert body["thread_id"] == thread_id
    assert body["title"] == "detail test"
    assert isinstance(body["messages"], list)


def test_messages_survive_a_checkpoint_round_trip():
    """Saved messages must come back; the saver drops them silently without new_versions."""
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from app.agents.grounded_chat import load_messages, save_messages
    from app.config import settings

    thread_id = str(uuid.uuid4())
    turns = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]

    async def _run():
        async with AsyncPostgresSaver.from_conn_string(settings.database_url) as cp:
            await cp.setup()
            await save_messages(cp, thread_id, turns[:1])
            await save_messages(cp, thread_id, turns)
            return await load_messages(cp, thread_id)

    assert asyncio.run(_run()) == turns


def test_deleting_a_thread_removes_its_messages():
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from app.agents.grounded_chat import load_messages, save_messages
    from app.config import settings

    thread_id = str(uuid.uuid4())

    async def _run():
        async with AsyncPostgresSaver.from_conn_string(settings.database_url) as cp:
            await cp.setup()
            await repo.upsert_thread_on_message(thread_id, "hi")
            await save_messages(cp, thread_id, [{"role": "user", "content": "hi"}])
            deleted = await repo.delete_thread(thread_id), await repo.delete_thread(thread_id)
            return deleted, await load_messages(cp, thread_id), await repo.get_thread(thread_id)

    assert asyncio.run(_run()) == ((True, False), [], None)


def test_overlapping_turns_keep_every_message():
    """Two answers in one thread at once must not overwrite each other."""
    from unittest.mock import AsyncMock, MagicMock, patch

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from app.agents import grounded_chat
    from app.config import settings

    thread_id = str(uuid.uuid4())

    async def slow_answer(_messages):
        await asyncio.sleep(0.05)
        yield MagicMock(content="answer")

    async def turn(cp, text):
        async for _ in grounded_chat.stream_grounded_chat(text, thread_id, ["s"], cp, top_k=1):
            pass

    async def _run():
        found = MagicMock(chunks=[], strategy_used="vector", latency_ms=1)
        async with AsyncPostgresSaver.from_conn_string(settings.database_url) as cp:
            await cp.setup()
            with patch.object(grounded_chat, "retrieve", AsyncMock(return_value=found)), \
                 patch.object(grounded_chat, "get_llm", return_value=MagicMock(astream=slow_answer)):
                await asyncio.gather(turn(cp, "one"), turn(cp, "two"))
            return await grounded_chat.load_messages(cp, thread_id)

    messages = asyncio.run(_run())
    assert [m["role"] for m in messages] == ["user", "assistant"] * 2
