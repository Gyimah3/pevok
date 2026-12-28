import re


def clean_email(text: str) -> str:
    email = text.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s\x00-\x1f]+@[^@\s\x00-\x1f]+", email):
        raise ValueError("That is not an email address")
    return email
