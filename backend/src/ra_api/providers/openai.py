import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ra_api.config import get_settings
from ra_api.providers.base import (
    ChatProvider,
    ProviderError,
    StreamChunk,
    ToolCall,
    ToolSchema,
    provider_error_from_response,
)


class OpenAICompatibleProvider(ChatProvider):
    protocol = "openai_compatible"

    def _url(self) -> str:
        base = self.base_url
        if base.endswith("/chat/completions"):
            return base
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        system: str | None = None,
        max_tokens: int | None = None,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        settings = get_settings()
        request_messages: list[dict[str, Any]] = []
        if system:
            request_messages.append({"role": "system", "content": system})
        request_messages.extend(messages)

        payload: dict[str, object] = {
            "model": self.model,
            "messages": request_messages,
            "stream": True,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        else:
            payload["max_tokens"] = settings.chat_max_tokens
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in tools
            ]

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }

        async with httpx.AsyncClient(timeout=self._timeout()) as client:
            async with client.stream(
                "POST", self._url(), headers=headers, json=payload
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    raise provider_error_from_response(
                        status_code=response.status_code,
                        body=body,
                        provider_name="OpenAI 兼容 Provider",
                    )

                tool_accumulators: dict[int, dict[str, str]] = {}
                emitted = False

                async for line in response.aiter_lines():
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    if raw == "[DONE]":
                        if tool_accumulators and not emitted:
                            for item in _ordered_tool_calls(tool_accumulators):
                                yield StreamChunk(tool_call=item)
                            tool_accumulators.clear()
                            emitted = True
                        break
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    if "error" in event:
                        error = event.get("error") or {}
                        raise ProviderError(
                            f"Provider 返回错误：{error.get('message', '未知错误')}",
                            code=f"openai_{error.get('code', 'error')}",
                            status_code=502,
                            retryable=True,
                        )

                    usage = event.get("usage")
                    if usage:
                        input_tokens = usage.get("prompt_tokens")
                        output_tokens = usage.get("completion_tokens")
                        if input_tokens is not None or output_tokens is not None:
                            yield StreamChunk(
                                input_tokens=int(input_tokens)
                                if input_tokens is not None
                                else None,
                                output_tokens=(
                                    int(output_tokens) if output_tokens is not None else None
                                ),
                            )

                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta") or {}
                    content = delta.get("content")
                    text = ""
                    if isinstance(content, str):
                        text = content
                    elif isinstance(content, list):
                        text = "".join(
                            part.get("text", "") for part in content if isinstance(part, dict)
                        )
                    if text:
                        yield StreamChunk(text=text)

                    for call_delta in delta.get("tool_calls") or []:
                        if not isinstance(call_delta, dict):
                            continue
                        index = int(call_delta.get("index", 0))
                        entry = tool_accumulators.setdefault(
                            index, {"id": "", "name": "", "arguments": ""}
                        )
                        if call_delta.get("id"):
                            entry["id"] = str(call_delta["id"])
                        function = call_delta.get("function") or {}
                        if function.get("name"):
                            entry["name"] = str(function["name"])
                        if function.get("arguments"):
                            entry["arguments"] += str(function["arguments"])

                    if choice.get("finish_reason") == "tool_calls":
                        for item in _ordered_tool_calls(tool_accumulators):
                            yield StreamChunk(tool_call=item)
                        tool_accumulators.clear()
                        emitted = True

                if tool_accumulators and not emitted:
                    for item in _ordered_tool_calls(tool_accumulators):
                        yield StreamChunk(tool_call=item)

    def format_assistant_tool_message(
        self, text: str, tool_calls: list[ToolCall]
    ) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": text or None,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments, ensure_ascii=False),
                    },
                }
                for call in tool_calls
            ],
        }

    def format_tool_results(
        self, results: list[tuple[ToolCall, str]]
    ) -> list[dict[str, Any]]:
        return [
            {
                "role": "tool",
                "tool_call_id": call.id,
                "content": content,
            }
            for call, content in results
        ]


def _ordered_tool_calls(accumulators: dict[int, dict[str, str]]) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for index in sorted(accumulators):
        entry = accumulators[index]
        if not entry.get("name"):
            continue
        calls.append(
            ToolCall(
                id=entry.get("id") or f"call_{index}",
                name=entry["name"],
                arguments=_parse_arguments(entry.get("arguments", "")),
            )
        )
    return calls


def _parse_arguments(raw: str) -> dict[str, Any]:
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"__raw__": raw}
    return value if isinstance(value, dict) else {"__raw__": value}
