"""Unit tests for span-tracked RAG chunking (`app.rag.chunking`)."""

from __future__ import annotations

import pytest

from app.rag.chunking import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP,
    Chunk,
    chunk_text,
    count_tokens,
)


def _sample_contract_text(repeats: int) -> str:
    """Return ``repeats`` copies of numbered contract-like clauses.

    Args:
        repeats: How many times to repeat the paragraph block.

    Returns:
        Blocks joined by ``\\n\\n``.
    """
    paragraph = (
        "1. TERMINATION. Either party may terminate this agreement upon "
        "thirty (30) days written notice to the other party.\n"
        "2. LIABILITY. The total liability of either party under this "
        "agreement shall not exceed the fees paid in the twelve months "
        "preceding the claim.\n"
        "3. GOVERNING LAW. This agreement shall be governed by the laws "
        "of the State of Delaware, without regard to conflict of laws.\n"
        "4. CONFIDENTIALITY. Each party shall keep confidential all "
        "non-public information disclosed by the other party."
    )
    return "\n\n".join([paragraph] * repeats)


def test_empty_text_returns_empty_list() -> None:
    """Empty input yields no chunks."""
    assert chunk_text("") == []


def test_whitespace_only_returns_empty_list() -> None:
    """Whitespace-only input is treated as empty after strip."""
    assert chunk_text("   \n\n\t  ") == []


def test_short_text_returns_single_chunk() -> None:
    """Text well under the token budget is a single full-span chunk."""
    text = "1. TERMINATION. Either party may terminate this agreement."
    chunks = chunk_text(text)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert isinstance(chunk, Chunk)
    assert chunk.chunk_index == 0
    assert chunk.char_start == 0
    assert chunk.char_end == len(text)
    assert chunk.text == text
    assert chunk.token_count == count_tokens(text)


def test_long_text_returns_multiple_chunks() -> None:
    """A long contract-like document splits into two or more chunks."""
    text = _sample_contract_text(repeats=15)
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_each_chunk_within_token_budget() -> None:
    """Every chunk stays at or under DEFAULT_CHUNK_SIZE tokens.

    Pathological single-token inputs are guarded by the Step A character
    fallback; normal contract text must satisfy this strictly.
    """
    text = _sample_contract_text(repeats=15)
    for chunk in chunk_text(text):
        assert chunk.token_count <= DEFAULT_CHUNK_SIZE


def test_char_offsets_match_text() -> None:
    """Each chunk text is an exact slice of the original source."""
    text = _sample_contract_text(repeats=15)
    for chunk in chunk_text(text):
        assert text[chunk.char_start : chunk.char_end] == chunk.text


def test_overlap_preserved_between_adjacent_chunks() -> None:
    """Adjacent chunks overlap in original character coordinates.

    Overlap is approximate because merge walks whole pieces, so token
    overlap is bounded above by about 2x DEFAULT_OVERLAP rather than
    asserted equal to the config.
    """
    source = _sample_contract_text(repeats=15)
    chunks = chunk_text(source)
    assert len(chunks) >= 2
    for n in range(len(chunks) - 1):
        left = chunks[n]
        right = chunks[n + 1]
        assert right.char_start < left.char_end
        overlap_slice = source[right.char_start : left.char_end]
        assert overlap_slice != ""
        assert overlap_slice in left.text
        assert overlap_slice in right.text
        overlap_tokens = count_tokens(overlap_slice)
        assert 0 < overlap_tokens <= 2 * DEFAULT_OVERLAP


def test_overlap_gte_chunk_size_raises() -> None:
    """overlap equal to or larger than chunk_size is invalid."""
    text = "abc" * 200
    with pytest.raises(ValueError):
        chunk_text(text, chunk_size=100, overlap=100)
    with pytest.raises(ValueError):
        chunk_text(text, chunk_size=100, overlap=150)


def test_invalid_parameters_raise() -> None:
    """Non-positive chunk_size or negative overlap raises ValueError."""
    with pytest.raises(ValueError):
        chunk_text("hello", chunk_size=0)
    with pytest.raises(ValueError):
        chunk_text("hello", chunk_size=-1)
    with pytest.raises(ValueError):
        chunk_text("hello", overlap=-1)


def test_token_count_matches_count_tokens() -> None:
    """Stored token_count matches a fresh count of chunk.text."""
    text = _sample_contract_text(repeats=15)
    for chunk in chunk_text(text):
        assert chunk.token_count == count_tokens(chunk.text)


def test_sequential_chunk_indices() -> None:
    """chunk_index is 0..n-1 with no gaps."""
    text = _sample_contract_text(repeats=15)
    chunks = chunk_text(text)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
