"""Pure-ASGI middleware: request guard and catch-all 500 (Task 15.2).

Stack, outermost first: CORS, ``CatchAllMiddleware``, ``GuardMiddleware``, routes.
Both middleware sit INSIDE the CORS layer so 413/429/500 responses carry CORS headers
(Starlette's ServerErrorMiddleware answers outside CORS and would not).
"""

from __future__ import annotations

import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hauntgraph.api.errors import error_response, internal_error_response
from hauntgraph.api.limiter import SlidingWindowLimiter, client_key
from hauntgraph.api.limits import ApiLimits
from hauntgraph.api.size import buffer_bounded, declared_length, replay

logger = logging.getLogger(__name__)

HEALTH_PATHS = frozenset({"/health", "/healthz"})


class CatchAllMiddleware:
    """Log the real exception server-side; answer a fixed generic JSON 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            logger.error(
                "unhandled error on %s %s",
                scope.get("method"),
                scope.get("path"),
                exc_info=(type(exc), exc, exc.__traceback__),
            )
            if started:
                raise
            await internal_error_response()(scope, receive, send)


class GuardMiddleware:
    """Per-client rate limit and request body size bound."""

    def __init__(self, app: ASGIApp, limits: ApiLimits) -> None:
        self.app = app
        self.limits = limits
        self.write_limiter = self._limiter(limits.write_requests)
        self.read_limiter = self._limiter(limits.read_requests)

    def _limiter(self, hits: int | None) -> SlidingWindowLimiter | None:
        if hits is None:
            return None
        return SlidingWindowLimiter(
            hits, self.limits.window_seconds, self.limits.max_tracked_clients
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") in HEALTH_PATHS:
            await self.app(scope, receive, send)
            return
        is_write = scope.get("method") in {"POST", "PUT", "PATCH", "DELETE"}
        limiter = self.write_limiter if is_write else self.read_limiter
        if limiter is not None:
            wait = limiter.check(client_key(scope, self.limits.trusted_proxies))
            if wait is not None:
                response = error_response(
                    429,
                    "rate_limited",
                    "too many requests; retry later",
                    headers={"Retry-After": str(wait)},
                    retry_after_seconds=wait,
                )
                await response(scope, receive, send)
                return
        cap = self.limits.max_body_bytes
        if cap is None:
            await self.app(scope, receive, send)
            return
        length = declared_length(scope)
        if length is not None and (length < 0 or length > cap):
            await self._too_large(scope, receive, send)
            return
        if scope.get("method") in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return
        messages = await buffer_bounded(receive, cap)
        if messages is None:
            await self._too_large(scope, receive, send)
            return
        await self.app(scope, replay(messages, receive), send)

    @staticmethod
    async def _too_large(scope: Scope, receive: Receive, send: Send) -> None:
        response = error_response(413, "request_too_large", "request body is too large")
        await response(scope, receive, send)
