# streamable-http — the HTTP transport under streaming

The sibling demo [17-fastapi-streaming](../17-fastapi-streaming/) covers the
**SSE format** (`text/event-stream` events) on top of HTTP. This one zooms
into the **HTTP layer itself**: what makes a response "streamable", how the
bytes are framed on the wire, and how a *request* body can stream too.

```
Server generator ──yield──▶ uvicorn ──"7\r\nHello \r\n"──▶ socket ──▶ client
                                     (chunked transfer encoding)
```

## The one key idea

An HTTP response is just bytes on a socket. It's "streamable" when the server
**doesn't know the total size in advance** — so instead of a
`Content-Length` header it uses **chunked transfer encoding**:

```
HTTP/1.1 200 OK
Transfer-Encoding: chunked          <- no Content-Length

5\r\n
Hello\r\n
7\r\n
 world\r\n
0\r\n
\r\n
```

Each `yield` from the server's async generator becomes one chunk on the wire,
written the moment it's produced. The body ends with a `0`-sized chunk. FastAPI
/ uvicorn do all of this automatically when you return a `StreamingResponse`
from an async generator.

## What's in the box

| File | What it shows |
|---|---|
| `server.py` | Three endpoints: streaming a word stream, streaming a counter with client-disconnect handling, and reading a *streaming request body* chunk by chunk |
| `client.py` | The same ideas client-side: streaming reads (`httpx` + `aiter_bytes`), streaming uploads (a generator as the request body), and a `--raw-socket` mode that prints the raw chunked framing |

## Install / run

Packages: `fastapi`, `uvicorn`, `httpx` (already in this repo's `.venv`).

```bash
source .venv/bin/activate
uvicorn 20-streamable-http.server:app --reload --port 8000
```

Then, in another terminal:

```bash
# 1. Stream a response (curl -N disables buffering so words appear live)
curl -N http://localhost:8000/stream/words

# 2. Python client — streaming reads, prints chunks as they land
.venv/bin/python 20-streamable-http/client.py

# 3. Streaming *upload* — the request body arrives in chunks
.venv/bin/python 20-streamable-http/client.py --upload

# 4. Raw wire format — see the hex sizes and CRLF framing yourself
.venv/bin/python 20-streamable-http/client.py --raw-socket
```

The `--raw-socket` output looks like:

```
Response headers:
  HTTP/1.1 200 OK
  Transfer-Encoding: chunked
  ...

Body (raw chunked wire format):
  2
  1
  2
  2
  2
  3
  0
```

## How it works

- **`StreamingResponse(generator)`** — the entire trick. FastAPI hands the
  generator to uvicorn, which writes each chunk to the socket as it's
  produced. Nothing is buffered server-side.
- **No `Content-Length`** — the generator's total size is unknowable in
  advance, so uvicorn falls back to `Transfer-Encoding: chunked`. That header
  pair is what tells the client "read until the `0` chunk" instead of "read
  exactly N bytes".
- **Streaming reads** — `httpx`'s `client.stream(...)` + `aiter_bytes()`
  yields each network chunk to you as it arrives. Same on the browser side:
  `fetch` + `response.body.getReader()`.
- **Streaming uploads** — the request body is just as chunkable as the
  response. Pass a generator to httpx and it becomes a chunked request; the
  server reads it incrementally with `request.stream()` instead of
  buffering the whole thing with `request.body()`.

## Gotchas worth knowing

- **Middleboxes buffer** — proxies (nginx, etc.) may hold the stream and
  release it as one blob. `Cache-Control: no-cache` + `X-Accel-Buffering: no`
  tell them not to; `curl -N` disables curl's own buffering. The
  `17-fastapi-streaming` README covers these in detail.
- **Disconnects** — when the client closes early, uvicorn cancels the server
  generator. Check `request.is_disconnected()` in long loops to stop doing
  work nobody is listening to.
- **Chunk boundaries are arbitrary** — TCP/HTTP may merge or split your
  `yield`s. Never assume one chunk == one message; parse the stream yourself
  (split on `\n`, keep the partial tail). This is exactly why SSE clients
  buffer and split lines.

## When to use streaming responses

- Chat / LLM token output (SSE on top of this transport)
- Large file downloads without loading the file into memory
- Long-running reports or job progress where the total size is unknown
- Pushing server events that never end (keepalives, live logs)

## References

- MDN: `Transfer-Encoding` chunked — https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Transfer-Encoding
- FastAPI: `StreamingResponse` — https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse
- httpx: streaming responses & requests — https://www.python-httpx.org/advanced/clients/#streaming-responses
