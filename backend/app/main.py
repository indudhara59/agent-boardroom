"""Application entry point: `uvicorn app.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import documents, health, live, meetings, memories, usage
from app.config import Settings, get_settings
from app.db import create_engine, create_session_factory
from app.llm.factory import build_models
from app.llm.router import LlmRouter
from app.logging import configure_logging
from app.meeting.hub import MeetingHub
from app.meeting.memory import MemoryKeeper
from app.meeting.responder import Responder
from app.meeting.store import MeetingStore
from app.meeting.worker import TaskWorker
from app.meeting.writer import DocumentWriter
from app.search import TavilySearch
from app.usage import UsageRecorder

log = structlog.get_logger()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as http_client:
                models = build_models(settings, http_client)
                app.state.session_factory = session_factory
                llm_router = LlmRouter(models, on_attempt=UsageRecorder(session_factory))
                store = MeetingStore(session_factory)
                key = settings.tavily_api_key
                web_search = TavilySearch(key.get_secret_value(), http_client) if key else None
                hub = MeetingHub(
                    store,
                    Responder(llm_router),
                    TaskWorker(llm_router, web_search),
                    DocumentWriter(llm_router, store),
                )
                memory_keeper = MemoryKeeper(store, llm_router)
                app.state.llm_router = llm_router
                app.state.hub = hub
                app.state.memory_keeper = memory_keeper
                log.info("started", models=[f"{m.provider}:{m.model}" for m in models])
                try:
                    yield
                finally:
                    await hub.shutdown()
                    await memory_keeper.shutdown()
        finally:
            await engine.dispose()

    app = FastAPI(title="Agent Boardroom API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Access-Code"],
    )
    app.include_router(health.router)
    app.include_router(meetings.router)
    app.include_router(live.router)
    app.include_router(documents.router)
    app.include_router(memories.router)
    app.include_router(usage.router)
    return app
