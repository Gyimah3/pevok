"""Secret keys for private links. Only the fingerprint is ever stored."""

import hashlib
import secrets


def new_key() -> str:
    return secrets.token_urlsafe(32)


def fingerprint(key: str) -> str:
    # A plain hash is enough: the key is 256 random bits, not a password.
    return hashlib.sha256(key.encode()).hexdigest()
