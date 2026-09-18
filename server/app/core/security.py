"""
Password hashing and session tokens for DocAssist's per-user workspaces.

Deliberately dependency-free (stdlib hashlib/hmac only) rather than pulling in
passlib/bcrypt or python-jose — this keeps `pip install` reliable on a fresh
machine, which has already been a real source of friction in this project.
PBKDF2-HMAC-SHA256 with 200k iterations is a solid, standard choice absent a
hard requirement for bcrypt/argon2.
"""

import base64
import hashlib
import hmac
import secrets
import time
from typing import Optional

from app.core.config import settings

_PBKDF2_ITERATIONS = 200_000
_TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, digest_hex = stored_hash.split("$", 1)
    except (ValueError, AttributeError):
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return hmac.compare_digest(check.hex(), digest_hex)


def _secret_key() -> str:
    key = settings.SECRET_KEY or ""
    if not key:
        raise RuntimeError("SECRET_KEY is not configured — set it in backend/.env")
    return key


def create_session_token(user_id: str) -> str:
    expiry = int(time.time()) + _TOKEN_TTL_SECONDS
    payload = f"{user_id}:{expiry}"
    sig = hmac.new(_secret_key().encode(), payload.encode(), hashlib.sha256).hexdigest()
    raw = f"{payload}:{sig}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def verify_session_token(token: str) -> Optional[str]:
    """Returns the user_id encoded in the token if it is valid and unexpired, else None."""
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        user_id, expiry_str, sig = raw.split(":", 2)
    except Exception:
        return None

    expected_sig = hmac.new(_secret_key().encode(), f"{user_id}:{expiry_str}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    if int(expiry_str) < int(time.time()):
        return None
    return user_id
