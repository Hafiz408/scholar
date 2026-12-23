from typing import Annotated, Literal

import httpx
from app.core.logging import get_logger
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, select

from app.agents.orchestrator import create_goal_with_plan, get_goal_plan
from app.agents.notion_mcp import run_notion_export
from app.config import settings
from app.core.database import get_session
from app.models.db_models import CumulativeTest, KnowledgeSource, StudyGoal, StudySession, to_dict
from app.models.schemas import GoalSummary
from app.agents.session_chat import session_thread_id
from app.repositories.super_threads_repo import delete_saved_messages
from app.repositories.goals_repo import list_goals_with_progress

logger = get_logger(__name__)

router = APIRouter(prefix="/goals", tags=["goals"])


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class CreateGoalRequest(BaseModel):
    title: Name
    topic: Name
    level: Literal["beginner", "intermediate", "advanced"]
    deadline_days: int = Field(ge=1, le=365)
    sessions_per_week: int = Field(ge=1, le=7)
    source_ids: list[str] = Field(min_length=1)


@router.get("", response_model=list[GoalSummary])
async def list_goals() -> list[dict]:
    """List all study goals with per-goal session progress."""
    return await list_goals_with_progress()


@router.post("", status_code=201)
async def create_goal(body: CreateGoalRequest) -> dict:
    """Create a study goal and generate its session plan via the Planner agent."""
    async with get_session() as session:
        ready = (
            await session.execute(
                select(KnowledgeSource.id).where(
                    KnowledgeSource.id.in_(body.source_ids), KnowledgeSource.status == "ready"
                )
            )
        ).scalars().all()
    if set(ready) != set(body.source_ids):
        raise HTTPException(status_code=422, detail="Choose sources that have finished indexing")

    result = await create_goal_with_plan(
        title=body.title,
        topic=body.topic,
        level=body.level,
        deadline_days=body.deadline_days,
        sessions_per_week=body.sessions_per_week,
        source_ids=body.source_ids,
    )
    return result


@router.get("/{goal_id}")
async def get_goal(goal_id: str) -> dict:
    """Retrieve a goal and its full ordered session plan."""
    result = await get_goal_plan(goal_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return result


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(goal_id: str) -> None:
    """Delete a goal with its sessions, chats and tests."""
    async with get_session() as session:
        session_ids = (
            await session.scalars(select(StudySession.id).where(StudySession.goal_id == goal_id))
        ).all()
        await delete_saved_messages(session, [session_thread_id(i) for i in session_ids])
        for model in (CumulativeTest, StudySession):
            await session.execute(delete(model).where(model.goal_id == goal_id))
        result = await session.execute(delete(StudyGoal).where(StudyGoal.id == goal_id))
        await session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Goal not found")


@router.post("/{goal_id}/adapt")
async def manual_adapt(goal_id: str) -> dict:
    """Manually trigger adaptive replanning for all failed sessions of a goal."""
    # Fetch all completed sessions with quiz_score < 65% for this goal
    async with get_session() as session:
        rows = (
            await session.execute(
                select(StudySession)
                .where(
                    StudySession.goal_id == goal_id,
                    StudySession.status == "complete",
                    StudySession.quiz_score < 0.65,
                )
                .order_by(StudySession.session_number, StudySession.followup_for.is_not(None))
            )
        ).scalars().all()

    failed_sessions = [to_dict(r) for r in rows]

    if not failed_sessions:
        return {"followup_sessions_added": 0, "followup_sessions": []}

    added = []
    for sess in failed_sessions:
        try:
            from app.agents.adaptive_planner import handle_quiz_failure
            result = await handle_quiz_failure(sess["id"])
            if result["followup_session_added"]:
                added.append(result["followup_session"])
        except Exception as e:
            logger.error("adapt failed for session %s: %s", sess["id"], e)

    return {"followup_sessions_added": len(added), "followup_sessions": added}


@router.post("/{goal_id}/export/notion")
async def export_to_notion(goal_id: str) -> dict:
    """Export the plan and session notes to Notion and return the new page's URL."""
    if not settings.notion_api_key or not settings.notion_parent_page_id:
        raise HTTPException(
            status_code=400,
            detail="Notion isn't connected. Set NOTION_API_KEY and NOTION_PARENT_PAGE_ID in .env.",
        )
    try:
        url = await run_notion_export(
            goal_id, settings.notion_api_key, settings.notion_parent_page_id
        )
    except httpx.HTTPError as exc:
        logger.exception("Notion export failed for goal %s", goal_id)
        raise HTTPException(
            status_code=502,
            detail="Notion refused the export. Check that the page is shared with your integration.",
        ) from exc
    if url is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"url": url}
