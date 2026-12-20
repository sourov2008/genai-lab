"""Load versioned prompts from the repo `prompts/` directory."""

from __future__ import annotations

from pathlib import Path


def load_prompt(version: str) -> str:
    """Return a prompt file from the repo `prompts/` directory.

    Resolves ``prompts/{version}.md`` first (e.g. ``rag_answer_v1``), then
    the extraction alias ``prompts/extract_{version}.md`` (e.g. ``v1``).

    Args:
        version: File stem or extraction suffix such as ``v1`` or
            ``rag_answer_v1``.

    Returns:
        File contents with leading and trailing whitespace removed.

    Raises:
        FileNotFoundError: If neither candidate path exists.
    """
    prompts_dir = Path(__file__).resolve().parents[2] / "prompts"
    candidates = (
        prompts_dir / f"{version}.md",
        prompts_dir / f"extract_{version}.md",
    )
    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(candidates[0])
