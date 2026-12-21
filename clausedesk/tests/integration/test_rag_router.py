"""Integration tests for POST /rag/ask (mocked rag_service.answer)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from httpx import AsyncClient

from app.core.security import get_current_user
from app.main import app
from app.models import User
from app.services.rag_service import Citation, RagAnswer

_ASK_URL = "/rag/ask"


async def test_rag_ask_requires_auth(client: AsyncClient) -> None:
    """POST /rag/ask without a current user returns 401.

    Args:
        client: In-process HTTP client (auth override removed for this call).
    """
    app.dependency_overrides.pop(get_current_user, None)
    response = await client.post(
        _ASK_URL,
        json={"query": "What is the governing law?"},
    )
    assert response.status_code in {401, 403}


async def test_rag_ask_happy_path_with_rag(client: AsyncClient) -> None:
    """Authenticated RAG ask maps service output onto the response body.

    Args:
        client: In-process HTTP client with fake current user.
    """
    fake = RagAnswer(
        answer="The governing law is Illinois [1].",
        citations=[
            Citation(
                source="LIMEENERGYCO (#1)",
                contract_id=1,
                chunk_id=33,
                chunk_index=32,
                char_start=37240,
                char_end=39031,
                similarity=0.287,
            )
        ],
        rag_enabled=True,
        prompt_run_id=42,
    )
    with patch(
        "app.services.rag_service.answer",
        new_callable=AsyncMock,
        return_value=fake,
    ) as mock_answer:
        response = await client.post(
            _ASK_URL,
            json={
                "query": "What is the governing law?",
                "contract_id": 1,
                "k": 5,
                "rag": True,
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "The governing law is Illinois [1]."
    assert len(data["citations"]) == 1
    assert data["citations"][0]["chunk_id"] == 33
    assert data["rag_enabled"] is True
    assert data["prompt_run_id"] == 42
    mock_answer.assert_awaited_once()
    kwargs = mock_answer.await_args.kwargs
    assert kwargs["query"] == "What is the governing law?"
    assert kwargs["user_id"] == 1
    assert kwargs["k"] == 5
    assert kwargs["contract_id"] == 1
    assert kwargs["rag"] is True


async def test_rag_ask_no_rag_mode(client: AsyncClient) -> None:
    """rag=false returns an empty citation list and rag_enabled false.

    Args:
        client: In-process HTTP client with fake current user.
    """
    fake = RagAnswer(
        answer="General answer.",
        citations=[],
        rag_enabled=False,
        prompt_run_id=43,
    )
    with patch(
        "app.services.rag_service.answer",
        new_callable=AsyncMock,
        return_value=fake,
    ):
        response = await client.post(
            _ASK_URL,
            json={"query": "q", "rag": False},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["citations"] == []
    assert data["rag_enabled"] is False


async def test_rag_ask_k_out_of_bounds_422(client: AsyncClient) -> None:
    """k=0 and k=11 are rejected by Pydantic before the service runs.

    Args:
        client: In-process HTTP client with fake current user.
    """
    too_small = await client.post(_ASK_URL, json={"query": "q", "k": 0})
    too_large = await client.post(_ASK_URL, json={"query": "q", "k": 11})
    assert too_small.status_code == 422
    assert too_large.status_code == 422


async def test_rag_ask_empty_query_422(client: AsyncClient) -> None:
    """Empty query is rejected by Pydantic min_length.

    Args:
        client: In-process HTTP client with fake current user.
    """
    response = await client.post(_ASK_URL, json={"query": ""})
    assert response.status_code == 422


async def test_rag_ask_defaults_applied(client: AsyncClient) -> None:
    """Omitted optional fields use schema defaults contract_id=None, k=5, rag=True.

    Args:
        client: In-process HTTP client with fake current user.
    """
    fake = RagAnswer(
        answer="anything",
        citations=[],
        rag_enabled=True,
        prompt_run_id=1,
    )
    with patch(
        "app.services.rag_service.answer",
        new_callable=AsyncMock,
        return_value=fake,
    ) as mock_answer:
        response = await client.post(_ASK_URL, json={"query": "anything"})

    assert response.status_code == 200
    data = response.json()
    assert data["rag_enabled"] is True
    kwargs = mock_answer.await_args.kwargs
    assert kwargs["user_id"] == 1
    assert kwargs["contract_id"] is None
    assert kwargs["k"] == 5
    assert kwargs["rag"] is True


async def test_rag_ask_cross_user_isolation(client: AsyncClient) -> None:
    """Router forwards user_id=99; empty retrieval is returned as 200 with no PromptRun.

    Args:
        client: In-process HTTP client whose auth override is replaced for this call.
    """

    async def override_user_99() -> User:
        return User(id=99, email="other@test.com")

    app.dependency_overrides[get_current_user] = override_user_99
    fake = RagAnswer(
        answer="This contract has no chunk index.",
        citations=[],
        rag_enabled=True,
        prompt_run_id=None,
    )
    with patch(
        "app.services.rag_service.answer",
        new_callable=AsyncMock,
        return_value=fake,
    ) as mock_answer:
        response = await client.post(
            _ASK_URL,
            json={"query": "test", "contract_id": 1, "k": 5, "rag": True},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["citations"] == []
    assert data["prompt_run_id"] is None
    mock_answer.assert_awaited_once()
    assert mock_answer.await_args.kwargs["user_id"] == 99
