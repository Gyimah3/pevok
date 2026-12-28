"""Keeps the project in order: each part may only use the parts listed for it."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2] / "src" / "pevok"

MAY_USE: dict[str, set[str]] = {
    "core": set(),
    "providers": set(),
    "scoring": {"core"},
    "benchmark": {"scoring"},
    "db": {"core"},
    "events": {"db"},
    "jobs": {"db"},
    "accounts": {"core", "db"},
    "interviews": {"core", "db", "events", "jobs"},
    "practice": {"core", "db"},
    "ai": {"core", "db", "interviews", "providers"},
    "realtime": {"accounts", "core", "db", "events", "interviews"},
    "api": {
        "accounts",
        "ai",
        "core",
        "db",
        "events",
        "interviews",
        "jobs",
        "practice",
        "providers",
        "realtime",
    },
    "cli": {
        "accounts",
        "ai",
        "core",
        "db",
        "api",
        "jobs",
        "interviews",
        "benchmark",
        "scoring",
        "providers",
    },
}


def part_of(path: Path) -> str:
    return path.relative_to(ROOT).parts[0].removesuffix(".py")


def used_parts(path: Path) -> set[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path}: write imports in full"
            names.append(node.module or "")
        elif isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
    return {name.split(".")[1] for name in names if name.startswith("pevok.")}


def test_every_part_only_uses_what_it_may() -> None:
    files = [p for p in ROOT.rglob("*.py") if p.name != "__init__.py"]
    assert {part_of(p) for p in files} == set(MAY_USE), "Add new parts to MAY_USE and the docs"
    wrong = {
        f"{p.relative_to(ROOT)} uses {part}"
        for p in files
        for part in used_parts(p) - MAY_USE[part_of(p)] - {part_of(p)}
    }
    assert not wrong
