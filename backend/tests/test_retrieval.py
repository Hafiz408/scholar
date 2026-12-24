import pytest
from app.retrieval.router import RouterDecision
from unittest.mock import patch
from app.retrieval.hybrid_retriever import merge_results, retrieve
from app.models.schemas import RetrievedChunk, RetrievalResult


def make_chunk(content, score, method):
    return RetrievedChunk(
        source_id="src-1",
        source_title="Test Book",
        content=content,
        relevance_score=score,
        retrieval_method=method,
    )


def test_ranked_lists_take_turns_without_repeats():
    """A long section or a single book must not crowd out an exact word match."""
    def chunks(*names):
        return [make_chunk(n, 1.0, "vector") for n in names]

    merged = merge_results(chunks("a1", "a2", "a3"), chunks("b1", "a1"), chunks("c1"))
    assert [c.content for c in merged] == ["a1", "b1", "c1", "a2", "a3"]
    assert merge_results([], []) == []


@pytest.mark.asyncio
async def test_retrieve_routes_to_vector_strategy():
    """retrieve() dispatches to vector_search when strategy is 'vector'."""
    expected_chunks = [make_chunk("vector result", 0.9, "vector")]

    with patch("app.retrieval.hybrid_retriever.classify_query", return_value=RouterDecision(strategy="vector")):
        with patch("app.retrieval.hybrid_retriever.vector_search", return_value=expected_chunks):
            result = await retrieve("What is DNA?", ["src-1"], top_k=5)

    assert isinstance(result, RetrievalResult)
    assert result.strategy_used == "vector"
    assert result.chunks == expected_chunks


@pytest.mark.asyncio
async def test_retrieve_hybrid_calls_both_retrievers_concurrently():
    """retrieve() with hybrid strategy calls both retrievers and merges results."""
    pi_chunks = [make_chunk("pageindex result", 0.8, "pageindex")]
    vec_chunks = [make_chunk("vector result", 0.7, "vector")]

    async def mock_pageindex(*args, **kwargs):
        return pi_chunks

    with patch("app.retrieval.hybrid_retriever.classify_query", return_value=RouterDecision(strategy="hybrid")):
        with patch("app.retrieval.hybrid_retriever.vector_search", return_value=vec_chunks):
            with patch("app.retrieval.hybrid_retriever.fetch_pageindex_chunks", side_effect=mock_pageindex):
                with patch(
                    "app.retrieval.hybrid_retriever._get_sources_with_pageindex",
                    return_value=[("doc-1", "src-1", "Book")]
                ):
                    result = await retrieve("hybrid query", ["src-1"], top_k=5)

    assert result.strategy_used == "hybrid"
    assert len(result.chunks) >= 1  # merged results returned


@pytest.mark.asyncio
async def test_empty_pageindex_result_falls_back_to_vector():
    """Finding no section must not leave the model with no context."""
    vec = [make_chunk("from vector", 0.8, "vector")]

    async def no_sections(*_):
        return []

    hybrid = "app.retrieval.hybrid_retriever"
    with patch(f"{hybrid}.classify_query", return_value=RouterDecision(strategy="pageindex")), \
         patch(f"{hybrid}._get_sources_with_pageindex", return_value=[("d", "s1", "Book")]), \
         patch(f"{hybrid}.fetch_pageindex_chunks", side_effect=no_sections), \
         patch(f"{hybrid}.vector_search", return_value=vec):
        result = await retrieve("where is X?", ["s1"])
    assert [c.content for c in result.chunks] == ["from vector"]
