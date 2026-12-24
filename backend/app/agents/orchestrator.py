import uuid
import json
from datetime import datetime, timezone
from sqlalchemy import select
from app.core.database import get_session
from app.models.db_models import KnowledgeSource, StudyGoal, StudySession
from app.retrieval.outline import books_outline
from app.agents.planner import generate_plan, StudyPlanOutput


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_goal_with_plan(
    title: str,
    topic: str,
    level: str,
    deadline_days: int,
    sessions_per_week: int,
    source_ids: list[str],
) -> dict:
    """Create a study goal, generate session plan via Planner agent, persist to Postgres."""
    # Fetch source titles for prompt context
    source_titles: list[str] = []
    if source_ids:
        async with get_session() as session:
            rows = (
                await session.execute(
                    select(KnowledgeSource).where(KnowledgeSource.id.in_(source_ids))
                )
            ).scalars().all()
        source_titles = [row.title for row in rows if row.title is not None]

    # Generate plan via LLM
    plan_output: StudyPlanOutput = await generate_plan(
        goal_title=title,
        topic=topic,
        level=level,
        deadline_days=deadline_days,
        sessions_per_week=sessions_per_week,
        source_titles=source_titles,
        outline=await books_outline(source_ids),
    )

    goal_id = str(uuid.uuid4())

    async with get_session() as session:
        # Insert goal
        session.add(
            StudyGoal(
                id=goal_id,
                title=title,
                topic=topic,
                level=level,
                deadline_days=deadline_days,
                sessions_per_week=sessions_per_week,
                knowledge_source_ids=json.dumps(source_ids),
                status="active",
                created_at=_now(),
            )
        )
        # Insert sessions from plan
        for sess in plan_output.sessions:
            session_id = str(uuid.uuid4())
            session.add(
                StudySession(
                    id=session_id,
                    goal_id=goal_id,
                    session_number=sess.session_number,
                    title=sess.title,
                    topic=sess.topic,
                    estimated_minutes=sess.estimated_minutes,
                    pages=json.dumps([
                        {"source_id": source_ids[p.book - 1], "start": p.start, "end": p.end}
                        for p in sess.pages
                        if 1 <= p.book <= len(source_ids)
                    ]),
                    status="pending",
                    created_at=_now(),
                )
            )
        await session.commit()

    return {
        "goal_id": goal_id,
        "session_count": len(plan_output.sessions),
        "rationale": plan_output.rationale,
    }


async def get_goal_plan(goal_id: str) -> dict | None:
    """Retrieve a goal and all its sessions. Data access lives in goals_repo."""
    from app.repositories.goals_repo import get_goal_with_sessions
    return await get_goal_with_sessions(goal_id)
