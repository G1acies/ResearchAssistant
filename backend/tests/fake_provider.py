"""Local fake provider used by smoke tests; never points at real APIs."""

import asyncio
import json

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
