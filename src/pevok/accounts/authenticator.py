"""Six-digit codes from an authenticator app (RFC 6238), and backup codes."""

import base64
import hashlib
import hmac
import re
import secrets
from urllib.parse import quote

import segno

STEP = 30
"""Seconds before the app shows a new code."""
BACKUP_CODES = 8
LETTERS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
"""No 0, O, 1 or I, which look alike on paper."""


def secret_for(server_key: str, salt: str) -> bytes:
    """Made from the server's key each time, so a stolen database cannot make codes."""
    return _keyed(server_key, "authenticator", salt)[:20]


def code_at(secret: bytes, step: int) -> str:
    made = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = made[-1] & 15
    number = int.from_bytes(made[start : start + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06}"


def matching_step(secret: bytes, code: str, now: float, last: int) -> int | None:
    """The step this code belongs to, if it is valid now and newer than the last one used."""
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    current = int(now) // STEP
    for step in (current - 1, current, current + 1):
        if step > last and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def link_for(secret: bytes, company: str, email: str) -> str:
    issuer = quote(company.replace(":", ""), safe="")
    label = f"{issuer}:{quote(email, safe='')}"
    return f"otpauth://totp/{label}?secret={typed_key(secret)}&issuer={issuer}"


def typed_key(secret: bytes) -> str:
    return base64.b32encode(secret).decode()


def picture_of(link: str) -> str:
    """A QR code as an image address. Always dark on white, so every phone can read it."""
    return segno.make(link, micro=False).svg_data_uri(scale=4, dark="#000", light="#fff")


def new_backup_code() -> str:
    letters = "".join(secrets.choice(LETTERS) for _ in range(10))
    return f"{letters[:5]}-{letters[5:]}"


def backup_fingerprint(server_key: str, account_id: str, code: str) -> str:
    plain = re.sub(r"[\s-]", "", code).upper()
    return _keyed(server_key, "backup code", account_id, plain).hex()


def _keyed(server_key: str, *parts: str) -> bytes:
    return hmac.new(server_key.encode(), "\0".join(parts).encode(), hashlib.sha256).digest()
