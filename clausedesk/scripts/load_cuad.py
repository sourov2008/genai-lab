"""Load unique CUAD contracts for an existing registered user.

Example::

    python scripts/load_cuad.py --user-email demo@demo.com
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models import Contract, User
from app.models.contract import ContractStatus

logger = logging.getLogger(__name__)

_CUAD_JSON_URL = "https://huggingface.co/datasets/theatticusproject/cuad/resolve/main/CUAD_v1/CUAD_v1.json"


def load_unique_contracts(limit: int = 50) -> list[dict[str, str]]:
    """Download CUAD JSON and return unique contracts by title.

    Keeps the longest combined paragraph text for each title.

    Args:
        limit: Maximum number of unique contracts to return.

    Returns:
        Dicts with keys `name` and `raw_text`. Empty list on download failure.
    """
    print("⏳ Downloading CUAD dataset (this may take a minute)...")
    
    unique: dict[str, dict[str, str]] = {}
    
    try:
        # সরাসরি JSON ডাউনলোড করা হচ্ছে (HuggingFace datasets এর ঝামেলা এড়াতে)
        with urllib.request.urlopen(_CUAD_JSON_URL) as response:
            raw_data = response.read().decode("utf-8")
            data = json.loads(raw_data)
    except Exception as e:
        print(f"❌ Failed to download dataset: {e}")
        return []

    print("✅ Download complete. Parsing contracts...")

    # SQuAD ফরম্যাট পার্স করা
    for item in data.get("data", []):
        title = item.get("title", "unknown_contract")
        paragraphs = item.get("paragraphs", [])
        
        # একটি কন্ট্রাক্টের সব প্যারাগ্রাফ মিলিয়ে পুরো টেক্সট বানানো
        full_text = "\n\n".join(p.get("context", "") for p in paragraphs)
        
        if not full_text.strip():
            continue
            
        existing = unique.get(title)
        if existing is not None:
            if len(full_text) > len(existing["raw_text"]):
                existing["raw_text"] = full_text
            continue
            
        if len(unique) >= limit:
            break
            
        unique[title] = {"name": title, "raw_text": full_text}
        
    return list(unique.values())


async def seed_database(
    contracts: list[dict[str, str]],
    user_email: str,
) -> None:
    """Insert missing contracts for an existing user.

    Args:
        contracts: Unique contract dicts from `load_unique_contracts`.
        user_email: Registered account that will own the contracts.

    Raises:
        SystemExit: If no user exists with ``user_email``.
    """
    async with get_session_factory()() as session:
        result = await session.execute(select(User).where(User.email == user_email))
        user = result.scalar_one_or_none()
        if user is None:
            print(
                f"User not found: {user_email}. "
                "Register first via POST /auth/register or /ui/signup.",
                file=sys.stderr,
            )
            raise SystemExit(1)

        print(f"Using user {user.email} (id={user.id})")
        created = 0
        skipped = 0
        for contract in contracts:
            filename = f"{contract['name']}.txt"
            existing = await session.execute(
                select(Contract).where(
                    Contract.filename == filename,
                    Contract.user_id == user.id,
                )
            )
            if existing.scalar_one_or_none() is not None:
                skipped += 1
                continue
            session.add(
                Contract(
                    user_id=user.id,
                    filename=filename,
                    raw_text=contract["raw_text"],
                    status=ContractStatus.READY.value,
                )
            )
            created += 1

        await session.commit()
        print(
            f"🎉 Database seeded for {user.email} (id={user.id}): "
            f"created {created}, skipped {skipped}."
        )


def _parse_args() -> argparse.Namespace:
    """Parse CLI flags."""
    parser = argparse.ArgumentParser(
        description="Load unique CUAD contracts for an existing user.",
    )
    parser.add_argument(
        "--user-email",
        required=True,
        help="Email of a user already registered via POST /auth/register or /ui/signup",
    )
    return parser.parse_args()


async def main() -> None:
    """Load CUAD contracts and attach them to --user-email."""
    args = _parse_args()
    contracts = load_unique_contracts(limit=50)
    print(f"📄 Loaded {len(contracts)} unique contracts from CUAD.")
    await seed_database(contracts, args.user_email)
    print("✅ Seeding complete.")


if __name__ == "__main__":
    asyncio.run(main())
