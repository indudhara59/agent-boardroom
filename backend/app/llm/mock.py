"""Offline model for development and tests. Needs no API key."""

from app.llm.types import ChatRequest, ChatResult, TokenUsage


class MockModel:
    provider = "mock"
    model = "mock"

    async def complete(self, request: ChatRequest) -> ChatResult:
        last_message = next(
            (m.content for m in reversed(request.messages) if m.role == "user"), "nothing yet"
        )
        text = f"[mock answer] You said: {last_message[:200]}"
        return ChatResult(
            text=text,
            provider=self.provider,
            model=self.model,
            usage=TokenUsage(
                prompt_tokens=sum(len(m.content.split()) for m in request.messages),
                completion_tokens=len(text.split()),
            ),
        )
