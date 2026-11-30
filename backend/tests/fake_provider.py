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


@app.post("/v1/chat/completions")
async def openai_chat(request: Request) -> StreamingResponse:
    body = await request.json()
    model = body.get("model", "fake-model")
    delay = 0.35 if model == "slow-model" else 0.01

    async def generate():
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

    async def generate():
        yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': {'usage': {'input_tokens': 21}}})}\n\n"
        for text in OPENAI_CHUNKS:
            await asyncio.sleep(delay)
            yield (
                "event: content_block_delta\n"
                f"data: {json.dumps({'type': 'content_block_delta', 'delta': {'text': text}}, ensure_ascii=False)}\n\n"
            )
        yield (
            "event: message_delta\n"
            f"data: {json.dumps({'type': 'message_delta', 'usage': {'output_tokens': 12}})}\n\n"
        )
        yield 'event: message_stop\ndata: {"type": "message_stop"}\n\n'

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=9999)
