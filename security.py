"""Password hashing and session token helpers, built entirely on Python's
standard library (hashlib/hmac/secrets) so the project has no external
security-critical dependencies."""

import hashlib
import hmac
import secrets

ITERATIONS = 260_000


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS
    )
    return f"{salt}${digest.hex()}"


def verify_password(password, stored_hash):
    try:
        salt, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored_hash)


def new_session_token():
    return secrets.token_urlsafe(32)

