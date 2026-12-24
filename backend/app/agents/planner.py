import asyncio
from math import ceil
from pydantic import BaseModel, Field
from app.core.llm_factory import get_structured_llm
from app.agents.prompts import PLANNER_SYSTEM_PROMPT


MAX_SESSIONS = 30  # longer plans repeat themselves and take too long to generate


class PageRange(BaseModel):
    book: int  # position in the outline, from 1
    start: int
    end: int


class SessionPlan(BaseModel):
    session_number: int
    title: str
    topic: str
    estimated_minutes: int
    focus_chapters: list[str]
    pages: list[PageRange] = Field(default_factory=list)  # OpenAI's strict schemas may refuse "= []"


class StudyPlanOutput(BaseModel):
    sessions: list[SessionPlan]
    rationale: str


_planner_chain = get_structured_llm(StudyPlanOutput, temperature=0)


async def generate_plan(
    goal_title: str,
    topic: str,
    level: str,
    deadline_days: int,
    sessions_per_week: int,
    source_titles: list[str],
    outline: str = "",
) -> StudyPlanOutput:
    """Generate a sequenced study plan using structured output via asyncio.to_thread."""
    session_count = min(ceil(deadline_days / 7 * sessions_per_week), MAX_SESSIONS)
    messages = [
        {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Goal: {goal_title}\n"
                f"Topic: {topic}\n"
                f"Level: {level}\n"
                f"Requested sessions: {session_count}\n"
                f"Knowledge sources: {', '.join(source_titles)}\n\n"
                f"What the books contain:\n{outline}"
            ),
        },
    ]
    plan = await asyncio.to_thread(_planner_chain.invoke, messages)
    plan.sessions = plan.sessions[:session_count]
    for number, session in enumerate(plan.sessions, 1):
        session.session_number = number  # the UI unlocks sessions in this order
    return plan
