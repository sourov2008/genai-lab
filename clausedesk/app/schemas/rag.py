"""Pydantic schemas for RAG ask requests and responses."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CitationDTO(BaseModel):
    """Verified source span for one retrieved chunk cited in an answer."""

    source: str
    contract_id: int
    chunk_id: int
    chunk_index: int
    char_start: int
    char_end: int
    similarity: float

    model_config = ConfigDict(from_attributes=True)


class RagAskRequest(BaseModel):
    """Payload for asking a question against indexed contract chunks."""

    query: str = Field(min_length=1, max_length=2000)
    contract_id: int | None = None
    k: int = Field(default=5, ge=1, le=10)
    rag: bool = True


class RagAskResponse(BaseModel):
    """Answer, citations, and PromptRun id returned by the RAG ask path."""

    answer: str
    citations: list[CitationDTO]
    rag_enabled: bool
    prompt_run_id: int | None

    model_config = ConfigDict(from_attributes=True)
