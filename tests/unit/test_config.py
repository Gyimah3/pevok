import pytest

from pevok.core.config import Settings


def test_an_empty_setting_means_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """The install passes on every setting, including those nobody filled in."""
    monkeypatch.setenv("PEVOK_DATABASE_URL", "postgresql+asyncpg://x")
    monkeypatch.setenv("PEVOK_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("PEVOK_KEEP_DAYS", "")
    assert Settings(_env_file=None).keep_days is None


@pytest.mark.parametrize(
    "url", ["ai.example.com", "file:///etc/hosts", "https://", "https://me:secret@ai.example.com"]
)
def test_the_own_ai_address_must_be_a_plain_web_address(url: str) -> None:
    with pytest.raises(ValueError, match="own_ai_url") as error:
        Settings(_env_file=None, database_url="x", secret_key="x" * 32, own_ai_url=url)
    assert "secret@" not in str(error.value)
