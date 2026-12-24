"""Shared types for talking to language models."""

import uuid
from dataclasses import dataclass, field
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class ChatRequest:
    messages: list[ChatMessage]
    # What the call is for, such as "discussion". Used in the usage statistics.
    purpose: str
    meeting_id: uuid.UUID | None = None
    temperature: float = 0.7
    # Includes the model's hidden reasoning, so keep well above the visible length.
    max_tokens: int = 1024


@dataclass(frozen=True, slots=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass(frozen=True, slots=True)
class ChatResult:
    text: str
    provider: str
    model: str
    usage: TokenUsage = field(default_factory=TokenUsage)


class ChatModel(Protocol):
    """A single model at a single provider."""

    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def complete(self, request: ChatRequest) -> ChatResult: ...


class LlmError(Exception):
    """A model call failed. `kind` is stored in the usage statistics."""

    kind = "error"


class RateLimitedError(LlmError):
    kind = "rate_limited"

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ProviderUnavailableError(LlmError):
    """Timeouts, network failures and server errors."""

    kind = "unavailable"


class ProviderRejectedError(LlmError):
    """The provider refused the request, for example because of an invalid key or model."""

    kind = "rejected"


class InvalidResponseError(LlmError):
    """The provider answered, but without usable text."""

    kind = "invalid_response"


class AllModelsFailedError(LlmError):
    """No model in the chain could answer."""

    kind = "all_failed"

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after
