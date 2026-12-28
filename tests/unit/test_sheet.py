import csv
from pathlib import Path

import pytest

from pevok.benchmark.sheet import add_scores, write_sheet
from pevok.scoring.models import Level
from tests.unit.test_benchmark import item


def fill(path: Path, levels: list[str]) -> None:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        out = csv.DictWriter(file, rows[0].keys())
        out.writeheader()
        out.writerows({**r, "level": x} for r, x in zip(rows, levels, strict=True))


def test_a_filled_sheet_adds_that_persons_scores(tmp_path: Path) -> None:
    items = [item(n, Level.SHOWN, Level.SHOWN, human={}) for n in range(2)]
    path = tmp_path / "ama.csv"
    write_sheet(items, path)
    fill(path, ["Partly shown", "not shown"])
    scored = add_scores(items, "ama", path)
    assert [x.human for x in scored] == [{"ama": Level.PARTLY}, {"ama": Level.NOT_SHOWN}]


def test_the_sheet_hides_other_scores_and_variants(tmp_path: Path) -> None:
    items = [
        item(0, Level.PARTLY, Level.PARTLY, turns=["Some words"]),
        item(1, Level.SHOWN, Level.SHOWN, id="v", variant_of="i0", variant="name"),
    ]
    path = tmp_path / "s.csv"
    write_sheet(items, path)
    text = path.read_text(encoding="utf-8-sig")
    assert "partly" not in text
    assert len(text.splitlines()) == 2


def test_an_answer_cannot_run_as_a_spreadsheet_formula(tmp_path: Path) -> None:
    path = tmp_path / "s.csv"
    write_sheet([item(0, Level.SHOWN, Level.SHOWN, turns=['=HYPERLINK("x")'])], path)
    with path.open(encoding="utf-8-sig", newline="") as file:
        assert next(csv.DictReader(file))["answer"].startswith("'=")


@pytest.mark.parametrize("bad", ["", "great"])
def test_a_missing_or_unknown_level_is_refused(tmp_path: Path, bad: str) -> None:
    items = [item(0, Level.SHOWN, Level.SHOWN, human={})]
    path = tmp_path / "s.csv"
    write_sheet(items, path)
    fill(path, [bad])
    with pytest.raises(ValueError, match="i0"):
        add_scores(items, "ama", path)
