"""PageIndex retriever — navigate a locally stored document tree using LLM reasoning.

Loads the JSON tree saved by pageindex_builder, flattens it to a section
skeleton (id + title + summary), asks the LLM to pick the most relevant
section IDs for the query, then returns the full text of those sections as
RetrievedChunk objects.

All failures return [] — never raise — so the hybrid retriever falls back
to vector-only without disruption.
"""
import asyncio
import json
from app.core.logging import get_logger
import re
from pathlib import Path
from typing import Optional

from app.agents.prompts import PAGEINDEX_TREE_SEARCH_PROMPT
from app.config import settings
from app.ingestion.pdf_extractor import extract_pdf
from app.core.llm_factory import chunk_text, get_llm
from app.models.schemas import RetrievedChunk

logger = get_logger(__name__)

MAX_SECTION_PAGES = 6

def _tree_path(doc_id: str) -> Path:
    return Path(settings.upload_dir) / f"{doc_id}_tree.json"


def _load_tree(doc_id: str) -> Optional[dict]:
    """Load the saved JSON tree for doc_id. Returns None if not found."""
    path = _tree_path(doc_id)
    if not path.exists():
        logger.warning("PageIndex: tree file not found for doc_id=%s", doc_id)
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_sections(doc_id: Optional[str]) -> list[dict]:
    """Every section of a book in reading order, or [] if it has no outline."""
    tree = _load_tree(doc_id) if doc_id else None

    def walk(nodes):
        for node in nodes:
            yield {**node, "summary": node.get("summary") or node.get("prefix_summary") or ""}
            yield from walk(node.get("nodes") or [])

    return list(walk((tree or {}).get("structure") or []))


def _section_passages(node: dict, doc_id: str) -> list[tuple[int, str]]:
    """(page, text) for a section's opening pages, so an answer can cite the exact page."""
    start, end = node.get("start_index") or 1, node.get("end_index") or 1
    summary = node.get("summary") or node.get("prefix_summary") or ""
    passages = []
    if end - start >= MAX_SECTION_PAGES and summary:
        passages.append((start, f"Summary of '{node.get('title')}' (p.{start}-{end}): {summary}"))
    pdf = Path(settings.upload_dir) / f"{doc_id}.pdf"
    if pdf.exists():
        pages, _ = extract_pdf(str(pdf), start, min(end, start + MAX_SECTION_PAGES - 1))
        passages += [(p["page_number"], p["text"]) for p in pages]
    elif text := node.get("text"):
        passages.append((start, text))
    return passages


def _flatten_skeleton(nodes: list, depth: int = 0) -> str:
    """Recursively flatten tree nodes to a compact id→title→summary outline."""
    lines = []
    indent = "  " * depth
    for node in nodes:
        node_id = node.get("node_id", "?")
        title = node.get("title", "")
        summary = (node.get("summary") or "")[:200]
        lines.append(f"{indent}[{node_id}] {title}: {summary}")
        children = node.get("nodes") or []
        if children:
            lines.append(_flatten_skeleton(children, depth + 1))
    return "\n".join(lines)


def _collect_nodes_by_ids(nodes: list, target_ids: set) -> list:
    """Walk the tree depth-first and return nodes whose id is in target_ids."""
    result = []
    for node in nodes:
        if node.get("node_id") in target_ids:
            result.append(node)
        children = node.get("nodes") or []
        if children:
            result.extend(_collect_nodes_by_ids(children, target_ids))
    return result


async def _ask_llm_for_node_ids(skeleton: str, query: str, top_k: int) -> list[str]:
    """Call the LLM to select relevant section IDs from the document outline."""
    prompt = PAGEINDEX_TREE_SEARCH_PROMPT.format(
        tree_skeleton=skeleton,
        query=query,
        top_k=top_k,
    )
    reply = await get_llm(temperature=0).ainvoke([{"role": "user", "content": prompt}])
    content = chunk_text(reply)

    # Extract a JSON array from the response (guard against prose wrapping).
    match = re.search(r"\[.*?\]", content, re.DOTALL)
    if not match:
        logger.warning("PageIndex: LLM returned no JSON array: %r", content[:200])
        return []
    return json.loads(match.group())


async def fetch_pageindex_chunks(
    doc_id: str,
    query: str,
    source_id: str,
    source_title: str,
    top_k: int = 5,
) -> list:
    """Retrieve relevant chunks from a locally stored PageIndex tree.

    1. Load the JSON tree from disk.
    2. Flatten the tree to a skeleton outline.
    3. Ask the LLM to pick the top_k most relevant section IDs.
    4. Extract the full text from those sections.
    5. Return as RetrievedChunk list ordered by LLM rank.

    Args:
        doc_id: The source_id used as the tree filename stem.
        query: The user's search query.
        source_id: Knowledge source UUID (for RetrievedChunk metadata).
        source_title: Human-readable source title (for RetrievedChunk metadata).
        top_k: Maximum number of sections to return.

    Returns:
        List of RetrievedChunk; empty list on any failure.
    """
    if doc_id is None:
        return []

    try:
        tree = _load_tree(doc_id)
        if tree is None:
            return []

        nodes = tree.get("structure") or []
        if not nodes:
            logger.warning("PageIndex: empty structure in tree for doc_id=%s", doc_id)
            return []

        skeleton = _flatten_skeleton(nodes)
        node_ids = await _ask_llm_for_node_ids(skeleton, query, top_k)
        if not node_ids:
            return []

        logger.debug(
            "PageIndex: LLM selected node_ids=%s for doc_id=%s", node_ids, doc_id
        )

        # Preserve LLM-ranked order: id → rank position.
        id_rank = {nid: rank for rank, nid in enumerate(node_ids)}
        target_ids = set(node_ids)
        matched = _collect_nodes_by_ids(nodes, target_ids)

        matched.sort(key=lambda n: id_rank.get(n.get("node_id", ""), len(node_ids)))
        chunks, seen = [], set()
        for rank, node in enumerate(matched[:top_k]):
            for page, text in await asyncio.to_thread(_section_passages, node, doc_id):
                if (page, text) in seen:  # neighbouring sections share pages
                    continue
                seen.add((page, text))
                chunks.append(
                    RetrievedChunk(
                        source_id=source_id,
                        source_title=source_title,
                        content=text,
                        page_number=page,
                        section_title=node.get("title"),
                        relevance_score=1.0 / (1 + rank),
                        retrieval_method="pageindex",
                    )
                )
        return chunks

    except Exception as exc:
        logger.error("PageIndex retrieval failed (doc_id=%s): %s", doc_id, exc)
        return []
