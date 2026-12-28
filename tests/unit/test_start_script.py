"""The first thing a new person runs must say plainly what to do when Docker is not ready."""

import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "install" / "start.sh"


def start(folder: Path, docker: str) -> subprocess.CompletedProcess[str]:
    """Runs a copy of the script with a pretend Docker, so nothing real is started."""
    (folder / "install").mkdir()
    shutil.copy(SCRIPT, folder / "install")
    pretend = folder / "bin" / "docker"
    pretend.parent.mkdir()
    pretend.write_text(f"#!/bin/sh\n{docker}\n")
    pretend.chmod(0o755)
    return subprocess.run(  # noqa: S603 - our own script, with a made-up email
        ["/bin/sh", str(folder / "install" / "start.sh"), "you@example.com"],
        env={"PATH": f"{pretend.parent}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_docker_is_installed_but_not_open(tmp_path: Path) -> None:
    done = start(tmp_path, 'case "$1" in info) exit 1 ;; esac')
    assert done.returncode == 1
    assert "Open Docker Desktop" in done.stderr
    assert not (tmp_path / "install" / ".env").exists()


def test_docker_is_missing(tmp_path: Path) -> None:
    done = start(tmp_path, "exit 127")
    assert done.returncode == 1
    assert "Install Docker first" in done.stderr


def test_a_ready_docker_starts_pevok(tmp_path: Path) -> None:
    done = start(tmp_path, "exit 0")
    assert done.returncode == 0
    assert "Pevok is running: http://127.0.0.1:8700/hire" in done.stdout
