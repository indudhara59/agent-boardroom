"""Checks every configured model once: `uv run python -m app.llm.check`.

Uses one request of the free quota per model.
"""

import asyncio
import sys

import httpx

from app.config import get_settings
from app.llm.factory import build_models
from app.llm.types import ChatMessage, ChatRequest, LlmError

REQUEST = ChatRequest(
    messages=[ChatMessage("user", "Reply with one short sentence that says you are ready.")],
    purpose="check",
)


async def check() -> bool:
    settings = get_settings()
    all_ok = True
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as http_client:
        models = build_models(settings, http_client)
        if not models:
            print("No models configured. Set GEMINI_API_KEY or GROQ_API_KEY.")
            return False
        for model in models:
            try:
                result = await model.complete(REQUEST)
                print(f"OK      {model.provider}:{model.model}  {result.text}")
            except LlmError as error:
                all_ok = False
                print(f"FAILED  {model.provider}:{model.model}  {error}")
    return all_ok


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(check()) else 1)
