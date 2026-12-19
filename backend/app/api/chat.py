"""FastAPI routes for store listing, tool preview checks, and SSE chat streaming."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent.tools import execute_tool, run_preview_preset
from app.db.adapter import DbMode

router = APIRouter(prefix="/api", tags=["store-chat"])


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    store_id: int = Field(default=1, ge=1)
    message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryTurn] = Field(default_factory=list)
    db_mode: DbMode | None = None


class ToolPreviewRequest(BaseModel):
    store_id: int = Field(default=1, ge=1)
    preset: str | None = None
    tool_name: str | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    db_mode: DbMode | None = None


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    adapter = request.app.state.adapter
    settings = request.app.state.settings
    db_status = await adapter.health_check()
    return {
        "status": "ok",
        "db": db_status,
        "llm": {
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "has_credentials": settings.has_llm_credentials,
        },
    }


@router.get("/stores")
async def list_stores(request: Request, db_mode: DbMode | None = None) -> dict[str, Any]:
    adapter = request.app.state.adapter
    stores = await adapter.list_stores(db_mode=db_mode)
    return {"stores": stores}


@router.post("/tools/preview")
async def preview_tool(body: ToolPreviewRequest, request: Request) -> dict[str, Any]:
    adapter = request.app.state.adapter
    settings = request.app.state.settings
    active_mode = body.db_mode or settings.db_mode

    store_profile = await adapter.get_store_profile(body.store_id, db_mode=active_mode)
    if not store_profile:
        raise HTTPException(status_code=404, detail=f"Store {body.store_id} not found.")

    try:
        if body.preset:
            result = await run_preview_preset(body.preset, store_profile, adapter, active_mode)
        elif body.tool_name:
            result = await execute_tool(
                body.tool_name, body.args, store_profile, adapter, active_mode
            )
        else:
            raise HTTPException(status_code=400, detail="Provide either 'preset' or 'tool_name'.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "store": store_profile,
        "db_mode": active_mode,
        "summary_text": result.summary_text,
        "ui_blocks": result.ui_blocks,
        "data": result.data,
    }


@router.post("/chat")
async def chat_stream(body: ChatRequest, request: Request) -> StreamingResponse:
    orchestrator = request.app.state.orchestrator
    history_dicts = [{"role": h.role, "content": h.content} for h in body.history]

    return StreamingResponse(
        orchestrator.stream_chat(
            store_id=body.store_id,
            message=body.message,
            history=history_dicts,
            db_mode=body.db_mode,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
