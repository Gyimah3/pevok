from dotenv import dotenv_values


def test_settings_file_keeps_other_lines_and_replaces_duplicates(tmp_path):
    from pevok.cli import write_settings

    path = tmp_path / "settings"
    path.write_text("# title\nX=1\nOLD=a\nexport OLD=b\n")
    write_settings(path, {"OLD": "private'key", "NEW": "value"})
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_text().startswith("# title\nX=1\n")
    assert path.read_text().count("OLD=") == 1
    assert dotenv_values(path) == {"OLD": "private'key", "NEW": "value", "X": "1"}


def test_unsafe_line_does_not_change_file(tmp_path):
    import pytest

    from pevok.cli import write_settings

    path = tmp_path / "settings"
    path.write_text("KEEP=x")
    with pytest.raises(ValueError):
        write_settings(path, {"NEW": "text\nEXTRA=wrong"})
    assert path.read_text() == "KEEP=x"


def test_one_interrupt_exits_a_blocking_prompt(tmp_path):
    from tests.unit.test_cli import pevok

    before = """
import os, signal
os.environ.update(PEVOK_DATABASE_URL="unused",PEVOK_SECRET_KEY="test"*10)
sys.stdin.isatty=sys.stdout.isatty=lambda: True
def interrupted(prompt):
    signal.raise_signal(signal.SIGINT)
    print("continued after interrupt")
    return "y"
async def ask(settings):
    import builtins
    builtins.input=interrupted
    cli.yes("Continue?")
    return 0
cli.run_connect=ask
"""
    result = pevok(tmp_path, "connect", before=before)
    assert "continued after interrupt" not in result.stdout
    assert "Setup cancelled" in result.stdout
    assert "Traceback" not in result.stderr
