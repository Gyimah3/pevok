import base64

import pytest

from pevok.accounts import authenticator, passwords
from pevok.core.email import clean_email

RFC_SECRET = b"12345678901234567890"
KEY = "k" * 32


@pytest.mark.parametrize(
    ("at", "code"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")],
)
def test_codes_match_the_published_standard(at: int, code: str) -> None:
    """The test values of RFC 6238, last 6 digits."""
    assert authenticator.code_at(RFC_SECRET, at // 30) == code


def test_a_code_works_for_a_slow_or_fast_phone_but_only_once() -> None:
    now = 1_000_000 * 30
    for step in (999_999, 1_000_000, 1_000_001):
        code = authenticator.code_at(RFC_SECRET, step)
        assert authenticator.matching_step(RFC_SECRET, code, now, last=0) == step
        assert authenticator.matching_step(RFC_SECRET, code, now, last=step) is None
    old = authenticator.code_at(RFC_SECRET, 999_998)
    assert authenticator.matching_step(RFC_SECRET, old, now, last=0) is None


@pytest.mark.parametrize(
    "bad", ["", "12345", "1234567", "abcdef", "\u0661\u0662\u0663\u0664\u0665\u0666"]
)
def test_things_that_are_not_codes(bad: str) -> None:
    assert authenticator.matching_step(RFC_SECRET, bad, 59, last=0) is None


def test_the_secret_needs_both_the_server_key_and_the_salt() -> None:
    secret = authenticator.secret_for(KEY, "salt")
    assert len(secret) == 20
    assert secret == authenticator.secret_for(KEY, "salt")
    assert secret != authenticator.secret_for(KEY, "other")
    assert secret != authenticator.secret_for("x" * 32, "salt")


def test_the_link_names_the_company_and_survives_odd_characters() -> None:
    link = authenticator.link_for(RFC_SECRET, "R&D: Søn", "a+b@example.com")
    assert link.startswith("otpauth://totp/R%26D%20S%C3%B8n:a%2Bb%40example.com?")
    assert f"secret={base64.b32encode(RFC_SECRET).decode()}" in link
    assert "issuer=R%26D%20S%C3%B8n" in link


def test_a_password_is_checked_and_never_stored() -> None:
    stored = passwords.hash_password("correct horse battery")
    assert "correct" not in stored
    assert passwords.is_right("correct horse battery", stored)
    assert not passwords.is_right("correct horse batterz", stored)
    assert passwords.hash_password("correct horse battery") != stored


def test_the_same_letters_typed_on_another_device_still_match() -> None:
    stored = passwords.hash_password("cafe\u0301 au lait please")
    assert passwords.is_right("caf\u00e9 au lait please", stored)


@pytest.mark.parametrize("weak", ["short", "aaaaaaaaaaaaaaaa", "sam@example.com", "x" * 201])
def test_weak_passwords(weak: str) -> None:
    assert not passwords.is_strong(weak, "sam@example.com")


def test_a_long_plain_password_is_fine() -> None:
    assert passwords.is_strong("four quiet green boats", "sam@example.com")


def test_emails() -> None:
    assert clean_email("  Sam@Example.com ") == "sam@example.com"
    for bad in (
        "",
        "sam",
        "a@b@c",
        "a b@c.d",
        "a\x00@c.d",
        "sam@example",
        "sam@example.",
        "sam@.com",
    ):
        with pytest.raises(ValueError, match="not an email"):
            clean_email(bad)
