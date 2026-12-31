"""Password hashing, sign-in sessions and the dependency that protects routes."""

import hashlib
import hmac
import os
import re
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import Header, HTTPException

from app import config
from app.services import database

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,24}$")


def valid_name(name: str) -> bool:
    """Letters in any script (with their vowel signs), and spaces, dots, apostrophes and hyphens between them."""
    if not name or len(name) > 80 or unicodedata.category(name[0])[0] != "L":
        return False
    return all(ch in " .'-" or unicodedata.category(ch)[0] in "LM" for ch in name)


MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 200

# scrypt cost. N=2^15, r=8, p=3 is one of the settings OWASP lists. Stored with each hash so it can be raised later.
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 3}
_OLD_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}  # hashes written before the cost was stored


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=2 ** 27)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = _scrypt(password, salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def _parse(stored: str):
    parts = stored.split("$")
    if len(parts) == 3:  # scrypt$salt$digest
        return _OLD_SCRYPT, parts[1], parts[2]
    _, n, r, p, salt_hex, digest_hex = parts
    cost = {"n": int(n), "r": int(r), "p": int(p)}
    if cost["n"] > 2 ** 20 or cost["r"] > 32 or cost["p"] > 16:
        raise ValueError("unreasonable cost")
    return cost, salt_hex, digest_hex


def verify_password(password: str, stored: str) -> bool:
    try:
        cost, salt_hex, digest_hex = _parse(stored)
        digest = _scrypt(password, bytes.fromhex(salt_hex), **cost)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def needs_rehash(stored: str) -> bool:
    """True for a hash made with a weaker cost than today's."""
    try:
        return _parse(stored)[0] != SCRYPT
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user_id: str) -> str:
    """Create a session and return its token. Only the token's hash is stored."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=config.SESSION_DAYS)
    database.create_session(_token_hash(token), user_id, expires.isoformat())
    return token


def end_session(token: str):
    database.delete_session(_token_hash(token))


def _bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return authorization[7:].strip()


def current_user(authorization: Optional[str] = Header(None)) -> Dict:
    """FastAPI dependency: the signed-in user, or a 401."""
    user = database.get_session_user(_token_hash(_bearer(authorization)))
    if not user:
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    return user


def current_token(authorization: Optional[str] = Header(None)) -> str:
    return _bearer(authorization)


def verified_user(authorization: Optional[str] = Header(None)) -> Dict:
    """FastAPI dependency: a signed-in user who has confirmed their email."""
    user = current_user(authorization)
    if not user["email_verified"]:
        raise HTTPException(status_code=403, detail="Confirm your email address to continue.")
    return user


# ---------- Emailed codes ----------
MAX_CODE_ATTEMPTS = 5
# A reset code is longer because guessing one takes over an account without being signed in.
CODE_DIGITS = {"verify": 6, "reset": 8}


def _code_hash(user_id: str, code: str) -> str:
    return hashlib.sha256(f"{user_id}:{code.strip()}".encode()).hexdigest()


def issue_code(user_id: str, purpose: str) -> str:
    """Create a numeric code: 6 digits to confirm an email, 8 to reset a password. Only its hash is stored."""
    digits = CODE_DIGITS[purpose]
    code = f"{secrets.randbelow(10 ** digits):0{digits}d}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=config.EMAIL_CODE_MINUTES)
    database.save_code(user_id, purpose, _code_hash(user_id, code), expires.isoformat())
    return code


def redeem_code(user_id: str, purpose: str, code: str) -> bool:
    """True if the code is right, unexpired and not over its attempt limit. A right code is used up."""
    stored = database.get_code(user_id, purpose)
    if not stored:
        return False
    if stored["expires_at"] < database.now() or stored["attempts"] >= MAX_CODE_ATTEMPTS:
        database.delete_code(stored["id"])
        return False
    if not hmac.compare_digest(stored["code_hash"], _code_hash(user_id, code)):
        database.count_code_attempt(stored["id"])
        return False
    database.delete_code(stored["id"])
    return True
