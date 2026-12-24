import asyncio
import re

import httpx

from sqlalchemy import select, update
from app.core.database import get_session
from app.models.db_models import StudyGoal, StudySession

NOTION_BASE_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
MAX_RETRIES = 3
MAX_TEXT = 2000  # characters per text item (Notion limit)
MAX_BLOCKS = 100  # blocks per request (Notion limit)


def _make_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


async def _send_with_backoff(
    client: httpx.AsyncClient, url: str, json: dict, headers: dict, method: str = "post"
) -> dict:
    """Send to Notion with exponential backoff on 429 rate-limit responses.

    Retries up to MAX_RETRIES times. Delays are 2^attempt seconds:
    attempt 0 -> sleep(1s), attempt 1 -> sleep(2s), attempt 2 -> sleep(4s).
    After all retries are exhausted, makes one final attempt and raises on failure.
    """
    for attempt in range(MAX_RETRIES):
        response = await getattr(client, method)(url, json=json, headers=headers)
        if response.status_code == 429:
            await asyncio.sleep(2 ** attempt)
            continue
        response.raise_for_status()
        return response.json()

    # Final attempt after MAX_RETRIES retries were all rate-limited
    response = await getattr(client, method)(url, json=json, headers=headers)
    response.raise_for_status()
    return response.json()


def notes_to_blocks(markdown: str) -> list[dict]:
    """Convert notes to Notion blocks, one per line, within Notion's text size limit."""
    blocks = []
    for line in markdown.splitlines():
        text = re.sub(r"\*\*|__|`", "", line).strip()
        if not text or set(text) <= {"-", "*", "_"}:
            continue
        kind = "paragraph"
        if match := re.match(r"(#+)\s+(.*)", text):
            kind, text = f"heading_{min(len(match[1]), 3)}", match[2]
        elif match := re.match(r"[-*+]\s+(.*)", text):
            kind, text = "bulleted_list_item", match[1]
        elif match := re.match(r"\d+[.)]\s+(.*)", text):
            kind, text = "numbered_list_item", match[1]
        for i in range(0, len(text), MAX_TEXT):
            rich_text = [{"type": "text", "text": {"content": text[i : i + MAX_TEXT]}}]
            blocks.append({"object": "block", "type": kind, kind: {"rich_text": rich_text}})
    return blocks


async def _create_page(client, headers, parent_id: str, title: str, blocks: list[dict]) -> dict:
    page = await _send_with_backoff(
        client,
        f"{NOTION_BASE_URL}/pages",
        {
            "parent": {"page_id": parent_id},
            "properties": {"title": {"title": [{"type": "text", "text": {"content": title}}]}},
            "children": blocks[:MAX_BLOCKS],
        },
        headers,
    )
    for i in range(MAX_BLOCKS, len(blocks), MAX_BLOCKS):
        await _send_with_backoff(
            client,
            f"{NOTION_BASE_URL}/blocks/{page['id']}/children",
            {"children": blocks[i : i + MAX_BLOCKS]},
            headers,
            method="patch",
        )
    return page


async def run_notion_export(goal_id: str, api_key: str, parent_page_id: str) -> str | None:
    """Create a Notion page for the goal with one child page per session.

    Returns the page URL and saves it on the goal, or None if the goal doesn't exist.
    """
    async with get_session() as session:
        goal = await session.get(StudyGoal, goal_id)
        if goal is None:
            return None
        sessions = (
            await session.execute(
                select(StudySession)
                .where(StudySession.goal_id == goal_id)
                .order_by(StudySession.session_number, StudySession.followup_for.is_not(None))
            )
        ).scalars().all()

    headers = _make_headers(api_key)
    async with httpx.AsyncClient(timeout=30.0) as client:
        page = await _create_page(client, headers, parent_page_id, goal.title, [])
        for s in sessions:
            title = f"{'Practice' if s.followup_for else 'Session'} {s.session_number}: {s.title}"
            await _create_page(client, headers, page["id"], title, notes_to_blocks(s.notes_markdown or ""))

    async with get_session() as session:
        await session.execute(
            update(StudyGoal).where(StudyGoal.id == goal_id).values(notion_page_url=page["url"])
        )
        await session.commit()
    return page["url"]
