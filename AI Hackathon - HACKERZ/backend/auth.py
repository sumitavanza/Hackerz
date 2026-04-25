"""Lightweight session-based auth: PBKDF2-HMAC password hashing + signed cookies."""
from __future__ import annotations

import hashlib
import secrets
from typing import Optional

from fastapi import Request, HTTPException, status

PBKDF2_ITERATIONS = 200_000
HASH_ALGO = "sha256"


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """Return (hex hash, hex salt). Salt is generated if not provided."""
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac(
        HASH_ALGO,
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    )
    return h.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    expected, _ = hash_password(password, salt)
    return secrets.compare_digest(expected, password_hash)


def current_user(request: Request) -> dict:
    """FastAPI dependency: 401 if no session."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return user


def optional_user(request: Request) -> Optional[dict]:
    return request.session.get("user")
