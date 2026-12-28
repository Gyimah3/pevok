import unicodedata


def visible(text: str) -> str:
    """Drops invisible characters, which can hide instructions from human readers."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")
