import asyncio
import pytest
import app.core.database as db


def pytest_configure(config):
    config.addinivalue_line("markers", "real_answer_check: keep the answer check active")
    config.addinivalue_line("markers", "integration: marks tests as integration tests (require live APIs)")


@pytest.fixture(autouse=True)
def _reset_async_engine():
    """Dispose + clear the cached async engine/sessionmaker before each test.

    The async engine is bound to the event loop it was created on.  Each
    ``asyncio.run(...)`` call creates a NEW event loop, so a cached engine from
    a previous call will fail with "got Future attached to a different loop".
    Resetting the globals here forces ``get_async_engine()`` to create a fresh
    engine bound to whatever loop the current test is using.
    """
    # Tear down any engine left over from a previous test.
    old_engine = db._async_engine
    db._async_engine = None
    db._async_sessionmaker = None

    if old_engine is not None:
        try:
            asyncio.run(old_engine.dispose())
        except Exception:
            pass

    yield

    # Tear down whatever the test created.
    eng = db._async_engine
    db._async_engine = None
    db._async_sessionmaker = None
    if eng is not None:
        try:
            asyncio.run(eng.dispose())
        except Exception:
            pass


@pytest.fixture(autouse=True)
def _agreeing_answer_check(monkeypatch, request):
    """Mocked questions have no real text to check against, so skip the model's second pass."""
    if "real_answer_check" in request.keywords:
        return
    import app.agents.quiz_agent as quiz_agent
    import app.agents.test_agent as test_agent

    async def pick(questions, text, count):
        return quiz_agent.finalize_questions(questions)[:count]

    monkeypatch.setattr(quiz_agent, "pick_questions", pick)
    monkeypatch.setattr(test_agent, "pick_questions", pick)
