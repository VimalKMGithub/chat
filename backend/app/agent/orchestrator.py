"""Python AI agent orchestrator supporting Gemini, OpenAI, and Ollama tool loops."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import types as genai_types
from openai import AsyncOpenAI

from app.agent.prompts import build_system_prompt
from app.agent.tools import execute_tool, get_enabled_tool_schemas
from app.config import Settings
from app.db.adapter import DbMode, StoreDataAdapter

logger = logging.getLogger("store_agent")
MAX_TOOL_ROUNDS = 6


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


class AgentOrchestrator:
    def __init__(self, settings: Settings, adapter: StoreDataAdapter) -> None:
        self.settings = settings
        self.adapter = adapter

    async def stream_chat(
        self,
        store_id: int,
        message: str,
        history: list[dict[str, str]],
        db_mode: DbMode | None = None,
    ) -> AsyncIterator[str]:
        started = time.perf_counter()
        active_mode = db_mode or self.settings.db_mode

        try:
            store_profile = await self.adapter.get_store_profile(store_id, db_mode=active_mode)
        except Exception as exc:
            logger.exception("Failed loading store profile for store_id=%s", store_id)
            yield _sse("error", {"message": f"Database connection error: {exc}"})
            yield _sse("done", {"duration_ms": round((time.perf_counter() - started) * 1000)})
            return

        if not store_profile:
            yield _sse("error", {"message": f"Store {store_id} was not found."})
            yield _sse("done", {"duration_ms": round((time.perf_counter() - started) * 1000)})
            return

        yield _sse(
            "meta",
            {
                "store": store_profile,
                "db_mode": active_mode,
                "provider": self.settings.llm_provider,
                "model": self.settings.llm_model,
                "has_llm_credentials": self.settings.has_llm_credentials,
            },
        )

        if not self.settings.has_llm_credentials:
            provider = self.settings.llm_provider
            key_var = "GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY"
            yield _sse(
                "config_required",
                {
                    "provider": provider,
                    "key_env_var": key_var,
                    "message": (
                        f"AI API key is not configured yet (`{key_var}` is blank in `.env`). "
                        "Add your key and restart the `backend` container to enable natural-language chat, "
                        "or use the Live DB Quick Checks above to inspect real PostgreSQL / PostgREST data right now."
                    ),
                },
            )
            yield _sse("done", {"duration_ms": round((time.perf_counter() - started) * 1000)})
            return

        system_prompt = build_system_prompt(store_profile)
        tool_schemas = get_enabled_tool_schemas(
            enable_adhoc_sql=self.settings.enable_adhoc_sql and active_mode == "postgres"
        )

        try:
            if self.settings.llm_provider == "gemini":
                async for chunk in self._run_gemini_loop(
                    store_profile, system_prompt, tool_schemas, history, message, active_mode
                ):
                    yield chunk
            else:
                async for chunk in self._run_openai_compatible_loop(
                    store_profile, system_prompt, tool_schemas, history, message, active_mode
                ):
                    yield chunk
        except Exception as exc:
            logger.exception("Agent execution failed for store_id=%s", store_id)
            yield _sse("error", {"message": f"Agent error: {exc}"})

        elapsed_ms = round((time.perf_counter() - started) * 1000)
        logger.info(
            "chat_completed store_id=%s db_mode=%s provider=%s duration_ms=%s",
            store_id,
            active_mode,
            self.settings.llm_provider,
            elapsed_ms,
        )
        yield _sse("done", {"duration_ms": elapsed_ms})

    async def _run_gemini_loop(
        self,
        store_profile: dict[str, Any],
        system_prompt: str,
        tool_schemas: list[dict[str, Any]],
        history: list[dict[str, str]],
        message: str,
        db_mode: DbMode,
    ) -> AsyncIterator[str]:
        client = genai.Client(
            api_key=self.settings.gemini_api_key.strip(),
            http_options=genai_types.HttpOptions(api_version="v1beta", timeout=30000),
        )
        declarations = [
            genai_types.FunctionDeclaration(
                name=t["name"],
                description=t["description"],
                parameters_json_schema=t["parameters"],
            )
            for t in tool_schemas
        ]
        gemini_tools = [genai_types.Tool(function_declarations=declarations)]

        contents: list[genai_types.Content] = []
        for turn in history[-10:]:
            role = "model" if turn.get("role") == "assistant" else "user"
            text = (turn.get("content") or "").strip()
            if text:
                contents.append(genai_types.Content(role=role, parts=[genai_types.Part.from_text(text=text)]))
        contents.append(genai_types.Content(role="user", parts=[genai_types.Part.from_text(text=message)]))

        for _ in range(MAX_TOOL_ROUNDS):
            response = await client.aio.models.generate_content(
                model=self.settings.llm_model,
                contents=contents,
                config=genai_types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    tools=gemini_tools,
                    temperature=0.1,
                ),
            )

            function_calls = list(response.function_calls or [])
            if not function_calls:
                final_text = (response.text or "").strip() or "I could not generate a response."
                yield _sse("text_delta", {"delta": final_text})
                return

            if response.candidates and response.candidates[0].content:
                contents.append(response.candidates[0].content)

            fn_response_parts: list[genai_types.Part] = []
            for fc in function_calls:
                fn_name = fc.name or ""
                fn_args = dict(fc.args or {})
                yield _sse("tool_call", {"name": fn_name, "args": fn_args})

                try:
                    result = await execute_tool(
                        fn_name, fn_args, store_profile, self.adapter, db_mode=db_mode
                    )
                    yield _sse("tool_result", {"name": fn_name, "summary": result.summary_text})
                    for block in result.ui_blocks:
                        yield _sse("ui_block", {"block": block})
                    tool_payload: dict[str, Any] = {"result": result.data}
                except Exception as exc:
                    logger.warning("Tool %s failed: %s", fn_name, exc)
                    tool_payload = {"error": str(exc)}
                    yield _sse("tool_result", {"name": fn_name, "summary": f"Error: {exc}"})

                fn_response_parts.append(
                    genai_types.Part.from_function_response(name=fn_name, response=tool_payload)
                )

            contents.append(genai_types.Content(role="user", parts=fn_response_parts))

        yield _sse("text_delta", {"delta": "Reached maximum tool-calling steps. Please refine your question."})

    async def _run_openai_compatible_loop(
        self,
        store_profile: dict[str, Any],
        system_prompt: str,
        tool_schemas: list[dict[str, Any]],
        history: list[dict[str, str]],
        message: str,
        db_mode: DbMode,
    ) -> AsyncIterator[str]:
        if self.settings.llm_provider == "ollama":
            client = AsyncOpenAI(
                base_url=f"{self.settings.ollama_base_url.rstrip('/')}/v1",
                api_key="ollama",
            )
        else:
            client = AsyncOpenAI(api_key=self.settings.openai_api_key.strip())

        oai_tools = [{"type": "function", "function": t} for t in tool_schemas]
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for turn in history[-10:]:
            text = (turn.get("content") or "").strip()
            if text:
                messages.append(
                    {
                        "role": "assistant" if turn.get("role") == "assistant" else "user",
                        "content": text,
                    }
                )
        messages.append({"role": "user", "content": message})

        for _ in range(MAX_TOOL_ROUNDS):
            completion = await client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                tools=oai_tools,
                temperature=0.1,
            )
            msg = completion.choices[0].message
            tool_calls = list(msg.tool_calls or [])

            if not tool_calls:
                final_text = (msg.content or "").strip() or "I could not generate a response."
                yield _sse("text_delta", {"delta": final_text})
                return

            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in tool_calls
                    ],
                }
            )

            for tc in tool_calls:
                fn_name = tc.function.name
                try:
                    fn_args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    fn_args = {}

                yield _sse("tool_call", {"name": fn_name, "args": fn_args})
                try:
                    result = await execute_tool(
                        fn_name, fn_args, store_profile, self.adapter, db_mode=db_mode
                    )
                    yield _sse("tool_result", {"name": fn_name, "summary": result.summary_text})
                    for block in result.ui_blocks:
                        yield _sse("ui_block", {"block": block})
                    tool_content = json.dumps(result.data, default=str)
                except Exception as exc:
                    logger.warning("Tool %s failed: %s", fn_name, exc)
                    tool_content = json.dumps({"error": str(exc)})
                    yield _sse("tool_result", {"name": fn_name, "summary": f"Error: {exc}"})

                messages.append(
                    {"role": "tool", "tool_call_id": tc.id, "content": tool_content}
                )

        yield _sse("text_delta", {"delta": "Reached maximum tool-calling steps. Please refine your question."})
