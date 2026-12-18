"""Span-tracked token chunking for RAG ingest (W21D1).

Defaults: ``chunk_size=512`` tokens, ``overlap=64`` tokens (~12.5%).

Why 512: fits inside ``text-embedding-3-small``'s 8k window and keeps
retrieval precision high. Contract clauses are typically 50–300 tokens, so
a clause plus its neighbour survives in one chunk.

Why 64 overlap: preserves context that would otherwise be split across a
chunk boundary.

``char_start`` / ``char_end`` are offsets into the original ``raw_text``,
computed by span tracking *during* split. Never recover spans with
``str.find`` after the fact — ``str.find`` breaks under overlap and
repeated legal boilerplate.
"""

from __future__ import annotations

from dataclasses import dataclass

import tiktoken

DEFAULT_CHUNK_SIZE = 512
DEFAULT_OVERLAP = 64

_ENCODING = tiktoken.get_encoding("cl100k_base")


@dataclass(frozen=True)
class Chunk:
    """One retrieval chunk with spans into the original source text."""

    text: str
    chunk_index: int
    char_start: int
    char_end: int
    token_count: int


@dataclass(frozen=True)
class _Piece:
    """Internal split fragment with absolute character spans."""

    text: str
    start: int
    end: int
    tokens: int


def count_tokens(text: str) -> int:
    """Return the ``cl100k_base`` token count of ``text``.

    Args:
        text: Input string.

    Returns:
        Number of tokens in the encoding used by ``text-embedding-3-small``.
    """
    return len(_ENCODING.encode(text))


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[Chunk]:
    """Split ``text`` into overlapping chunks with exact source spans.

    Args:
        text: Original document (contract ``raw_text``).
        chunk_size: Maximum tokens per chunk (default 512).
        overlap: Token overlap between adjacent chunks (default 64).

    Returns:
        Ordered chunks whose ``text`` equals
        ``text[char_start:char_end]``. Empty or whitespace-only input
        yields ``[]``.

    Raises:
        ValueError: If ``chunk_size <= 0``, ``overlap < 0``, or
            ``overlap >= chunk_size``.
    """
    if chunk_size <= 0 or overlap < 0:
        raise ValueError("chunk_size must be > 0 and overlap must be >= 0")
    if overlap >= chunk_size:
        raise ValueError("overlap must be < chunk_size")
    if not text or not text.strip():
        return []

    pieces: list[_Piece] = [
        _Piece(text=text, start=0, end=len(text), tokens=count_tokens(text))
    ]
    separators = ("\n\n", "\n", ". ", " ", "")

    for sep in separators:
        next_pieces: list[_Piece] = []
        for piece in pieces:
            if piece.tokens <= chunk_size:
                next_pieces.append(piece)
            elif sep == "":
                next_pieces.extend(_split_oversized_by_chars(piece, chunk_size))
            else:
                next_pieces.extend(_split_piece_on_sep(piece, sep))
        pieces = next_pieces

    chunks: list[Chunk] = []
    i = 0
    while i < len(pieces):
        end_idx = i
        acc_tokens = 0
        while end_idx < len(pieces) and acc_tokens + pieces[end_idx].tokens <= chunk_size:
            acc_tokens += pieces[end_idx].tokens
            end_idx += 1
        if end_idx == i:
            # Pathological leftover piece still over budget after Step A.
            end_idx = i + 1

        chunk_start = pieces[i].start
        chunk_end = pieces[end_idx - 1].end
        chunk_str = text[chunk_start:chunk_end]
        chunks.append(
            Chunk(
                text=chunk_str,
                chunk_index=len(chunks),
                char_start=chunk_start,
                char_end=chunk_end,
                token_count=count_tokens(chunk_str),
            )
        )
        if end_idx >= len(pieces):
            break

        walk_idx = end_idx - 1
        accumulated = 0
        while True:
            accumulated += pieces[walk_idx].tokens
            if accumulated >= overlap or walk_idx <= i:
                break
            walk_idx -= 1
        i = max(walk_idx, i + 1)

    return chunks


def _split_piece_on_sep(piece: _Piece, sep: str) -> list[_Piece]:
    """Split ``piece`` on ``sep``, keeping the separator on the left child."""
    parent = piece.text
    local = 0
    children: list[_Piece] = []
    while True:
        idx = parent.find(sep, local)
        if idx == -1:
            break
        sub_end = idx + len(sep)
        sub = parent[local:sub_end]
        if sub:
            children.append(
                _Piece(
                    text=sub,
                    start=piece.start + local,
                    end=piece.start + sub_end,
                    tokens=count_tokens(sub),
                )
            )
        local = sub_end
    if local < len(parent):
        sub = parent[local:]
        children.append(
            _Piece(
                text=sub,
                start=piece.start + local,
                end=piece.start + len(parent),
                tokens=count_tokens(sub),
            )
        )
    return children


def _split_oversized_by_chars(piece: _Piece, chunk_size: int) -> list[_Piece]:
    """Split a still-oversized piece into char slices of ``<= chunk_size`` tokens."""
    parent = piece.text
    n = len(parent)
    children: list[_Piece] = []
    start = 0
    while start < n:
        lo = start + 1
        hi = n
        best = start + 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if count_tokens(parent[start:mid]) <= chunk_size:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        sub = parent[start:best]
        children.append(
            _Piece(
                text=sub,
                start=piece.start + start,
                end=piece.start + best,
                tokens=count_tokens(sub),
            )
        )
        start = best
    return children
