"""Local fake provider used by smoke tests; never points at real APIs."""

import asyncio
import hashlib
import json
import math
import re

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI(title="Fake Provider")

OPENAI_CHUNKS = ["这是", "一个", "本地", "模拟", "流式", "回复。"]


def _sse(data: dict | str) -> str:
    if isinstance(data, str):
        return f"data: {data}\n\n"
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _last_user_text(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
    return ""


def _has_tool_result(messages: list[dict]) -> bool:
    for message in messages:
        if message.get("role") == "tool":
            return True
        content = message.get("content")
        if isinstance(content, list) and any(
            isinstance(part, dict) and part.get("type") == "tool_result"
            for part in content
        ):
            return True
    return False


@app.post("/v1/chat/completions")
async def openai_chat(request: Request) -> StreamingResponse:
    body = await request.json()
    model = body.get("model", "fake-model")
    delay = 0.35 if model == "slow-model" else 0.01
    messages = body.get("messages", [])
    last_text = _last_user_text(messages)
    tool_round = "TOOL_LIST" in last_text
    write_round = "TOOL_WRITE" in last_text

    if write_round and not _has_tool_result(messages):
        async def generate_write_call():
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_fake_write",
                                        "type": "function",
                                        "function": {
                                            "name": "write_file",
                                            "arguments": '{"path":"_agent_test.txt",',
                                        },
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                }
            )
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "function": {
                                            "arguments": '"content":"hello from agent\\n"}'
                                        },
                                    }
                                ]
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                }
            )
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [],
                    "usage": {"prompt_tokens": 21, "completion_tokens": 12},
                }
            )
            yield _sse("[DONE]")

        return StreamingResponse(
            generate_write_call(), media_type="text/event-stream"
        )

    if tool_round and not _has_tool_result(messages):
        async def generate_tool_call():
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_fake_1",
                                        "type": "function",
                                        "function": {
                                            "name": "list_files",
                                            "arguments": "",
                                        },
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                }
            )
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "function": {"arguments": "{}"},
                                    }
                                ]
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                }
            )
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [],
                    "usage": {"prompt_tokens": 21, "completion_tokens": 12},
                }
            )
            yield _sse("[DONE]")

        return StreamingResponse(
            generate_tool_call(), media_type="text/event-stream"
        )

    async def generate():
        if tool_round or write_round:
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": "工具调用完成。"},
                            "finish_reason": "stop",
                        }
                    ],
                }
            )
            yield _sse("[DONE]")
            return
        for index, text in enumerate(OPENAI_CHUNKS):
            await asyncio.sleep(delay)
            yield _sse(
                {
                    "id": "chatcmpl_fake",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": text} if index < len(OPENAI_CHUNKS) else {},
                            "finish_reason": None,
                        }
                    ],
                }
            )
        yield _sse(
            {
                "id": "chatcmpl_fake",
                "object": "chat.completion.chunk",
                "model": model,
                "choices": [],
                "usage": {"prompt_tokens": 21, "completion_tokens": 12},
            }
        )
        yield _sse("[DONE]")

    return StreamingResponse(generate(), media_type="text/event-stream")


def _fake_embedding(text: str, dimensions: int = 8) -> list[float]:
    vector = [0.0] * dimensions
    tokens = re.findall(r"[a-zA-Z0-9_]+|[一-鿿]", text.lower())
    for token in tokens:
        digest = hashlib.md5(token.encode("utf-8")).digest()
        for index in range(dimensions):
            vector[index] += (digest[index] - 127.5) / 127.5
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        vector[0] = 1.0
        return vector
    return [value / norm for value in vector]


@app.post("/v1/embeddings")
async def openai_embeddings(request: Request) -> dict:
    body = await request.json()
    model = body.get("model", "fake-embedding")
    inputs = body.get("input", [])
    if isinstance(inputs, str):
        inputs = [inputs]
    data = [
        {
            "object": "embedding",
            "index": index,
            "embedding": _fake_embedding(str(text)),
        }
        for index, text in enumerate(inputs)
    ]
    return {
        "object": "list",
        "model": model,
        "data": data,
        "usage": {"prompt_tokens": 10, "total_tokens": 10},
    }


@app.post("/v1/messages")
async def anthropic_messages(request: Request) -> StreamingResponse:
    body = await request.json()
    model = body.get("model", "fake-model")
    delay = 0.35 if model == "slow-model" else 0.01
    messages = body.get("messages", [])
    last_text = _last_user_text(messages)
    tool_round = "TOOL_LIST" in last_text
    write_round = "TOOL_WRITE" in last_text

    def event(payload: dict) -> str:
        return (
            f"event: {payload['type']}\n"
            f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        )

    def message_start() -> str:
        return event(
            {
                "type": "message_start",
                "message": {"usage": {"input_tokens": 21}},
            }
        )

    def message_end() -> list[str]:
        return [
            event(
                {
                    "type": "message_delta",
                    "usage": {"output_tokens": 12},
                }
            ),
            event({"type": "message_stop"}),
        ]

    if write_round and not _has_tool_result(messages):
        async def generate_write_call():
            yield message_start()
            yield event(
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_fake_write",
                        "name": "write_file",
                        "input": {},
                    },
                }
            )
            yield event(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {
                        "type": "input_json_delta",
                        "partial_json": json.dumps(
                            {
                                "path": "_agent_test.txt",
                                "content": "hello from agent\n",
                            }
                        ),
                    },
                }
            )
            yield event({"type": "content_block_stop", "index": 0})
            for item in message_end():
                yield item

        return StreamingResponse(
            generate_write_call(), media_type="text/event-stream"
        )

    if tool_round and not _has_tool_result(messages):
        async def generate_tool_call():
            yield message_start()
            yield event(
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_fake_1",
                        "name": "list_files",
                        "input": {},
                    },
                }
            )
            yield event(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {
                        "type": "input_json_delta",
                        "partial_json": "{}",
                    },
                }
            )
            yield event({"type": "content_block_stop", "index": 0})
            for item in message_end():
                yield item

        return StreamingResponse(
            generate_tool_call(), media_type="text/event-stream"
        )

    async def generate():
        yield message_start()
        if tool_round or write_round:
            yield event(
                {
                    "type": "content_block_delta",
                    "delta": {"text": "工具调用完成。"},
                }
            )
        else:
            for text in OPENAI_CHUNKS:
                await asyncio.sleep(delay)
                yield event(
                    {
                        "type": "content_block_delta",
                        "delta": {"text": text},
                    }
                )
        for item in message_end():
            yield item

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=9999)
