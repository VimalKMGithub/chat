"""FastAPI application entry point and lifespan management."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agent.orchestrator import AgentOrchestrator
from app.api.chat import router as chat_router
from app.config import get_settings
from app.db.adapter import StoreDataAdapter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    adapter = StoreDataAdapter(settings)
    await adapter.open()
    app.state.settings = settings
    app.state.adapter = adapter
    app.state.orchestrator = AgentOrchestrator(settings, adapter)
    try:
        yield
    finally:
        await adapter.close()


app = FastAPI(
    title="Store Analytics AI Chat API",
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
