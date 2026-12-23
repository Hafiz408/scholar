import asyncio
from app.core.logging import get_logger

from pydantic import BaseModel

from app.agents.note_generator import covered_elsewhere
from app.agents.prompts import TEST_SYSTEM_PROMPT
from app.agents.quiz_agent import pick_questions
from app.core.llm_factory import get_structured_llm
from app.retrieval.hybrid_retriever import retrieve
from app.retrieval.outline import session_pages

logger = get_logger(__name__)

MAX_TEST_QUESTIONS = 20
MAX_PARALLEL = 4  # keeps under provider concurrency limits


class TestQuestion(BaseModel):
    id: str
    session_number: int      # CRITICAL: enables weak_session_numbers calculation
    question: str
    options: list[str]       # exactly 4 items
    correct_index: int       # never sent to frontend; stored in Postgres only
    explanation: str


class TestOutput(BaseModel):
    questions: list[TestQuestion]


_test_chain = get_structured_llm(TestOutput, temperature=0.3)


async def _session_questions(
    session: dict, count: int, source_ids: list[str], other_topics: list[str]
) -> list[TestQuestion]:
    """Generate questions for one session; fewer, or none, if generation fails."""
    questions: list[TestQuestion] = []
    try:
        context = "\n\n".join(p["text"] for p in await session_pages(session.get("pages")))
        if not context:
            retrieval = await retrieve(query=session["topic"], source_ids=source_ids, top_k=4)
            context = "\n\n".join(c.content for c in retrieval.chunks)[:8000]
        messages = [
            {"role": "system", "content": TEST_SYSTEM_PROMPT.format(count=count + 2)},
            {
                "role": "user",
                "content": f"Session topic: {session['topic']}\n\n{covered_elsewhere(other_topics)}Context:\n{context}",
            },
        ]
        for _ in range(2):  # the answer check can reject most of a batch, so try once more
            result = await asyncio.to_thread(_test_chain.invoke, messages)
            batch = await pick_questions(result.questions, context, count)
            questions = max(questions, batch, key=len)
            if len(questions) == count:
                break
    except Exception:
        # Keep what an earlier try produced.
        logger.exception("Test questions failed for session %d", session["session_number"])
    for q in questions:
        q.session_number = session["session_number"]
    return questions


async def generate_test(sessions: list[dict], source_ids: list[str]) -> list[TestQuestion]:
    """Generate a test covering every session: two questions each, or one on longer plans.

    ``sessions`` holds {"session_number", "topic", "pages"} dicts. Plans with more sessions than
    MAX_TEST_QUESTIONS are sampled evenly.
    """
    if len(sessions) > MAX_TEST_QUESTIONS:
        step = len(sessions) / MAX_TEST_QUESTIONS
        sessions = [sessions[int(i * step)] for i in range(MAX_TEST_QUESTIONS)]
    count = 2 if len(sessions) * 2 <= MAX_TEST_QUESTIONS else 1
    slots = asyncio.Semaphore(MAX_PARALLEL)

    async def limited(session: dict) -> list[TestQuestion]:
        async with slots:
            others = [s["topic"] for s in sessions if s is not session]
            return await _session_questions(session, count, source_ids, others)

    results = await asyncio.gather(*(limited(s) for s in sessions))
    return [q for questions in results for q in questions]
