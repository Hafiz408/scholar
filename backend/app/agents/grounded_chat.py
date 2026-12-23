"""Grounded, persistent chat shared by the session chat and the Super Agent."""
import asyncio
import json
import re
import time
from weakref import WeakValueDictionary

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agents.prompts import CHAT_SYSTEM_PROMPT
from app.core.llm_factory import chunk_text, get_llm
from app.core.logging import get_logger
from app.models.schemas import RetrievedChunk
from app.retrieval.hybrid_retriever import retrieve

logger = get_logger(__name__)

# ponytail: fixed window, summarise older turns if long threads lose important context
MAX_HISTORY_MESSAGES = 100
MAX_EARLIER_PASSAGES = 20
MAX_CITED_CHARS = 3000
_thread_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
CITATION = re.compile(r"\s?\[(\d+(?:\s*,\s*\d+)*)\]")


def sse(event: str, **data) -> str:
    return f"event: {event}\ndata: {json.dumps({'type': event, **data})}\n\n"


def format_context(chunks) -> str:
    """Format retrieved chunks into a numbered context block."""
    return "\n\n".join(
        f"[{i}] (Source: {c.source_title}{f', p.{c.page_number}' if c.page_number else ''})\n{c.content}"
        for i, c in enumerate(chunks, 1)
    )


def earlier_passages(history: list[dict], source_ids: list[str], fresh: list) -> list[RetrievedChunk]:
    """Passages recent answers cited, newest first, that this turn's search didn't return.

    Without them the model sees its old answers but not their evidence, and takes them back.
    """
    seen = {(c.source_id, c.content[:MAX_CITED_CHARS]) for c in fresh}
    found = []
    for m in reversed(history[-MAX_HISTORY_MESSAGES:]):
        for c in m.get("citations") or []:
            key = (c["source_id"], c["content"])
            if c["source_id"] in source_ids and key not in seen:  # its book may be deleted
                seen.add(key)
                found.append(RetrievedChunk(**{k: v for k, v in c.items() if k != "number"}))
    return found[:MAX_EARLIER_PASSAGES]


def chat_notes(history: list[dict], source_ids: list[str], chunks: list) -> str:
    """What the model can't see about this chat, so it doesn't deny or disown what it said."""
    notes = ""
    if len(history) >= MAX_HISTORY_MESSAGES:
        notes += (
            "\nThis chat is longer than what you see: its earliest messages are missing. If asked about "
            "something you can't find, say you can't see that far back, never that it wasn't said.\n"
        )
    removed = {
        c["source_title"] for m in history for c in m.get("citations") or [] if c["source_id"] not in source_ids
    } - {c.source_title for c in chunks}  # uploaded again
    if removed:
        notes += (
            f"\nThe student has since removed these books: {', '.join(sorted(removed))}. Earlier answers from them "
            "were right at the time, so don't call them wrong. If asked, say the book was removed and you can no "
            "longer check it. Don't give its facts as coming from the current materials.\n"
        )
    return notes


def renumber(message: dict, numbers: dict) -> str:
    """An old message with its citations pointing at this turn's passages.

    Passages no longer shown lose their number. Seeing cited answers also keeps the model citing.
    """
    if message["role"] == "user":
        return message["content"]  # brackets here are the student's own, such as a[1]
    keys = {c["number"]: (c["source_id"], c["content"]) for c in message.get("citations") or []}

    def swap(match) -> str:
        now = [numbers.get(keys.get(int(n))) for n in re.findall(r"\d+", match[1])]
        return "".join(f" [{n}]" for n in now if n)

    return CITATION.sub(swap, message["content"]) or "…"


def _config(thread_id: str) -> dict:
    # checkpoint_ns is required by AsyncPostgresSaver.aput(); "" is the default namespace.
    return {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}


async def load_messages(checkpointer: AsyncPostgresSaver, thread_id: str) -> list[dict]:
    """Return the saved messages of a thread, oldest first."""
    saved = await checkpointer.aget_tuple(_config(thread_id))
    if not saved or not saved.checkpoint:
        return []
    messages = saved.checkpoint.get("channel_values", {}).get("messages") or []
    return [m for m in messages if isinstance(m, dict) and "role" in m and "content" in m]


async def save_messages(
    checkpointer: AsyncPostgresSaver, thread_id: str, messages: list[dict]
) -> None:
    version = str(time.time_ns())
    # The Postgres saver only writes channels listed in new_versions. Passing {} there
    # drops the messages silently.
    versions = {"messages": version}
    checkpoint = {
        "v": 1,
        "id": version,
        "ts": "",
        "channel_values": {"messages": messages},
        "channel_versions": versions,
        "versions_seen": {},
        "pending_sends": [],
    }
    metadata = {"source": "update", "step": len(messages), "writes": {}}
    await checkpointer.aput(_config(thread_id), checkpoint, metadata, versions)


async def stream_grounded_chat(
    message: str,
    thread_id: str,
    source_ids: list[str],
    checkpointer: AsyncPostgresSaver,
    top_k: int,
):
    """Yield SSE token/citations/done events for one grounded, remembered chat turn."""
    # Each turn rewrites the whole thread, so overlapping turns would lose messages.
    # ponytail: in-process locks; use a Postgres advisory lock if several workers run
    lock = _thread_locks.setdefault(thread_id, asyncio.Lock())
    await lock.acquire()
    try:
        history = await load_messages(checkpointer, thread_id)
        messages = [*history, {"role": "user", "content": message}]
        # Save the question first so a turn the user abandons still shows up in the thread.
        await save_messages(checkpointer, thread_id, messages)

        # A short message may be a follow-up ("and the second one?") that needs the previous
        # question, or a new topic that the previous question would drown out. Search for both.
        previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        queries = [message]
        if previous and len(message) < 80:
            queries.append(f"{previous}\n{message}")
        found = await asyncio.gather(*(retrieve(q, source_ids, top_k=top_k) for q in queries))
        retrieval = found[0]
        fresh = list({(c.source_id, c.content): c for r in found for c in r.chunks}.values())
        chunks = fresh + earlier_passages(history, source_ids, fresh)
        numbers = {(c.source_id, c.content[:MAX_CITED_CHARS]): i for i, c in enumerate(chunks, 1)}

        prompt = [
            {
                "role": "system",
                "content": CHAT_SYSTEM_PROMPT.format(context=format_context(chunks))
                + chat_notes(history, source_ids, chunks),
            },
            *(
                {"role": m["role"], "content": renumber(m, numbers)}
                for m in messages[-MAX_HISTORY_MESSAGES:]
            ),
        ]
        answer = ""
        async for chunk in get_llm(temperature=0, streaming=True).astream(prompt):
            if token := chunk_text(chunk):
                answer += token
                yield sse("token", content=token)

        # Show only the passages the answer relied on.
        cited = {int(n) for group in CITATION.findall(answer) for n in re.findall(r"\d+", group)}
        citations = [
            {
                "number": i,
                "source_id": c.source_id,
                "source_title": c.source_title,
                "content": c.content[:MAX_CITED_CHARS],
                "page_number": c.page_number,
                "section_title": c.section_title,
                "relevance_score": c.relevance_score,
                "retrieval_method": c.retrieval_method,
            }
            for i, c in enumerate(chunks, 1)
            if i in cited
        ]
        await save_messages(
            checkpointer,
            thread_id,
            [*messages, {"role": "assistant", "content": answer, "citations": citations}],
        )
        yield sse("citations", chunks=citations)
        yield sse(
            "done", strategy_used=retrieval.strategy_used, latency_ms=retrieval.latency_ms
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Chat stream failed for thread %s", thread_id)
        yield sse("error", content="Something went wrong while answering. Please try again.")
    finally:
        lock.release()
