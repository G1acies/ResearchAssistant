import json
from collections.abc import AsyncIterator

import httpx

from ra_api.config import get_settings
from ra_api.providers.base import (
    ChatProvider,
    ProviderError,
    StreamChunk,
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
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamChunk]:
        settings = get_settings()
        request_messages: list[dict[str, str]] = []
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

                async for line in response.aiter_lines():
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    if raw == "[DONE]":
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
                    delta = choices[0].get("delta") or {}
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
