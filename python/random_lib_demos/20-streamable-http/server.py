"""
Streamable HTTP server — the transport layer underneath SSE.

Run with:
    .venv/bin/uvicorn 20-streamable-http.server:app --reload --port 8000

Then try it:
    curl -N http://localhost:8000/stream/numbers?limit=5
    .venv/bin/python 20-streamable-http/client.py
    .venv/bin/python 20-streamable-http/client.py --upload
    .venv/bin/python 20-streamable-http/client.py --raw-socket

The sibling demo 17-fastapi-streaming is about the *SSE format* (text/event-
stream events) on top of HTTP. This one zooms into the HTTP layer itself:

1. Streaming *responses* — an async generator handed to StreamingResponse.
   uvicorn writes each yielded chunk to the socket the moment it's produced,
   framed with HTTP/1.1 *chunked transfer encoding* (no Content-Length).
2. Streaming *requests* — a client that uploads a body in pieces, and a
   server that reads the pieces as they arrive (the request body is chunked
   too).
3. The raw wire format, visible with client.py --raw-socket: the hex chunk
   sizes, the CRLF framing, and the final 0-size chunk that ends the body.
"""

import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="Streamable HTTP demo")


@app.get("/stream/words")
async def stream_words():
    """Stream a sentence word-by-word, one network chunk per word.

    There is no Content-Length header on this response: the server cannot
    know the final size in advance, so it uses chunked transfer encoding
    instead. Each `yield` becomes one chunk on the wire, and the client
    (curl -N, httpx, a browser) sees each word as it is produced.
    """

    async def generate():
        sentence = "streamable http means each chunk arrives on its own"
        for word in sentence.split():
            await asyncio.sleep(0.2)  # pretend real work
            yield (word + " ").encode()

    return StreamingResponse(generate(), media_type="text/plain")


@app.get("/stream/numbers")
async def stream_numbers(request: Request, limit: int = 0):
    """Stream a counter, stopping after `limit` numbers (0 = infinite).

    Also shows disconnect handling: when the client closes the connection
    (Ctrl+C in curl, closed tab), uvicorn cancels the generator, so the
    loop stops running instead of wasting CPU on a dead socket.
    """

    async def generate():
        n = 1
        while limit == 0 or n <= limit:
            if await request.is_disconnected():
                print(f"[server] client disconnected at n={n} — stopping")
                break
            yield f"{n}\n".encode()
            await asyncio.sleep(0.3)
            n += 1

    return StreamingResponse(generate(), media_type="text/plain")


class UploadStats(BaseModel):
    total_bytes: int
    chunk_count: int
    first_chunk: str


@app.post("/upload")
async def upload(request: Request):
    """Receive a request body that arrives in chunks.

    The client streams the body, so there is no Content-Length on the
    request either — it is chunked just like a streaming response.
    FastAPI exposes the body as an async iterable via request.stream();
    we count the chunks as they land instead of buffering everything with
    request.body() first.
    """
    total = 0
    chunks = 0
    first = ""
    async for chunk in request.stream():
        total += len(chunk)
        chunks += 1
        if not first:
            first = chunk.decode(errors="replace")
    return UploadStats(total_bytes=total, chunk_count=chunks, first_chunk=first)
