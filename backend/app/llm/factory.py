"""Builds the model chain from the settings."""

import httpx

from app.config import Settings
from app.llm.mock import MockModel
from app.llm.openai_compatible import BASE_URLS, OpenAICompatibleModel
from app.llm.types import ChatModel


def parse_chain(chain: str) -> list[tuple[str, str]]:
    """Parse "gemini:model-a,groq:model-b" into provider and model pairs."""
    entries: list[tuple[str, str]] = []
    for raw_entry in filter(None, (part.strip() for part in chain.split(","))):
        provider, separator, model = raw_entry.partition(":")
        if not separator or not model or provider not in BASE_URLS:
            raise ValueError(
                f"Invalid LLM_CHAIN entry {raw_entry!r}. "
                f"Use provider:model with one of: {', '.join(sorted(BASE_URLS))}"
            )
        entries.append((provider, model))
    return entries


def build_models(settings: Settings, http_client: httpx.AsyncClient) -> list[ChatModel]:
    """Models that have an API key. Without any key, development falls back to a mock.

    In production the list stays empty instead, so visitors never get fake answers.
    """
    keys = {"gemini": settings.gemini_api_key, "groq": settings.groq_api_key}
    models: list[ChatModel] = []
    for provider, model in parse_chain(settings.llm_chain):
        key = keys[provider]
        if key is not None:
            models.append(
                OpenAICompatibleModel(
                    provider=provider,
                    model=model,
                    api_key=key.get_secret_value(),
                    http_client=http_client,
                )
            )
    if not models and settings.environment != "production":
        models.append(MockModel())
    return models
