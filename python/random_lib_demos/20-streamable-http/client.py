"""
Client for the streamable HTTP demo.

Run with (server must be up first):
    .venv/bin/uvicorn 20-streamable-http.server:app --port 8000
    .venv/bin/python 20-streamable-http/client.py          # stream a response
    .venv/bin/python 20-streamable-http/client.py --upload # stream a request body
    .venv/bin/python 20-streamable-http/client.py --raw-socket  # peek at the wire

Three views of streaming, in increasing depth:

1. Default: httpx streams the *response* — aiter_bytes() yields each chunk
   as it arrives, and we print words as they land instead of waiting for the
   whole body.
2. --upload: httpx streams the *request* body (a generator instead of a
   fixed bytes object), and the server counts the chunks as they arrive.
3. --raw-socket: forgets HTTP libraries and speaks the protocol with a plain
   socket, so you can SEE the chunked transfer encoding: each chunk is
   "<hex size>\r\n<bytes>\r\n", and the body ends with "0\r\n\r\n".
"""

import argparse
import asyncio
import socket

import httpx

BASE = "http://localhost:8000"


async def stream_response():
    """Watch the server's async generator arrive chunk by chunk."""
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("GET", f"{BASE}/stream/words") as response:
            print(f"HTTP {response.status_code}, content-type={response.headers['content-type']}")
            print(f"content-length={response.headers.get('content-length', '<absent — chunked!>')}\n")

            # aiter_bytes() yields one network chunk at a time, the moment it
            # arrives. No waiting for the full body.
            async for chunk in response.aiter_bytes():
                print(f"  chunk: {chunk.decode()!r}")


async def stream_upload():
    """Send a request body in chunks — a streaming *request*."""

    async def body_chunks():
        # One upload per line, 0.2s apart, so the wire shows a chunked request.
        for i in range(1, 6):
            await asyncio.sleep(0.2)
            yield f"line {i} — chunked upload\n".encode()

    async with httpx.AsyncClient(timeout=None) as client:
        response = await client.post(f"{BASE}/upload", content=body_chunks())
        print(f"HTTP {response.status_code}: {response.json()}")


async def raw_socket():
    """Speak HTTP/1.1 by hand so the chunked framing is visible."""
    reader, writer = await asyncio.open_connection("localhost", 8000)
    writer.write(
        b"GET /stream/numbers?limit=3 HTTP/1.1\r\n"
        b"Host: localhost:8000\r\n"
        b"Connection: close\r\n\r\n"
    )
    await writer.drain()

    lines = []
    while True:
        line = await reader.readline()  # headers are line-delimited
        if line in (b"\r\n", b""):
            break
        lines.append(line)
    print("Response headers:")
    for line in lines:
        print("  " + line.decode().rstrip())
    print()

    print("Body (raw chunked wire format):")
    while True:
        size_line = await reader.readline()
        print("  " + size_line.decode().rstrip())
        size = int(size_line.strip(), 16)
        if size == 0:
            # consume the blank line after the terminal 0-sized chunk
            await reader.readline()
            break
        chunk = await reader.readexactly(size)
        print("  " + chunk.decode().rstrip())
        await reader.readline()  # trailing CRLF after the chunk data
    writer.close()
    await writer.wait_closed()
    print("\nThere's the protocol: hex size, data, CRLF — repeat — then 0 and CRLF.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true", help="stream a request body instead")
    parser.add_argument("--raw-socket", action="store_true", help="dump the raw chunked wire format")
    args = parser.parse_args()

    if args.raw_socket:
        asyncio.run(raw_socket())
    elif args.upload:
        asyncio.run(stream_upload())
    else:
        asyncio.run(stream_response())
