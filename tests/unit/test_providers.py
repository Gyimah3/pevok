from typing import Any

import pytest

from pevok.providers import chat
from pevok.providers.chat import OwnAI, company_of
from pevok.providers.trouble import CannotOpen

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


def test_the_key_of_an_own_server_is_never_printed() -> None:
    assert "own-value" not in repr(OWN) + str(OWN)


def test_a_provider_we_do_not_know_is_not_opened() -> None:
    """Nobody has checked what its library does by itself."""
    with pytest.raises(CannotOpen, match="does not know the provider mistralai"):
        chat.open_model("mistralai:any")


@pytest.mark.parametrize(
    ("address", "company"),
    [
        (None, "ollama"),
        ("", "ollama"),
        (":11434", "ollama"),
        ("localhost", "ollama"),
        ("http://127.0.0.1:11434", "ollama"),
        ("127.1.2.3:11434", "ollama"),
        ("0.0.0.0", "ollama"),
        ("http://[::1]:11434", "ollama"),
        ("127.example.com", "own:127.example.com"),
        ("192.168.1.20", "own:192.168.1.20"),
        ("http://host.docker.internal:11434", "own:host.docker.internal"),
        ("https://AI.example.com/path", "own:ai.example.com"),
    ],
)
def test_ollama_on_another_computer_is_someone_else(
    address: str | None, company: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    if address is not None:
        monkeypatch.setenv("OLLAMA_HOST", address)
    assert company_of("ollama:any:7b", None) == company


@pytest.mark.parametrize(
    ("model", "company"),
    [
        ("kimi-k3:cloud", "ollama-cloud"),
        ("gpt-oss:120b-cloud", "ollama-cloud"),
        ("gpt-oss:120b", "ollama"),
        ("some/cloud", "ollama"),
        ("my-cloud", "ollama"),
    ],
)
def test_ollamas_cloud_is_not_your_own_computer(
    model: str, company: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ollama passes these on to its own company, wherever it runs."""
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    assert company_of(f"ollama:{model}", None) == company
