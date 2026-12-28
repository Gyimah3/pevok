"""The command line, in a folder of its own, as someone would run it."""

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.integration.fake_ai import fake_ai
from tests.local_server import Reply, Request, serve

SAMPLE = Path(__file__).parents[2] / "data" / "sample.jsonl"
SERVER = (
    "PEVOK_DATABASE_URL=postgresql+asyncpg://nobody@127.0.0.1:1/none\n"
    "PEVOK_SECRET_KEY=only-for-tests-only-for-tests-only\n"
)


def pevok(folder: Path, *args: str, before: str = "") -> subprocess.CompletedProcess[str]:
    """`before` is code that runs first. Settings come only from the folder's .env file."""
    ours = {"PEVOK", "OPENAI", "ANTHROPIC", "GOOGLE", "OPENROUTER", "OLLAMA", "LANGSMITH"}
    clean = {k: v for k, v in os.environ.items() if k.split("_")[0] not in ours}
    code = f"import sys; from pevok import cli\n{before}\nsys.exit(cli.main())"
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", code, *args], cwd=folder, env=clean, capture_output=True, text=True
    )


def try_follow_ups(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = SAMPLE.parents[1] / "scripts" / "try_follow_ups.py"
    clean = {"PATH": os.environ["PATH"]}
    return subprocess.run(  # noqa: S603
        [sys.executable, script, *args], cwd=folder, env=clean, capture_output=True, text=True
    )


def test_follow_ups_are_not_tried_at_a_cost_without_a_yes(tmp_path: Path) -> None:
    with fake_ai() as ai:
        (tmp_path / ".env").write_text(f"PEVOK_OWN_AI_URL={ai.url}\n")
        done = try_follow_ups(tmp_path, "own:some-model")
        assert (done.returncode, ai.asked) == (3, []), done.stderr[-500:]
        assert "may cost money" in done.stdout
        done = try_follow_ups(tmp_path, "own:some-model", "--yes", "--tries", "1")
        assert done.returncode == 0, done.stderr[-500:]
        assert len(ai.asked) == 12
        assert "Usable replies: 12 of 12" in done.stdout
        done = try_follow_ups(tmp_path, "own:bad-words", "--yes", "--tries", "1")
        assert "Usable replies: 0 of 12" in done.stdout


def test_bench_reaches_an_own_server_without_a_database(tmp_path: Path) -> None:
    asked: list[Request] = []

    def answer(request: Request) -> Reply:
        asked.append(request)
        return Reply(401, {"error": {"message": "Wrong key"}})

    with serve(answer) as address:
        (tmp_path / ".env").write_text(
            f"PEVOK_OWN_AI_URL={address}/v1\nPEVOK_OWN_AI_KEY=own-value\n"
        )
        done = pevok(tmp_path, "bench", str(SAMPLE), "--model", "own:some-model", "--yes")
    assert "could not score the first answer" in done.stdout, done.stderr[-500:]
    assert asked[0].path == "/v1/chat/completions"
    assert asked[0].headers["authorization"] == "Bearer own-value"
    assert json.loads(asked[0].body)["model"] == "some-model"


def test_starting_warns_about_an_address_that_has_no_effect(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        f"{SERVER}OPENAI_API_KEY=made-up-value\n"
        "OPENAI_BASE_URL=https://me:secret@gateway.example.com\n"
        "GOOGLE_GEMINI_BASE_URL=https://other.example.com\n"
    )
    stop = (
        "cli.uvicorn.run = lambda *a, **k: None\nasync def no_work(*a): pass\ncli._work = no_work"
    )
    for command in ("serve", "worker"):
        done = pevok(tmp_path, command, before=stop)
        assert done.returncode == 0, done.stderr[-500:]
        assert done.stderr.count("OPENAI_BASE_URL has no effect") == 1
        assert "PEVOK_OWN_AI_URL" in done.stderr
        assert "GOOGLE" not in done.stderr, "Google is not set up"
        assert "example.com" not in done.stdout + done.stderr
