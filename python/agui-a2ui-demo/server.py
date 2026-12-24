"""FastAPI server.

    POST /agent       lessons 1 and 3: AG-UI. RunAgentInput -> SSE stream of events
    POST /a2ui        lesson 2: plain A2UI. Prompt -> JSON Lines, one A2UI message each
    GET  /api/models  OpenRouter models that can call tools
    /auth/*, /api/me  sign-in, see auth.py
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import httpx
from ag_ui.core import RunAgentInput, RunErrorEvent
from ag_ui.encoder import EventEncoder
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import APIStatusError
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

import auth
import brains
from agent import Run

HERE = Path(__file__).parent
PORT = int(os.environ.get("PORT", "8767"))
log = logging.getLogger("agui-a2ui-demo")

app = FastAPI(title="AG-UI + A2UI demo")
# This server spends the signed-in user's credits, so only answer to local names.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.include_router(auth.router)


def _explain(exc: Exception) -> str:
    if isinstance(exc, APIStatusError):
        hint = {
            401: "OpenRouter rejected the key. Sign out and sign in again.",
            402: "Your OpenRouter credit or this key's limit is used up.",
            404: "OpenRouter can not serve this model with tools right now. Pick another one.",
            429: "This model is rate limited. Wait a moment or pick another one.",
        }.get(exc.status_code)
        return hint or f"OpenRouter answered {exc.status_code}: {exc.message}"
    return f"{type(exc).__name__}: {exc}"


def _need_key(request: Request, model: str) -> str:
    key = auth.key_for(request)
    if model != brains.SCRIPTED and not key:
        raise HTTPException(401, "Sign in with OpenRouter to use a real model.")
    return key or ""


def _stream(body: AsyncIterator[str], media_type: str) -> StreamingResponse:
    return StreamingResponse(body, media_type=media_type, headers={"Cache-Control": "no-cache"})


@app.post("/agent")
async def agent(data: RunAgentInput, request: Request) -> StreamingResponse:
    # forwardedProps is AG-UI's open field for things the protocol does not define.
    props = data.forwarded_props if isinstance(data.forwarded_props, dict) else {}
    model = str(props.get("model") or brains.SCRIPTED)
    key = _need_key(request, model)

    async def body() -> AsyncIterator[str]:
        encoder = EventEncoder()
        try:
            brain = brains.ScriptedBrain() if model == brains.SCRIPTED else brains.LLMBrain(key, model)
            async for event in Run(data, brain, with_ui=props.get("ui") == "a2ui").events():
                yield encoder.encode(event)
        except Exception as exc:  # a failed run still ends with a proper event
            log.exception("Run failed")
            yield encoder.encode(RunErrorEvent(message=_explain(exc)))

    return _stream(body(), EventEncoder().get_content_type())


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class A2UIRequest(BaseModel):
    model: str
    messages: list[Turn]


@app.post("/a2ui")
async def plain_a2ui(data: A2UIRequest, request: Request) -> StreamingResponse:
    key = _need_key(request, data.model)
    messages = [t.model_dump() for t in data.messages]

    async def body() -> AsyncIterator[str]:
        try:
            source = (
                brains.standalone_script(messages) if data.model == brains.SCRIPTED
                else brains.standalone(key, data.model, messages)
            )
            async for msg in source:
                yield json.dumps(msg, ensure_ascii=False) + "\n"
        except Exception as exc:
            log.exception("A2UI stream failed")
            # Not A2UI: the protocol has no "run failed", so this app needs its own.
            yield json.dumps({"appError": _explain(exc)}) + "\n"

    return _stream(body(), "application/x-ndjson")


_models: tuple[float, list[dict]] = (0.0, [])


@app.get("/api/models")
async def models() -> dict:
    global _models
    if time.time() - _models[0] > 3600:
        try:
            async with httpx.AsyncClient(timeout=20) as http:
                reply = await http.get(f"{auth.OPENROUTER}/api/v1/models")
            reply.raise_for_status()
            _models = (time.time(), [
                {"id": m["id"], "name": m["name"],
                 "in": float(m["pricing"]["prompt"]) * 1e6,
                 "out": float(m["pricing"]["completion"]) * 1e6}
                for m in reply.json()["data"]
                if "tools" in (m.get("supported_parameters") or []) and not m["id"].endswith(":batch")
            ])
        except (httpx.HTTPError, KeyError, ValueError):
            log.warning("Could not load the model list")
    return {"default": brains.DEFAULT_MODEL, "models": _models[1]}


@app.get("/")
def index(request: Request) -> Response:
    if request.url.hostname == "127.0.0.1":  # cookies and the login callback use one name
        return RedirectResponse(str(request.url.replace(hostname="localhost")))
    return FileResponse(HERE / "static" / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


if __name__ == "__main__":
    import uvicorn

    print(f"\n  Open http://localhost:{PORT}\n")
    uvicorn.run(app, host="127.0.0.1", port=PORT)
