from typing import Any

import pytest

from pevok.providers import chat
from pevok.providers.chat import OwnAI, company_of

OWN = OwnAI("https://ai.example.com/v1", "own-value")


@pytest.mark.parametrize("name", ["gpt", ":x", "openai:"])
def test_a_model_needs_a_provider_and_a_name(name: str) -> None:
    with pytest.raises(ValueError, match="provider:model"):
        chat.open_model(name)


def test_a_missing_key_gives_one_clear_line(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError, match="Could not open openai:any"):
        chat.open_model("openai:any")


def test_a_companys_own_server_never_gets_the_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "belongs-to-openai")
    for own, sent in ((OWN, "own-value"), (OwnAI("http://127.0.0.1:1234/v1"), "none")):
        model: Any = chat.open_model("own:any/model", own)
        assert model.model_name == "any/model"
        assert str(model.openai_api_base) == own.url
        assert model.openai_api_key.get_secret_value() == sent


def test_an_own_server_needs_an_address() -> None:
    with pytest.raises(ValueError, match="PEVOK_OWN_AI_URL"):
        chat.open_model("own:any")


def test_an_own_server_at_a_new_address_is_someone_else() -> None:
    assert company_of("openai:any:tag", OWN) == "openai"
    assert company_of("own:any", OWN) == "own:ai.example.com"
    assert company_of("own:any", OwnAI("https://other.example.com")) == "own:other.example.com"
