"""Normalize CUAD/PDF contract text before RAG chunking.

CUAD ``raw_text`` is extracted from PDFs. Common artifacts are form-feed
(``\\f``) page breaks, column-formatting runs of spaces/tabs, and
per-line leading/trailing whitespace.

We normalize those without destroying clause structure: newlines stay
meaningful for recursive character splitting in ``app.rag.chunking``.
We do not lowercase, strip punctuation, remove digits, join lines, or
collapse single newlines — numbered clauses and ``. `` separators must
reach ``chunk_text`` intact.

Citation labels prefer ``title``, then ``Contract.filename`` (this project
stores the CUAD title there, e.g. ``Agreement.txt``), then ``contract-{id}``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_MULTI_HSPACE = re.compile(r"[ \t]{3,}")
_TABS = re.compile(r"\t+")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SOURCE_TITLE_MAX = 200
_SOURCE_ID_PREFIX = 8


def clean_contract_text(raw: str) -> str:
    """Return ``raw`` with PDF artifacts removed, clause structure kept.

    Args:
        raw: Original contract text (possibly PDF-extracted).

    Returns:
        Cleaned text. Idempotent: ``clean_contract_text(clean_contract_text(x))``
        equals ``clean_contract_text(x)``.
    """
    text = raw.replace("\f", "\n\n")
    text = _MULTI_HSPACE.sub(" ", text)
    text = _TABS.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MULTI_NEWLINE.sub("\n\n", text)
    return text.strip()


def extract_source_title(contract_obj: Any) -> str:
    """Return a citation title from a contract object or mapping.

    Args:
        contract_obj: Object or dict with ``title``, ``filename``, and ``id``.

    Returns:
        Stripped title, at most 200 characters. Empty/missing title
        uses ``Path(filename).stem``, then ``contract-{id}``.
    """
    title = _field(contract_obj, "title")
    if title is not None:
        cleaned = str(title).strip()
        if cleaned:
            return cleaned[:_SOURCE_TITLE_MAX]
    filename = _field(contract_obj, "filename")
    if filename is not None:
        stem = Path(str(filename)).stem.strip()
        if stem:
            return stem[:_SOURCE_TITLE_MAX]
    ident = _field(contract_obj, "id")
    fallback = f"contract-{ident}"
    return fallback[:_SOURCE_TITLE_MAX]


def make_source_label(contract_obj: Any) -> str:
    """Return ``{title} (#{short_id})`` for ``ContractChunk.source``.

    Args:
        contract_obj: Same shapes as ``extract_source_title``.

    Returns:
        Human-readable source label with an 8-character id prefix.
    """
    title = extract_source_title(contract_obj)
    ident = _field(contract_obj, "id")
    short_id = str(ident)[:_SOURCE_ID_PREFIX]
    return f"{title} (#{short_id})"


def _field(obj: Any, name: str) -> Any:
    """Read ``name`` from a mapping or attribute, else ``None``."""
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)
