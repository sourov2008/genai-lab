"""HTTP routes for RAG question answering."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.rag import CitationDTO, RagAskRequest, RagAskResponse
from app.services import rag_service

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/ask", response_model=RagAskResponse)
async def ask_rag(
    body: RagAskRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagAskResponse:
    """Answer a question with optional RAG grounding.

    Args:
        body: Query, optional contract scope, k, and rag toggle.
        session: Request-scoped database session.
        current_user: Authenticated user (auth gate only).

    Returns:
        Answer, citations, rag flag, and PromptRun id from the service.
    """
    result = await rag_service.answer(
        session,
        query=body.query,
        user_id=current_user.id,
        k=body.k,
        contract_id=body.contract_id,
        rag=body.rag,
    )
    return RagAskResponse(
        answer=result.answer,
        citations=[
            CitationDTO(
                source=c.source,
                contract_id=c.contract_id,
                chunk_id=c.chunk_id,
                chunk_index=c.chunk_index,
                char_start=c.char_start,
                char_end=c.char_end,
                similarity=c.similarity,
            )
            for c in result.citations
        ],
        rag_enabled=result.rag_enabled,
        prompt_run_id=result.prompt_run_id,
    )
