"""Tests for evaluate_quiz (pure Python, no LLM) and generate_quiz (mocked LLM)."""
import pytest
from unittest.mock import MagicMock, patch
from app.agents.quiz_agent import (
    QuizQuestion,
    evaluate_quiz,
    generate_quiz,
)


def _make_questions(n: int = 3) -> list[QuizQuestion]:
    return [
        QuizQuestion(
            id=f"q{i}",
            question=f"Question {i}?",
            options=["A", "B", "C", "D"],
            correct_index=0,
            explanation=f"A is correct for {i}.",
        )
        for i in range(1, n + 1)
    ]


class TestEvaluateQuiz:
    def test_all_correct_score_is_one(self):
        questions = _make_questions(5)
        answers = {q.id: 0 for q in questions}  # correct_index=0 for all
        result = evaluate_quiz(questions, answers)
        assert result.score == 1.0
        assert result.correct_count == 5
        assert result.total_questions == 5

    def test_all_wrong_score_is_zero(self):
        questions = _make_questions(5)
        answers = {q.id: 3 for q in questions}  # wrong — correct_index=0
        result = evaluate_quiz(questions, answers)
        assert result.score == 0.0
        assert result.correct_count == 0

    def test_partial_score(self):
        questions = _make_questions(4)
        answers = {
            "q1": 0,  # correct
            "q2": 0,  # correct
            "q3": 2,  # wrong
            "q4": 1,  # wrong
        }
        result = evaluate_quiz(questions, answers)
        assert result.correct_count == 2
        assert result.score == pytest.approx(0.5)

    def test_missing_answer_counts_as_wrong(self):
        questions = _make_questions(2)
        result = evaluate_quiz(questions, {})  # no answers submitted
        assert result.correct_count == 0
        assert result.score == 0.0

    def test_per_question_count_matches(self):
        questions = _make_questions(5)
        answers = {q.id: 0 for q in questions}
        result = evaluate_quiz(questions, answers)
        assert len(result.per_question) == 5

    def test_per_question_reveals_correct_index(self):
        questions = _make_questions(1)
        result = evaluate_quiz(questions, {"q1": 2})  # wrong answer
        pq = result.per_question[0]
        assert pq.correct is False
        assert pq.correct_index == 0  # revealed after submission
        assert pq.explanation == "A is correct for 1."

    def test_empty_questions_returns_zero_score(self):
        result = evaluate_quiz([], {})
        assert result.score == 0.0
        assert result.total_questions == 0


@pytest.mark.asyncio
async def test_generate_quiz_calls_chain_and_returns_questions():
    """generate_quiz returns list[QuizQuestion] from mocked chain."""
    mock_questions = _make_questions(5)
    mock_output = MagicMock()
    mock_output.questions = mock_questions

    with patch(
        "app.agents.quiz_agent._quiz_chain",
        new=MagicMock(invoke=MagicMock(return_value=mock_output)),
    ):
        result = await generate_quiz(
            session_id="sess-1",
            notes_markdown="# Biology\n\nPhotosynthesis converts light to energy.",
            topic="Biology",
            level="beginner",
        )

    assert len(result) == 5
    assert all(isinstance(q, QuizQuestion) for q in result)


def test_finalize_shuffles_options_but_keeps_the_answer():
    """Students must not be able to pass by always picking the same position."""
    from app.agents.quiz_agent import QuizQuestion, finalize_questions

    def question(options):
        return QuizQuestion(id="q1", question="?", options=options, correct_index=1, explanation="")

    done = finalize_questions([question(["a", "right", "c", "d"]) for _ in range(200)])
    assert all(q.options[q.correct_index] == "right" for q in done)
    assert {q.correct_index for q in done} == {0, 1, 2, 3}
    assert len({q.id for q in done}) == 200
    assert finalize_questions([question(["a", "a", "b", "c"]), question(["a", "b"])]) == []


@pytest.mark.real_answer_check
@pytest.mark.asyncio
async def test_disputed_answers_are_dropped_and_lengths_are_balanced():
    """A wrong answer key misleads students, and an always-longest answer lets them guess."""
    from unittest.mock import MagicMock, patch

    from app.agents import quiz_agent
    from app.agents.quiz_agent import CheckedAnswer, CheckedAnswers, QuizQuestion

    def question(name, options):
        return QuizQuestion(id="x", question=name, options=options, correct_index=0, explanation="")

    def check(messages):
        # Agrees with everything except the question named "wrong key".
        listing = messages[1]["content"].split("Questions:")[1]
        answers = []
        for block in listing.strip().split("\n\n"):
            right = next(i for i, line in enumerate(block.split("\n")[1:]) if "right" in line)
            answers.append(-1 if "wrong key" in block else right)
        return CheckedAnswers(answers=[
            CheckedAnswer(number=i, quote="", mismatch="", answer=a) for i, a in enumerate(answers, 1)
        ])

    longest = [question(f"longest {n}", ["right and by far the longest", "a", "b", "c"]) for n in range(4)]
    shortest = [question(f"shortest {n}", ["right", "a longer one", "b longer one", "c longer one"])
                for n in range(2)]
    disputed = question("wrong key", ["right", "a longer one", "b", "c"])
    with patch.object(quiz_agent, "_check_chain", MagicMock(invoke=check)):
        kept = await quiz_agent.pick_questions([*longest, disputed, *shortest], "text", 4)
    names = [q.question.split()[0] for q in kept]
    assert sorted(names) == ["longest", "longest", "shortest", "shortest"]


@pytest.mark.asyncio
async def test_quiz_is_checked_against_the_book_not_only_the_notes(monkeypatch):
    """Notes are AI-written, so an error in them must not confirm itself."""
    from test_final_test_agent import (
        StudySession,
        _make_session_factory,
        _seed_goal_and_two_complete_sessions,
    )

    from app.agents import quiz_agent
    from app.routers.quiz import generate_session_quiz

    _, s1_id, s2_id = await _seed_goal_and_two_complete_sessions()
    factory, engine = _make_session_factory()
    async with factory() as session:
        for sid, pages in ((s1_id, "planned"), (s2_id, None)):
            row = await session.get(StudySession, sid)
            row.notes_markdown, row.pages = "the notes", pages
        await session.commit()
    await engine.dispose()

    checked = []

    async def book(pages_json):
        return [{"text": "page one"}, {"text": "page two"}] if pages_json == "planned" else []

    async def pick(questions, text, count):
        checked.append(text)
        return questions[:count]

    monkeypatch.setattr(quiz_agent, "session_pages", book)
    monkeypatch.setattr(quiz_agent, "pick_questions", pick)
    chain = MagicMock(invoke=MagicMock(return_value=MagicMock(questions=_make_questions(5))))
    monkeypatch.setattr(quiz_agent, "_quiz_chain", chain)

    await generate_session_quiz(s1_id)
    await generate_session_quiz(s2_id)

    assert checked == ["page one\n\npage two", "the notes"]
    assert "the notes" in chain.invoke.call_args_list[0].args[0][1]["content"]


@pytest.mark.real_answer_check
@pytest.mark.asyncio
async def test_checked_answers_are_matched_by_number_not_position(monkeypatch):
    """A model may answer out of order or skip one; neither may shift answers onto other questions."""
    from app.agents import quiz_agent
    from app.agents.quiz_agent import CheckedAnswer, CheckedAnswers

    def check(messages):
        listing = messages[1]["content"].split("Questions:")[1].strip().split("\n\n")
        answers = []
        for block in listing:
            head, *options = block.split("\n")
            number = int(head.split(".")[0])
            right = next(i for i, line in enumerate(options) if line.endswith("] A"))
            answers.append(CheckedAnswer(number=number, quote="", mismatch="", answer=right))
        skipped = next(a for a, block in zip(answers, listing) if "Question 2?" in block)
        return CheckedAnswers(answers=[a for a in reversed(answers) if a is not skipped])

    monkeypatch.setattr(quiz_agent, "_check_chain", MagicMock(invoke=check))
    kept = await quiz_agent.pick_questions(_make_questions(3), "text", 3)

    assert sorted(q.question for q in kept) == ["Question 1?", "Question 3?"]


def test_answers_to_replaced_questions_are_refused_not_marked_wrong():
    from fastapi import HTTPException
    from app.agents.quiz_agent import QuizQuestion, evaluate_quiz

    current = [QuizQuestion(id="new", question="q", options=["a", "b", "c", "d"], correct_index=0, explanation="")]
    with pytest.raises(HTTPException) as refused:
        evaluate_quiz(current, {"old": 0})
    assert refused.value.status_code == 409


async def test_a_short_quiz_is_tried_again_and_the_longer_one_kept(monkeypatch):
    from unittest.mock import MagicMock
    from app.agents import quiz_agent

    batches = iter([["a"], ["b", "c", "d"]])

    async def pick(*_):
        return next(batches)

    monkeypatch.setattr(quiz_agent, "pick_questions", pick)
    assert await quiz_agent.write_questions(MagicMock(), [], "book", 5) == ["b", "c", "d"]
