"""A spreadsheet each person fills in alone, without seeing anyone else's scores."""

import csv
from collections.abc import Sequence
from pathlib import Path

from pevok.benchmark.data import Item
from pevok.scoring.models import Level

COLUMNS = ["id", "question", "looking_for", "answer", "level"]
WORDS = {
    "shown": Level.SHOWN,
    "partly": Level.PARTLY,
    "partly shown": Level.PARTLY,
    "not shown": Level.NOT_SHOWN,
}


def _safe(text: str) -> str:
    """Stops a spreadsheet from running a cell as a formula."""
    return f"'{text}" if text.lstrip().startswith(("=", "+", "-", "@")) else text


def _originals(items: Sequence[Item]) -> list[Item]:
    return [item for item in items if item.variant_of is None]


def write_sheet(items: Sequence[Item], path: Path) -> None:
    # The byte order mark makes Excel read accents correctly.
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        sheet = csv.writer(file)
        sheet.writerow(COLUMNS)
        for item in _originals(items):
            cells = [
                item.id,
                item.question.text,
                item.question.looking_for,
                "\n\n".join(item.turns),
            ]
            sheet.writerow([*map(_safe, cells), ""])


def add_scores(items: Sequence[Item], person: str, path: Path) -> list[Item]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        written = {row["id"]: (row["level"] or "").strip().lower() for row in csv.DictReader(file)}
    scored = []
    for item in items:
        if item.variant_of is not None:
            scored.append(item)
            continue
        level = WORDS.get(written.get(_safe(item.id), ""))
        if level is None:
            raise ValueError(f"{item.id} needs one of: shown, partly shown, not shown")
        scored.append(item.model_copy(update={"human": {**item.human, person: level}}))
    return scored
