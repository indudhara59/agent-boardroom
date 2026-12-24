"""Client for providers that expose an OpenAI-compatible chat endpoint."""

from typing import Any

import httpx

from app.llm.types import (
    ChatRequest,
    ChatResult,
    InvalidResponseError,
    ProviderRejectedError,
    ProviderUnavailableError,
    RateLimitedError,
    TokenUsage,
)

BASE_URLS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
}


class OpenAICompatibleModel:
    def __init__(
        self,
        *,
        provider: str,
        model: str,
        api_key: str,
        http_client: httpx.AsyncClient,
        base_url: str | None = None,
    ) -> None:
        self._provider = provider
        self._model = model
        self._api_key = api_key
        self._http = http_client
        self._url = f"{base_url or BASE_URLS[provider]}/chat/completions"

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def model(self) -> str:
        return self._model

    async def complete(self, request: ChatRequest) -> ChatResult:
        body = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            # Meeting turns are short and should start quickly.
            "reasoning_effort": "low",
        }
        try:
            response = await self._http.post(
                self._url,
                json=body,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
        except httpx.HTTPError as error:
            raise ProviderUnavailableError(
                f"{self._provider} request failed: {type(error).__name__}"
            ) from error

        self._raise_for_status(response)
        return self._parse(response)

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status == 200:
            return
        # Provider error bodies can echo the request, so only the status is reported.
        message = f"{self._provider} returned HTTP {status} for {self._model}"
        if status == 429:
            raise RateLimitedError(message, _parse_retry_after(response))
        if status == 408 or status >= 500:
            raise ProviderUnavailableError(message)
        raise ProviderRejectedError(message)

    def _parse(self, response: httpx.Response) -> ChatResult:
        try:
            data: dict[str, Any] = response.json()
            text = data["choices"][0]["message"].get("content")
            usage = data.get("usage") or {}
            tokens = TokenUsage(
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
            )
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise InvalidResponseError(f"{self._provider} sent an unreadable answer") from error

        if not isinstance(text, str) or not text.strip():
            raise InvalidResponseError(f"{self._provider} sent an empty answer")
        return ChatResult(
            text=text.strip(), provider=self._provider, model=self._model, usage=tokens
        )


def _parse_retry_after(response: httpx.Response) -> float | None:
    try:
        seconds = float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None
    return seconds if seconds >= 0 else None
