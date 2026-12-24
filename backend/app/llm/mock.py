"""Offline model for development and tests. Needs no API key."""

from app.llm.types import ChatRequest, ChatResult, TokenUsage

ANSWERS = {
    "choose_speakers": "researcher, developer",
    "remember": "none",
}


class MockModel:
    provider = "mock"
    model = "mock"

    async def complete(self, request: ChatRequest) -> ChatResult:
        text = ANSWERS.get(request.purpose, "[mock answer] Add an API key to hear what I think.")
        return ChatResult(
            text=text,
            provider=self.provider,
            model=self.model,
            usage=TokenUsage(
                prompt_tokens=sum(len(m.content.split()) for m in request.messages),
                completion_tokens=len(text.split()),
            ),
        )
