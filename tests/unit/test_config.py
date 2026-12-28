import pytest

from pevok.core.config import Settings


def test_an_empty_setting_means_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """The install passes on every setting, including those nobody filled in."""
    monkeypatch.setenv("PEVOK_DATABASE_URL", "postgresql+asyncpg://x")
    monkeypatch.setenv("PEVOK_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("PEVOK_KEEP_DAYS", "")
    assert Settings(_env_file=None).keep_days is None
