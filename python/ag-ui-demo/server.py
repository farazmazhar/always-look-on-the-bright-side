"""FastAPI server: one AG-UI endpoint plus the static page.

    POST /agent        RunAgentInput (JSON) -> SSE stream of AG-UI events
    GET  /api/config   which brains are available
    GET  /             the app
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

from ag_ui.core import RunAgentInput, RunErrorEvent  # noqa: E402
from ag_ui.encoder import EventEncoder  # noqa: E402

import brains  # noqa: E402  (needs the env loaded first)
from agent import Run  # noqa: E402

log = logging.getLogger("ag-ui-demo")
app = FastAPI(title="AG-UI demo")


async def _stream(data: RunAgentInput) -> AsyncIterator[str]:
    encoder = EventEncoder()
    try:
        # forwardedProps is the app's private channel to the agent.
        wants_llm = isinstance(data.forwarded_props, dict) and (
            data.forwarded_props.get("brain") == "llm"
        )
        brain = brains.LLMBrain() if wants_llm else brains.ScriptedBrain()
        async for event in Run(data, brain, pace=0.25).events():
            yield encoder.encode(event)
    except Exception as exc:  # a failed run still ends with a proper event
        log.exception("Run failed")
        yield encoder.encode(RunErrorEvent(message=f"{type(exc).__name__}: {exc}"))


@app.post("/agent")
async def agent_endpoint(data: RunAgentInput) -> StreamingResponse:
    # A malformed body never gets here: FastAPI answers 422 and no run starts.
    return StreamingResponse(
        _stream(data),
        media_type=EventEncoder().get_content_type(),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/config")
def config() -> dict:
    return {"llm": brains.has_key(), "model": brains.model_name()}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(HERE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8766")))
