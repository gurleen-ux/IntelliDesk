import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Union

import bcrypt
from jose import jwt

from app.core.config import settings

logger = logging.getLogger(__name__)
_runtime_secret: Optional[str] = None


def get_jwt_secret() -> str:
    global _runtime_secret
    if settings.JWT_SECRET:
        return settings.JWT_SECRET
    if _runtime_secret is None:
        _runtime_secret = secrets.token_urlsafe(48)
        logger.warning("JWT_SECRET not set: using a random per-process secret. Set JWT_SECRET in .env for stable logins.")
    return _runtime_secret


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def _legacy_hash(password: str) -> str:
    return hashlib.sha256(f"intellidesk_salt_{password}".encode("utf-8")).hexdigest()


def is_legacy_hash(hashed: str) -> bool:
    return not hashed.startswith("$2")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if is_legacy_hash(hashed_password):
        return secrets.compare_digest(_legacy_hash(plain_password), hashed_password)
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8")[:72], hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: Union[str, Any], role: str, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    return jwt.encode({"exp": expire, "sub": str(subject), "role": role}, get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_jwt_secret(), algorithms=[settings.JWT_ALGORITHM])
