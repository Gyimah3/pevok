"""The one place that opens an AI model, whichever company runs it."""

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel


def open_model(name: str) -> BaseChatModel:
    """`name` is provider:model, for example ollama:some-model."""
    provider, _, model = name.partition(":")
    if not provider or not model:
        raise ValueError(f"Write the model as provider:model, not {name!r}")
    try:
        return init_chat_model(name)
    except Exception as error:  # Every provider raises its own error types.
        raise ValueError(f"Could not open {name}: {error}") from error
