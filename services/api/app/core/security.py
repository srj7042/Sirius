import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)

# Allowed JWT algorithm is strictly hardcoded. Never accept 'none'.
ALLOWED_JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id with a unique random salt."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash."""
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> Optional[str]:
    """Validate password length (8-128 chars, all characters permitted)."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    return None


def create_access_token(user_id: str, session_id: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed HS256 JWT access token with explicit exp claim."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: Dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "type": "access",
        "iat": now,
        "exp": expire,
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, settings.resolved_jwt_secret(), algorithm=ALLOWED_JWT_ALGORITHM)


def create_refresh_token(user_id: str, session_id: str) -> str:
    """Create a signed HS256 JWT refresh token with explicit exp claim."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload: Dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "type": "refresh",
        "iat": now,
        "exp": expire,
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, settings.resolved_jwt_secret(), algorithm=ALLOWED_JWT_ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> Optional[Dict[str, Any]]:
    """Verify and decode a JWT using hardcoded HS256; reject 'none' and expired tokens."""
    settings = get_settings()
    try:
        unverified_header = jwt.get_unverified_header(token)
        if unverified_header.get("alg") != ALLOWED_JWT_ALGORITHM:
            return None
        payload = jwt.decode(
            token,
            settings.resolved_jwt_secret(),
            algorithms=[ALLOWED_JWT_ALGORITHM],
            options={"require": ["exp", "sub", "sid", "type"]},
        )
        if payload.get("type") != expected_type:
            return None
        return payload
    except jwt.PyJWTError:
        return None


def hash_token(token: str) -> str:
    """One-way SHA-256 hash for storing session/linking tokens safely."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically random CSRF token."""
    return secrets.token_urlsafe(32)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive tokens (e.g. GitHub OAuth tokens) at rest using Fernet."""
    settings = get_settings()
    f = Fernet(settings.resolved_encryption_key().encode("utf-8"))
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> Optional[str]:
    """Decrypt sensitive tokens stored at rest."""
    settings = get_settings()
    f = Fernet(settings.resolved_encryption_key().encode("utf-8"))
    try:
        return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None
