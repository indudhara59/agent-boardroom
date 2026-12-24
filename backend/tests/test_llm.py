import json
from collections.abc import Callable

import httpx
import pytest

from app.llm.openai_compatible import OpenAICompatibleModel
from app.llm.router import DEFAULT_COOLDOWN_SECONDS, Attempt, LlmRouter
from app.llm.types import (
    AllModelsFailedError,
    ChatMessage,
    ChatRequest,
    ChatResult,
    InvalidResponseError,
    LlmError,
    ProviderRejectedError,
    ProviderUnavailableError,
    RateLimitedError,
)

REQUEST = ChatRequest(messages=[ChatMessage("user", "Hello")], purpose="test")


async def call_provider(handler: Callable[[httpx.Request], httpx.Response]) -> ChatResult:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        model = OpenAICompatibleModel(
            provider="gemini", model="model-a", api_key="secret-key", http_client=http_client
        )
        return await model.complete(REQUEST)


async def test_provider_request_and_answer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1beta/openai/chat/completions"
        assert request.headers["authorization"] == "Bearer secret-key"
        body = json.loads(request.content)
        assert body["model"] == "model-a"
        assert body["messages"] == [{"role": "user", "content": "Hello"}]
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": " Hi there \n"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    result = await call_provider(handler)
    assert result.text == "Hi there"
    assert (result.usage.prompt_tokens, result.usage.completion_tokens) == (3, 2)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (400, ProviderRejectedError),
        (401, ProviderRejectedError),
        (429, RateLimitedError),
        (503, ProviderUnavailableError),
    ],
)
async def test_error_status_is_classified(status: int, expected: type[LlmError]) -> None:
    with pytest.raises(expected) as caught:
        await call_provider(lambda _: httpx.Response(status, text="echo of secret-key"))
    assert "secret-key" not in str(caught.value)


@pytest.mark.parametrize(
    ("header", "expected"), [("12", 12.0), ("Wed, 21 Oct 2026 07:28:00 GMT", None)]
)
async def test_retry_after_header(header: str, expected: float | None) -> None:
    with pytest.raises(RateLimitedError) as caught:
        await call_provider(lambda _: httpx.Response(429, headers={"retry-after": header}))
    assert caught.value.retry_after == expected


async def test_network_failure_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    with pytest.raises(ProviderUnavailableError):
        await call_provider(handler)


@pytest.mark.parametrize(
    "payload",
    [{}, [], {"choices": []}, {"choices": [{"message": {"content": None}}]}],
)
async def test_unusable_answers_are_rejected(payload: object) -> None:
    with pytest.raises(InvalidResponseError):
        await call_provider(lambda _: httpx.Response(200, json=payload))


class ScriptedModel:
    """Raises or returns the given outcomes one after another."""

    provider = "scripted"

    def __init__(self, model: str, *outcomes: LlmError | str) -> None:
        self.model = model
        self.outcomes = list(outcomes)
        self.calls = 0

    async def complete(self, request: ChatRequest) -> ChatResult:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, LlmError):
            raise outcome
        return ChatResult(text=outcome, provider=self.provider, model=self.model)


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_router_falls_back_and_reports_every_attempt() -> None:
    attempts: list[Attempt] = []

    async def listener(attempt: Attempt) -> None:
        attempts.append(attempt)

    first = ScriptedModel("a", ProviderUnavailableError("down"))
    second = ScriptedModel("b", "answer")
    result = await LlmRouter([first, second], on_attempt=listener).complete(REQUEST)

    assert result.text == "answer"
    assert [(a.model, a.outcome) for a in attempts] == [("a", "unavailable"), ("b", "ok")]


async def test_rate_limited_model_is_skipped_until_it_recovers() -> None:
    clock = Clock()
    first = ScriptedModel("a", RateLimitedError("limit", retry_after=20), "a is back")
    second = ScriptedModel("b", "from b", "from b again")
    router = LlmRouter([first, second], clock=clock)

    assert (await router.complete(REQUEST)).text == "from b"
    clock.now += 19
    assert (await router.complete(REQUEST)).text == "from b again"
    assert first.calls == 1
    clock.now += 1
    assert (await router.complete(REQUEST)).text == "a is back"


async def test_all_models_failing_reports_the_shortest_wait() -> None:
    clock = Clock()
    router = LlmRouter(
        [
            ScriptedModel("a", RateLimitedError("limit")),
            ScriptedModel("b", RateLimitedError("limit", retry_after=5)),
        ],
        clock=clock,
    )
    with pytest.raises(AllModelsFailedError) as caught:
        await router.complete(REQUEST)
    assert caught.value.retry_after == 5
    assert DEFAULT_COOLDOWN_SECONDS > 5


async def test_empty_chain_fails_clearly() -> None:
    with pytest.raises(AllModelsFailedError):
        await LlmRouter([]).complete(REQUEST)
