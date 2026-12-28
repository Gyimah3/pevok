import re

PART = r"[^@\s\x00-\x1f"
PATTERN = rf"{PART}]+@{PART}.]+(\.{PART}.]+)+"


def clean_email(text: str) -> str:
    email = text.strip().lower()
    if len(email) > 254 or not re.fullmatch(PATTERN, email):
        raise ValueError("That is not an email address")
    return email
