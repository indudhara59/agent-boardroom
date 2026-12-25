"""Plans work and does single tasks with the help of models and web search."""

from collections.abc import Sequence
from datetime import UTC, datetime

import structlog

from app.llm.router import LlmRouter
from app.llm.types import ChatRequest
from app.meeting.prompts import plan_messages, task_messages
from app.meeting.work import (
    MAX_TITLE_LENGTH,
    PlannedTask,
    WorkPlan,
    WorkRequest,
    cited_sources,
    parse_plan,
    split_result,
)
from app.models import Meeting, Message, Task
from app.search import SearchError, SearchResult, WebSearch
from app.team import AGENTS_BY_ID, RESEARCHER

log = structlog.get_logger()


class TaskWorker:
    def __init__(self, llm_router: LlmRouter, web_search: WebSearch | None) -> None:
        self._llm_router = llm_router
        self._web_search = web_search

    async def plan(
        self, meeting: Meeting, history: Sequence[Message], request: WorkRequest
    ) -> WorkPlan:
        chat_request = ChatRequest(
            messages=plan_messages(history, request, datetime.now(UTC)),
            purpose="plan_work",
            meeting_id=meeting.id,
            temperature=0.2,
            max_tokens=2000,
        )
        # Models sometimes break the format, and a second try usually works.
        for _ in range(2):
            answer = (await self._llm_router.complete(chat_request)).text
            plan = parse_plan(answer, request.agents)
            if plan is not None:
                return plan
        log.warning("work_plan_unusable")
        return _simple_plan(request)

    async def do(self, meeting: Meeting, task: Task, finished: Sequence[Task]) -> dict[str, object]:
        """Returns the values to store with the finished task."""
        sources = await self._search(task.searches)
        result = await self._llm_router.complete(
            ChatRequest(
                messages=task_messages(
                    AGENTS_BY_ID[task.agent_id], meeting, task, finished, sources, datetime.now(UTC)
                ),
                purpose="work",
                meeting_id=meeting.id,
                temperature=0.4,
                max_tokens=3000,
            )
        )
        spoken, written = split_result(result.text)
        text, cited = cited_sources(written, sources)
        return {"spoken": spoken, "result": text, "sources": cited}

    async def _search(self, queries: Sequence[str]) -> list[SearchResult]:
        """Without results the agent still works, and says that nothing was checked online."""
        if self._web_search is None:
            return []
        found: dict[str, SearchResult] = {}
        for query in queries:
            try:
                for result in await self._web_search.search(query):
                    found.setdefault(result.url, result)
            except SearchError as error:
                log.warning("search_failed", error=str(error))
        return list(found.values())


def _simple_plan(request: WorkRequest) -> WorkPlan:
    agents = request.agents or (RESEARCHER,)
    title = request.text.strip()
    return WorkPlan(
        announcement=f"{' and '.join(agent.name for agent in agents)} will take care of it.",
        tasks=[
            PlannedTask(
                agent=agent.id,
                title=title[:MAX_TITLE_LENGTH],
                instructions=title,
                searches=[title[:200]],
            )
            for agent in agents
        ],
    )
