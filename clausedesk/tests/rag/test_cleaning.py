"""Unit tests for contract text cleaning (`app.rag.cleaning`)."""

from __future__ import annotations

from types import SimpleNamespace

from app.rag.cleaning import (
    clean_contract_text,
    extract_source_title,
    make_source_label,
)


def test_clean_removes_form_feed() -> None:
    """Form-feed page breaks become paragraph breaks."""
    assert clean_contract_text("a\fb") == "a\n\nb"


def test_clean_collapses_excess_horizontal_space() -> None:
    """Runs of spaces or tabs collapse to a single space."""
    assert clean_contract_text("a    b\t\tc") == "a b c"


def test_clean_preserves_single_newline() -> None:
    """A single newline is clause structure and must survive."""
    assert clean_contract_text("line1\nline2") == "line1\nline2"


def test_clean_collapses_triple_newlines() -> None:
    """Three or more newlines collapse to a paragraph break."""
    assert clean_contract_text("a\n\n\n\nb") == "a\n\nb"


def test_clean_strips_per_line_whitespace() -> None:
    """Leading and trailing spaces on each line are removed."""
    assert clean_contract_text("  a  \n  b  ") == "a\nb"


def test_clean_strips_outer_whitespace() -> None:
    """The whole string is stripped after line-level cleanup."""
    assert clean_contract_text("   hello   ") == "hello"


def test_clean_does_not_lowercase_or_punctuate() -> None:
    """Casing, digits, and punctuation are left intact."""
    text = "Section 1: TERMINATION."
    assert clean_contract_text(text) == text


def test_clean_idempotent() -> None:
    """Cleaning an already-cleaned string is a no-op."""
    samples = [
        "plain",
        "line1\nline2",
        "a    b\t\tc",
        "  a  \n  b  ",
        "Section 1: TERMINATION.\f2. LIABILITY.\n\n\n\n   3. GOVERNING LAW.",
    ]
    for raw in samples:
        once = clean_contract_text(raw)
        assert clean_contract_text(once) == once


def test_clean_removes_form_feed_and_collapses() -> None:
    """Stacked form-feeds become one paragraph break after newline collapse."""
    assert clean_contract_text("a\f\f\fb") == "a\n\nb"


def test_extract_source_title_from_object() -> None:
    """An object with a non-empty title uses that title."""
    contract = SimpleNamespace(title="Co-Branding Agreement", id="ignored")
    assert extract_source_title(contract) == "Co-Branding Agreement"


def test_extract_source_title_fallback_when_title_missing() -> None:
    """Missing title falls back to contract-{full id}."""
    ident = "abcd1234-ef00-1111-2222-333333333333"
    contract = SimpleNamespace(title=None, id=ident)
    assert extract_source_title(contract) == f"contract-{ident}"


def test_extract_source_title_truncates_long() -> None:
    """Titles longer than 200 characters are truncated."""
    title = "A" * 300
    result = extract_source_title(SimpleNamespace(title=title, id="x"))
    assert len(result) <= 200
    assert result == title[:200]


def test_extract_source_title_accepts_dict() -> None:
    """Dict contracts expose title via the title key."""
    payload = {"title": "NDA Example", "id": "12345678-aaaa-bbbb-cccc-dddddddddddd"}
    assert extract_source_title(payload) == "NDA Example"


def test_extract_source_title_falls_back_to_filename_when_title_missing() -> None:
    """CUAD title lives on filename when the ORM has no title column."""
    contract = SimpleNamespace(
        title=None,
        filename="Distributor Agreement.txt",
        id=1,
    )
    assert extract_source_title(contract) == "Distributor Agreement"


def test_extract_source_title_accepts_dict_filename() -> None:
    """Dict contracts can supply filename instead of title."""
    payload = {"filename": "NDA Example.pdf", "id": 7}
    assert extract_source_title(payload) == "NDA Example"


def test_make_source_label_contains_title_and_short_id() -> None:
    """Source label includes the title and the first eight id characters."""
    contract = SimpleNamespace(
        title="Master Services Agreement",
        id="abcd1234-ef00-1111-2222-333333333333",
    )
    label = make_source_label(contract)
    assert "Master Services Agreement" in label
    assert "#abcd1234" in label
