"""PageIndex builder — build a hierarchical document tree using the open-source PageIndex library.

Calls page_index_main() locally (no cloud service required). The resulting tree
is saved as JSON to data/uploads/<source_id>_tree.json and the source_id is
returned as the doc_id for later retrieval.

All failures return None so the vector-only pipeline continues unblocked.
"""
import asyncio
import json
import sys
import threading
from pathlib import Path
from typing import Optional

from app.config import settings
from app.core.llm_factory import chunk_text, get_llm
from app.core.logging import get_logger

logger = get_logger(__name__)

# PageIndex summarises every section at once, which trips provider rate limits.
_llm_slots = threading.BoundedSemaphore(4)


def _complete(model, prompt, chat_history=None, return_finish_reason=False):
    """Stand-in for PageIndex's litellm call, so it uses the app's provider, key and limits."""
    messages = [*(chat_history or []), {"role": "user", "content": prompt}]
    with _llm_slots:
        reply = get_llm(temperature=0).invoke(messages)
    if not return_finish_reason:
        return chunk_text(reply)
    meta = reply.response_metadata
    cut_off = (meta.get("stop_reason") or meta.get("finish_reason")) in ("max_tokens", "length")
    return chunk_text(reply), "max_output_reached" if cut_off else "finished"


async def _acomplete(model, prompt):
    return await asyncio.to_thread(_complete, model, prompt)


def _tree_path(source_id: str) -> Path:
    return Path(settings.upload_dir) / f"{source_id}_tree.json"


def _build_tree_sync(file_path: str) -> dict:
    """Synchronous PageIndex call. Runs in asyncio.to_thread to avoid blocking."""
    from pageindex import ConfigLoader, page_index_main, utils

    # page_index star-imports utils, so each module holds its own reference.
    for module in (utils, sys.modules["pageindex.page_index"]):
        module.llm_completion = _complete
        module.llm_acompletion = _acomplete
        module.count_tokens = lambda text, model=None: len(text or "") // 4

    opt = ConfigLoader().load()
    # PageIndex checks these against the STRING 'yes' (not truthiness); passing
    # Python True silently disables them, producing a tree with no node_id/summary/text
    # — which makes tree navigation impossible. Must be the string 'yes'.
    opt.if_add_node_id = "yes"
    opt.if_add_node_text = "yes"
    opt.if_add_node_summary = "yes"

    return page_index_main(file_path, opt)


async def build_pageindex_tree(
    file_path: Optional[str],
    doc_title: str,
    source_id: str = "",
) -> Optional[str]:
    """Build a PageIndex tree from a PDF and save it to disk.

    Args:
        file_path: Local path to the PDF. None means a URL source — skipped immediately.
        doc_title: Human-readable title used for logging.
        source_id: The knowledge source UUID; used to name the tree file.

    Returns:
        source_id on success (used as pageindex_doc_id in the DB), None on any failure.
    """
    if file_path is None:
        logger.info("PageIndex: skipping URL source for '%s'", doc_title)
        return None

    try:
        if _tree_path(source_id).exists():  # re-indexing doesn't change the outline
            return source_id
        logger.info("PageIndex: building tree for '%s'", doc_title)
        tree = await asyncio.to_thread(_build_tree_sync, file_path)

        out = _tree_path(source_id)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
        logger.info("PageIndex: saved tree → %s", out)
        return source_id

    except Exception as exc:
        logger.warning(
            "PageIndex failed for '%s': %s — falling back to vector-only",
            doc_title,
            exc,
        )
        return None


def delete_pageindex_doc(doc_id: str) -> None:
    """Delete the locally stored tree file. Never raises."""
    try:
        path = _tree_path(doc_id)
        if path.exists():
            path.unlink()
            logger.info("PageIndex: deleted tree %s", path)
    except Exception as exc:
        logger.warning("PageIndex: delete failed for doc_id=%s: %s", doc_id, exc)
