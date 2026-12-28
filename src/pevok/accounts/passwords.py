"""Passwords, kept only as slow hashes."""

import base64
import hashlib
import hmac
import secrets
import unicodedata

SHORTEST, LONGEST = 12, 200
N, R, P = 2**16, 8, 2
"""64 MB of memory for each guess, as OWASP advises for scrypt."""


def is_strong(password: str, email: str) -> bool:
    return (
        SHORTEST <= len(password) <= LONGEST
        and len(set(password)) >= 5
        and password.lower() != email
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    made = _scrypt(password, salt, N, R, P)
    return "$".join(["scrypt", str(N), str(R), str(P), _text(salt), _text(made)])


def is_right(password: str, stored: str) -> bool:
    _, n, r, p, salt, made = stored.split("$")
    again = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    return hmac.compare_digest(again, base64.b64decode(made))


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # One letter can be typed in several ways. Make them the same first.
    typed = unicodedata.normalize("NFKC", password).encode("utf-8", "replace")
    return hashlib.scrypt(typed, salt=salt, n=n, r=r, p=p, maxmem=2 * 128 * n * r, dklen=32)


def _text(raw: bytes) -> str:
    return base64.b64encode(raw).decode()
