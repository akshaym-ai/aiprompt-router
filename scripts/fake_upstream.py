"""A stand-in for api.anthropic.com so you can watch routing with no API spend.

Run it, then point the router's upstream at it:

    python scripts/fake_upstream.py            # listens on :9911
    claude-router serve --config router.toml   # with upstream.base_url = http://127.0.0.1:9911

It echoes back which model it received and fabricates token usage.
"""

from __future__ import annotations

import json

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route


async def messages(request: Request):
    body = json.loads(await request.body() or b"{}")
    model = body.get("model", "unknown")
    reply = f"[fake upstream] received model={model!r}"
    usage = {"input_tokens": 123, "output_tokens": 45}

    if body.get("stream"):
        def gen():
            msg = {
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "usage": {"input_tokens": 123, "output_tokens": 0},
            }
            yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': msg})}\n\n"
            yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})}\n\n"
            yield f"event: content_block_delta\ndata: {json.dumps({'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': reply}})}\n\n"
            yield f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': 0})}\n\n"
            yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}, 'usage': {'output_tokens': 45}})}\n\n"
            yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    return JSONResponse(
        {
            "id": "msg_fake",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": reply}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": usage,
        }
    )


async def count_tokens(request: Request):
    return JSONResponse({"input_tokens": 123})


app = Starlette(
    routes=[
        Route("/v1/messages", messages, methods=["POST"]),
        Route("/v1/messages/count_tokens", count_tokens, methods=["POST"]),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9911)
