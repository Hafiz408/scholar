"""Grounded, persistent chat shared by the session chat and the Super Agent."""
import asyncio
import json
import re
import time
from itertools import zip_longest
from weakref import WeakValueDictionary

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agents.prompts import CHAT_SYSTEM_PROMPT
from app.core.llm_factory import chunk_text, get_llm
from app.core.logging import get_logger
from app.models.schemas import RetrievedChunk
from app.retrieval.hybrid_retriever import retrieve
from app.retrieval.outline import session_pages

logger = get_logger(__name__)

# ponytail: fixed window, summarise older turns if long threads lose important context
MAX_HISTORY_MESSAGES = 100
MAX_EARLIER_PASSAGES = 20
MAX_CITED_CHARS = 6000  # a dense page
VISUAL = "[Visual content"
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


def _place(source_id: str, page: int | None, content: str) -> tuple:
    """What a citation points at: a page of a book, or a passage where there are no pages."""
    return (source_id, page or content[:MAX_CITED_CHARS])


async def whole_pages(chunks: list[RetrievedChunk], follow_on: int = 0) -> list[RetrievedChunk]:
    """The full pages the passages came from, best first, so lists and code aren't cut short.

    Also adds the page after each of the first ``follow_on`` pages, for text that runs over.
    """
    wanted: dict[tuple, RetrievedChunk] = {}
    for c in chunks:
        wanted.setdefault(_place(c.source_id, c.page_number, c.content), c)
    paged = [c for c in wanted.values() if c.page_number]
    for c in paged[:follow_on]:
        after = c.model_copy(update={"page_number": c.page_number + 1, "content": ""})
        wanted.setdefault((c.source_id, after.page_number), after)
        paged.insert(paged.index(c) + 1, wanted[(c.source_id, after.page_number)])
    paged = list({(c.source_id, c.page_number): c for c in paged}.values())
    ranges = [{"source_id": c.source_id, "start": c.page_number, "end": c.page_number} for c in paged]
    texts = {(p["source_id"], p["page_number"]): p["text"] for p in await session_pages(json.dumps(ranges))}
    hits: dict[tuple, list[RetrievedChunk]] = {}
    for c in chunks:
        if c not in (same := hits.setdefault(_place(c.source_id, c.page_number, c.content), [])):
            same.append(c)

    full = []
    for c in paged:
        place = (c.source_id, c.page_number)
        if text := texts.get(place):
            # Descriptions of images are stored with the passages, not in the PDF's own text.
            images = [h.content for h in hits.get(place, []) if VISUAL in h.content]
            full.append(c.model_copy(update={"content": "\n".join([text, *images])}))
        else:
            full += hits.get(place, [])  # no PDF on disk, or too much text already
    return full + [c for c in wanted.values() if not c.page_number]


def earlier_passages(history: list[dict], source_ids: list[str], fresh: list) -> list[RetrievedChunk]:
    """Passages recent answers cited, newest first, that this turn's search didn't return.

    Without them the model sees its old answers but not their evidence, and takes them back.
    """
    seen = {_place(c.source_id, c.page_number, c.content) for c in fresh}
    found = []
    for m in reversed(history[-MAX_HISTORY_MESSAGES:]):
        for c in m.get("citations") or []:
            place = _place(c["source_id"], c.get("page_number"), c["content"])
            if c["source_id"] in source_ids and place not in seen:  # its book may be deleted
                seen.add(place)
                found.append(RetrievedChunk(**{k: v for k, v in c.items() if k != "number"}))
    return found[:MAX_EARLIER_PASSAGES]


async def gather_passages(message: str, history: list[dict], source_ids: list[str], top_k: int):
    """Everything this turn may cite: (passages, the first search's result)."""
    # A short message may be a follow-up ("and the second one?") that needs the previous
    # question, or a new topic that the previous question would drown out. Search for both.
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    queries = [message]
    if previous and len(message) < 80:
        queries.append(f"{previous}\n{message}")
    found = await asyncio.gather(*(retrieve(q, source_ids, top_k=top_k) for q in queries))
    hits = [c for turn in zip_longest(*(r.chunks for r in found)) for c in turn if c]
    fresh = await whole_pages(hits, follow_on=3)
    return fresh + await whole_pages(earlier_passages(history, source_ids, fresh)), found[0]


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
    }
    back = removed & {c.source_title for c in chunks}
    if back:
        notes += (
            f"\nDuring this chat the student removed and later uploaded again: {', '.join(sorted(back))}. "
            "Anything said about them being removed was true then.\n"
        )
    if removed - back:
        notes += (
            f"\nThe student has since removed these books: {', '.join(sorted(removed - back))}. Earlier answers "
            "from them were right at the time, so don't call them wrong. If asked, say the book was removed and "
            "you can no longer check it. Don't give its facts as coming from the current materials.\n"
        )
    return notes


def renumber(message: dict, numbers: dict) -> str:
    """An old message with its citations pointing at this turn's passages.

    A passage no longer shown is named instead, so the model knows the claim had a source.
    Seeing cited answers also keeps the model citing.
    """
    if message["role"] == "user":
        return message["content"]  # brackets here are the student's own, such as a[1]
    cited = {c["number"]: c for c in message.get("citations") or []}

    def swap(match) -> str:
        marks = []
        for c in (cited.get(int(n)) for n in re.findall(r"\d+", match[1])):
            if c and (now := numbers.get(_place(c["source_id"], c.get("page_number"), c["content"]))):
                marks.append(f" [{now}]")
            elif c:
                page = f", p.{c['page_number']}" if c.get("page_number") else ""
                marks.append(f" (seen earlier: {c.get('source_title')}{page})")
        return "".join(marks)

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

        chunks, retrieval = await gather_passages(message, history, source_ids, top_k)
        numbers: dict[tuple, int] = {}
        for i, c in enumerate(chunks, 1):
            numbers.setdefault(_place(c.source_id, c.page_number, c.content), i)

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
        apology = "Something went wrong while answering. Please try again."
        try:
            # Recorded, or the chat would wait for this answer whenever it is reopened.
            saved = [*messages, {"role": "assistant", "content": apology, "citations": []}]
            await save_messages(checkpointer, thread_id, saved)
        except Exception:
            logger.exception("Could not record the failed turn for thread %s", thread_id)
        yield sse("error", content=apology)
    finally:
        lock.release()
