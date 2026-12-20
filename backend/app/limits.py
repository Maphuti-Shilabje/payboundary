import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import Depends, HTTPException, Request


async def enforce_body_limit(request: Request, max_bytes: int) -> bytes:
    """Read raw request body while enforcing a hard byte cap (HTTP 413)."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Request body exceeds limit of {max_bytes} bytes",
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Request body exceeds limit of {max_bytes} bytes",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def make_concurrency_dependency(max_concurrency: int) -> Callable[..., Any]:
    """Return a FastAPI Depends(...) guard enforcing max_concurrency via HTTP 429."""
    lock = asyncio.Lock()
    state = {"in_flight": 0}

    async def slot_guard() -> AsyncIterator[None]:
        async with lock:
            if state["in_flight"] >= max_concurrency:
                raise HTTPException(
                    status_code=429,
                    detail=f"Intake concurrency limit ({max_concurrency}) exceeded",
                )
            state["in_flight"] += 1
        try:
            yield
        finally:
            async with lock:
                state["in_flight"] -= 1

    # Pass max_concurrency to FastAPI 0.168 Depends as required by FR-INT-005.
    return Depends(slot_guard, max_concurrency=max_concurrency + 1)
