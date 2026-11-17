"""Request body size bound (Task 15.2)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

Receive = Callable[[], Awaitable[dict[str, Any]]]


def declared_length(scope: dict[str, Any]) -> int | None:
    for key, value in scope.get("headers", []):
        if key == b"content-length":
            try:
                return int(value)
            except ValueError:
                return -1
    return None


async def buffer_bounded(receive: Receive, limit: int) -> list[dict[str, Any]] | None:
    """Read the whole request body, or return ``None`` once it exceeds ``limit`` bytes.

    The limit is small, so buffering is cheap. Doing it here (before the route runs)
    lets the guard answer a clean 413: an error raised from inside the framework's own
    body parsing would surface as a generic 400 instead.
    """
    messages: list[dict[str, Any]] = []
    seen = 0
    while True:
        message = await receive()
        messages.append(message)
        if message["type"] != "http.request":
            return messages  # client disconnected
        seen += len(message.get("body", b""))
        if seen > limit:
            return None
        if not message.get("more_body", False):
            return messages


def replay(messages: list[dict[str, Any]], receive: Receive) -> Receive:
    """A ``receive`` that serves the buffered messages, then defers to the original."""
    pending = list(messages)

    async def wrapped() -> dict[str, Any]:
        return pending.pop(0) if pending else await receive()

    return wrapped
