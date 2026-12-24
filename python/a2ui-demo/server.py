"""FastAPI server: serves the renderer and streams A2UI messages over SSE.

Endpoints:
    GET  /                 the renderer page (static/index.html)
    GET  /api/config       which model is configured, and whether a key is set
    POST /api/chat         {"sessionId", "text"}   -> SSE stream of A2UI envelopes
    POST /api/action       {"sessionId", "message"} (an A2UI action envelope) -> SSE
    POST /api/reset        {"sessionId"}           -> forget the conversation

SSE event types sent to the browser:
    a2ui   data = one A2UI envelope (JSON)
    error  data = {"message": "..."}
    done   data = {}
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

import agent  # noqa: E402  (needs the env loaded first)

app = FastAPI(title="A2UI demo")
sessions: dict[str, agent.Session] = {}


class ChatIn(BaseModel):
    sessionId: str
    text: str


class ActionIn(BaseModel):
    sessionId: str
    message: dict


class ResetIn(BaseModel):
    sessionId: str


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _stream(session_id: str, content: str) -> AsyncIterator[str]:
    session = sessions.setdefault(session_id, agent.Session())
    try:
        async for msg in agent.run_turn(session, content):
            yield _sse("a2ui", msg)
    except Exception as exc:  # surface any failure in the UI instead of a dead stream
        yield _sse("error", {"message": f"{type(exc).__name__}: {exc}"})
    yield _sse("done", {})


def _sse_response(gen: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/config")
def config() -> dict:
    return {
        "model": agent.model_name(),
        "hasKey": bool(os.environ.get("OPENROUTER_API_KEY")),
        "version": agent.A2UI_VERSION,
    }


@app.post("/api/chat")
async def chat(body: ChatIn) -> StreamingResponse:
    return _sse_response(_stream(body.sessionId, body.text))


@app.post("/api/action")
async def action(body: ActionIn) -> StreamingResponse:
    # The renderer sends a spec-shaped {"version": "1.0", "action": {...}} envelope.
    # The LLM gets it verbatim, so it sees exactly what the protocol carries.
    content = "ACTION: " + json.dumps(body.message.get("action", body.message))
    return _sse_response(_stream(body.sessionId, content))


@app.post("/api/reset")
def reset(body: ResetIn) -> dict:
    sessions.pop(body.sessionId, None)
    return {"ok": True}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(HERE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8765")))
