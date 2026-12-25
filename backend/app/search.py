"""Web search through Tavily, which has a free monthly quota."""

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

TAVILY_URL = "https://api.tavily.com/search"
MAX_RESULTS = 5


@dataclass(frozen=True, slots=True)
class SearchResult:
    title: str
    url: str
    content: str


class SearchError(Exception):
    """The search did not work, for example because the quota is used up."""


class WebSearch(Protocol):
    async def search(self, query: str) -> list[SearchResult]: ...


class TavilySearch:
    def __init__(self, api_key: str, http_client: httpx.AsyncClient) -> None:
        self._api_key = api_key
        self._http = http_client

    async def search(self, query: str) -> list[SearchResult]:
        try:
            response = await self._http.post(
                TAVILY_URL,
                json={"query": query, "search_depth": "basic", "max_results": MAX_RESULTS},
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
        except httpx.HTTPError as error:
            raise SearchError(f"Search failed: {type(error).__name__}") from error
        if response.status_code != 200:
            raise SearchError(f"Search returned HTTP {response.status_code}")
        try:
            return [_parse(item) for item in response.json()["results"] if _is_web_page(item)]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise SearchError("Search sent an unreadable answer") from error


def _is_web_page(item: dict[str, Any]) -> bool:
    return str(item.get("url", "")).startswith(("https://", "http://"))


def _parse(item: dict[str, Any]) -> SearchResult:
    url = str(item["url"])
    return SearchResult(
        title=str(item.get("title") or url).strip(),
        url=url,
        content=str(item.get("content") or "").strip(),
    )
