import os
import subprocess
import sys
from pathlib import Path


def test_the_settings_file_reaches_pevok_and_the_ai_libraries(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        "PEVOK_DATABASE_URL=postgresql+asyncpg://nobody@127.0.0.1:1/none\n"
        "PEVOK_SECRET_KEY=only-for-tests-only-for-tests-only\n"
        'PEVOK_ALLOWED_ORIGINS=["http://127.0.0.1:8700"]\n'
        "OPENAI_API_KEY=from-the-file\n"
    )
    code = (
        "import os, sys; from pevok import cli\n"
        "cli.uvicorn.run = lambda *a, **k: print(os.environ['OPENAI_API_KEY'])\n"
        "sys.argv = ['pevok', 'serve']; cli.main()\n"
    )
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PEVOK_", "OPENAI_"))}
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], cwd=tmp_path, env=clean, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr[-500:]
    assert done.stdout.strip() == "from-the-file"


def test_make_serve_lets_pevok_read_the_file_itself() -> None:
    # uv's own reader drops the quotes in lists, and the server cannot start.
    assert "--env-file" not in (Path(__file__).parents[2] / "Makefile").read_text()
