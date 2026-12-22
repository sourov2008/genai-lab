"""Password hashing, JWT helpers, and the current-user dependency."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.models import User

security = HTTPBearer(auto_error=False)

# passlib 1.7.3+ bcrypt_sha256 v2 (HMAC-SHA256 then bcrypt).
_BCRYPT_SHA256_V2 = re.compile(
    r"^\$bcrypt-sha256\$v=2,t=2b,r=(\d{1,2})\$([^$]{22})\$([^$]{31})$"
)


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt (``$2b$``).

    Args:
        password: The password to hash.

    Returns:
        The bcrypt hash string.
    """
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def get_password_hash(password: str) -> str:
    """Hash a plaintext password with bcrypt.

    Args:
        password: The password to hash.

    Returns:
        The bcrypt hash string.
    """
    return hash_password(password)


def _verify_passlib_bcrypt_sha256(plain_password: str, hashed_password: str) -> bool:
    """Verify a passlib ``bcrypt_sha256`` v2 hash without importing passlib."""
    match = _BCRYPT_SHA256_V2.match(hashed_password)
    if match is None:
        return False
    rounds, salt, digest = match.group(1), match.group(2), match.group(3)
    wrapped = hmac.new(
        salt.encode("ascii"),
        plain_password.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    key = base64.b64encode(wrapped)
    bcrypt_hash = f"$2b${int(rounds):02d}${salt}{digest}".encode("ascii")
    try:
        return bcrypt.checkpw(key, bcrypt_hash)
    except ValueError:
        return False


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plaintext password against a stored hash.

    Accepts new ``$2b$`` bcrypt hashes and existing passlib
    ``$bcrypt-sha256$`` hashes (pre-W23D5 accounts). Placeholders return False.

    Args:
        plain_password: Password supplied by the user.
        hashed_password: Stored hash.

    Returns:
        True if the password matches the hash.
    """
    if hashed_password.startswith("$bcrypt-sha256$"):
        return _verify_passlib_bcrypt_sha256(plain_password, hashed_password)
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(data: dict) -> str:
    """Encode a JWT with an expiration from settings.

    Args:
        data: Claims to include in the token (copied before encoding).

    Returns:
        Encoded JWT string.
    """
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_expire_minutes
    )
    to_encode["exp"] = expire
    return jwt.encode(
        to_encode,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT.

    Args:
        token: Encoded JWT string.

    Returns:
        The decoded claims dictionary.
    """
    settings = get_settings()
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
    )


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> User:
    """Resolve the authenticated user from a bearer token or cookie.

    Args:
        request: Incoming HTTP request (cookie fallback for the HTML UI).
        db: Request-scoped database session.
        credentials: Optional HTTP Bearer credentials from Swagger or API clients.

    Returns:
        The authenticated `User` row.

    Raises:
        HTTPException: 401 if the token is missing, invalid, or the user
            does not exist.
    """
    token = (
        credentials.credentials
        if credentials is not None
        else request.cookies.get("access_token")
    )
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        payload = decode_access_token(token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        ) from exc
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        user_pk = int(user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        ) from exc
    result = await db.execute(select(User).where(User.id == user_pk))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return user
