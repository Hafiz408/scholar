import asyncio
import random
import uuid
from itertools import zip_longest
from fastapi import HTTPException
from pydantic import BaseModel, Field
from app.core.llm_factory import get_structured_llm
from app.core.logging import get_logger
from app.agents.prompts import ANSWER_CHECK_PROMPT, QUIZ_SYSTEM_PROMPT
from app.retrieval.outline import session_pages

logger = get_logger(__name__)

MAX_NOTES_CHARS = 24_000
QUIZ_QUESTIONS = 5


class QuizQuestion(BaseModel):
    id: str
    question: str
    options: list[str]   # exactly 4 items
    correct_index: int   # 0-3, NEVER sent to frontend during generation
    explanation: str


class QuizOutput(BaseModel):
    questions: list[QuizQuestion]


class PerQuestionResult(BaseModel):
    question_id: str
    correct: bool
    explanation: str
    correct_index: int   # revealed only after submission


class QuizResult(BaseModel):
    score: float          # 0.0-1.0
    total_questions: int
    correct_count: int
    per_question: list[PerQuestionResult]


def finalize_questions(questions: list) -> list:
    """Drop malformed questions, give each a unique id, and shuffle its options.

    Models favour one answer position and reuse ids like "q1", which would let students
    guess the pattern and make submitted answers collide.
    """
    valid = [q for q in questions if len(set(q.options)) == 4 and 0 <= q.correct_index < 4]
    for q in valid:
        q.id = str(uuid.uuid4())
        answer = q.options[q.correct_index]
        random.shuffle(q.options)
        q.correct_index = q.options.index(answer)
    return valid


# The model writes the fields in this order, so it quotes the evidence before it decides.
class CheckedAnswer(BaseModel):
    number: int = Field(description="The question's number")
    quote: str = Field(description="The shortest passage or code from the text that settles the question, copied exactly")
    mismatch: str = Field(description="Compare the best option and the question with the quote, word by word: name anything they add or get wrong, such as 'empty' for something that holds a value. Leave empty if everything matches")
    answer: int = Field(description="Position (0-3) of the one correct option, or -1")


class CheckedAnswers(BaseModel):
    answers: list[CheckedAnswer]


_check_chain = get_structured_llm(CheckedAnswers)


async def pick_questions(questions: list, text: str, count: int) -> list:
    """Keep the best ``count`` questions whose answer a second, independent pass agrees with.

    A wrong answer key teaches the student something false, so doubtful questions are dropped.
    Models also give the correct option a typical length, which students can spot.
    """
    questions = finalize_questions(questions)
    if not questions:
        return []
    listing = "\n\n".join(
        f"{i}. {q.question}\n" + "\n".join(f"  [{n}] {o}" for n, o in enumerate(q.options))
        for i, q in enumerate(questions, 1)
    )
    checked = await asyncio.to_thread(
        _check_chain.invoke,
        [
            {"role": "system", "content": ANSWER_CHECK_PROMPT},
            {"role": "user", "content": f"Text:\n{text}\n\nQuestions:\n{listing}"},
        ],
    )
    answers = {a.number: a.answer for a in checked.answers}
    agreed = [q for i, q in enumerate(questions, 1) if answers.get(i) == q.correct_index]

    # Take turns between questions whose answer is the shortest, second, third and longest
    # option, so that no length is a better guess than another.
    by_rank: list[list] = [[], [], [], []]
    for q in agreed:
        lengths = sorted(range(4), key=lambda n: len(q.options[n]))
        by_rank[lengths.index(q.correct_index)].append(q)
    random.shuffle(by_rank)
    turns = [q for group in zip_longest(*by_rank) for q in group if q is not None][:count]
    random.shuffle(turns)
    return turns


async def write_questions(chain, messages: list, text: str, count: int) -> list:
    """Generate and check questions, trying once more if the check rejects too many."""
    best: list = []
    for _ in range(2):
        try:
            result = await asyncio.to_thread(chain.invoke, messages)
            best = max(best, await pick_questions(result.questions, text, count), key=len)
        except Exception:
            if not best:
                raise
            logger.exception("Second try at questions failed; keeping the first")
        if len(best) == count:
            break
    return best


def _make_quiz_chain():
    return get_structured_llm(QuizOutput, temperature=0.3)


_quiz_chain = _make_quiz_chain()


async def generate_quiz(
    session_id: str,
    notes_markdown: str,
    topic: str,
    level: str,
    pages: str | None = None,
) -> list[QuizQuestion]:
    """Generate 5 MCQ questions from the session notes, checked against its book pages."""
    messages = [
        {"role": "system", "content": QUIZ_SYSTEM_PROMPT.format(level=level, count=QUIZ_QUESTIONS + 3)},
        {
            "role": "user",
            "content": (
                f"Topic: {topic}\n\n"
                f"Session notes:\n{notes_markdown[:MAX_NOTES_CHARS]}"
            ),
        },
    ]
    # The notes are AI-written, so check answers against the book itself where we can.
    book = "\n\n".join(p["text"] for p in await session_pages(pages))
    return await write_questions(_quiz_chain, messages, book or notes_markdown[:MAX_NOTES_CHARS], QUIZ_QUESTIONS)


def evaluate_quiz(
    questions: list[QuizQuestion],
    answers: dict[str, int],
) -> QuizResult:
    """Pure-Python evaluation — no LLM call."""
    if answers.keys() - {q.id for q in questions}:
        # Another tab started a newer quiz; marking these answers against it would score 0%.
        raise HTTPException(status_code=409, detail="A newer set of questions was started elsewhere. Please start again.")
    per_question = []
    correct_count = 0
    for q in questions:
        selected = answers.get(q.id)
        is_correct = selected == q.correct_index
        if is_correct:
            correct_count += 1
        per_question.append(
            PerQuestionResult(
                question_id=q.id,
                correct=is_correct,
                explanation=q.explanation,
                correct_index=q.correct_index,
            )
        )
    total = len(questions)
    score = correct_count / total if total > 0 else 0.0
    return QuizResult(
        score=score,
        total_questions=total,
        correct_count=correct_count,
        per_question=per_question,
    )
