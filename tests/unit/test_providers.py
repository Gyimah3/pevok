import pytest

from pevok.providers import chat


@pytest.mark.parametrize("name", ["gpt", ":x", "openai:"])
def test_a_model_needs_a_provider_and_a_name(name: str) -> None:
    with pytest.raises(ValueError, match="provider:model"):
        chat.open_model(name)


def test_a_missing_key_gives_one_clear_line(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError, match="Could not open openai:any"):
        chat.open_model("openai:any")
