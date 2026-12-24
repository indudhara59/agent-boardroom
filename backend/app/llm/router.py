"""Tries models in order and moves on when one is rate limited or failing."""

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

import structlog

from app.llm.types import (
    AllModelsFailedError,
    ChatModel,
    ChatRequest,
    ChatResult,
    LlmError,
    RateLimitedError,
    TokenUsage,
)

log = structlog.get_logger()

DEFAULT_COOLDOWN_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class Attempt:
    request: ChatRequest
    provider: str
    model: str
    outcome: str
    latency_ms: int
    usage: TokenUsage


AttemptListener = Callable[[Attempt], Awaitable[None]]


class LlmRouter:
    """Failed calls are not repeated on the same model, because each one costs free quota."""

    def __init__(
        self,
        models: Sequence[ChatModel],
        on_attempt: AttemptListener | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._models = list(models)
        self._on_attempt = on_attempt
        self._clock = clock
        self._available_at: dict[int, float] = {}

    @property
    def models(self) -> list[ChatModel]:
        return list(self._models)

    async def complete(self, request: ChatRequest) -> ChatResult:
        for index, model in enumerate(self._models):
            if self._available_at.get(index, 0.0) > self._clock():
                continue

            started = self._clock()
            try:
                result = await model.complete(request)
            except LlmError as error:
                await self._report(request, model, error.kind, started, TokenUsage())
                log.warning(
                    "llm_call_failed", provider=model.provider, model=model.model, error=str(error)
                )
                if isinstance(error, RateLimitedError):
                    wait = error.retry_after
                    self._available_at[index] = self._clock() + (
                        DEFAULT_COOLDOWN_SECONDS if wait is None else wait
                    )
                continue

            await self._report(request, model, "ok", started, result.usage)
            return result

        raise AllModelsFailedError("No language model is available", self._seconds_until_ready())

    def _seconds_until_ready(self) -> float | None:
        now = self._clock()
        waits = [ready_at - now for ready_at in self._available_at.values() if ready_at > now]
        return min(waits, default=None)

    async def _report(
        self,
        request: ChatRequest,
        model: ChatModel,
        outcome: str,
        started: float,
        usage: TokenUsage,
    ) -> None:
        if self._on_attempt is None:
            return
        await self._on_attempt(
            Attempt(
                request=request,
                provider=model.provider,
                model=model.model,
                outcome=outcome,
                latency_ms=round((self._clock() - started) * 1000),
                usage=usage,
            )
        )
