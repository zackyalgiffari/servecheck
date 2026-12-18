"""Pure ASGI middleware for a server that runs on the user's own machine: Host check, body limit, headers."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any
from urllib.parse import urlsplit

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


async def _json_error(send: Send, status: int, detail: str, headers: list[tuple[bytes, bytes]] | None = None) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
            + (headers or []),
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodyLimit:
    """Reject request bodies over a limit with 413, whether or not they declare a Content-Length.

    A body that grows past the limit while streaming is answered with 413 at once. The app then sees the client
    disconnect, and anything it tries to send afterwards is dropped. Raising instead would not work: FastAPI turns
    any exception raised while it reads the body into a 400.
    """

    def __init__(self, app: ASGIApp, default_limit: int, limits: dict[str, int] | None = None):
        self.app = app
        self.default_limit = default_limit
        self.limits = limits or {}  # path -> limit, for upload endpoints

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.limits.get(scope["path"], self.default_limit)
        message = f"The request body is larger than {limit:,} bytes."
        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _json_error(send, 413, message)
            return
        seen = 0
        started = rejected = False

        async def limited_receive() -> Message:
            nonlocal seen, rejected
            if rejected:
                return {"type": "http.disconnect"}
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    rejected = True
                    if not started:
                        await _json_error(send, 413, message)
                    return {"type": "http.disconnect"}
            return msg

        async def guarded_send(msg: Message) -> None:
            nonlocal started
            if rejected:
                return
            if msg["type"] == "http.response.start":
                started = True
            await send(msg)

        await self.app(scope, limited_receive, guarded_send)


# The UI needs inline styles (Radix positioning, Recharts) and data: URIs for fonts and images; nothing else.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


class SecurityHeaders:
    def __init__(self, app: ASGIApp, csp_exempt_prefixes: tuple[str, ...] = ("/api/docs",)):
        self.app = app
        self.csp_exempt_prefixes = csp_exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with_csp = not scope["path"].startswith(self.csp_exempt_prefixes)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers += [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"x-frame-options", b"DENY"),
                ]
                if with_csp:
                    headers.append((b"content-security-policy", CSP.encode()))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


def host_name(host_header: str) -> str:
    """The host part of a Host header, lowercased: "LocalHost:8000" -> "localhost", "[::1]:8000" -> "::1"."""
    h = host_header.strip().lower()
    if h.startswith("["):
        return h[1 : h.find("]")] if "]" in h else h
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


class HostCheck:
    """Answer only requests addressed to, and (for writes) sent from, an allowed host name.

    ServeCheck listens on 127.0.0.1 and has no login, so two browser attacks need closing:
    - DNS rebinding: a web page points a domain it owns at 127.0.0.1 and calls the API as if it were same-origin. The
      Host header then names that domain, so it is refused.
    - Cross-site requests: a page on another site submits a form to http://127.0.0.1:8000. Browsers send an Origin
      header with such requests, so a POST from an origin that is not allowed is refused. Tools like curl send no
      Origin and are not affected.
    """

    def __init__(self, app: ASGIApp, allowed: list[str]):
        self.app = app
        self.allowed = {a.lower() for a in allowed}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or "*" in self.allowed:
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        if host_name(headers.get(b"host", b"").decode("latin-1")) not in self.allowed:
            await _json_error(
                send,
                400,
                "Unknown host. Open ServeCheck at http://127.0.0.1 or http://localhost, or add this host to "
                "SERVECHECK_ALLOWED_HOSTS.",
            )
            return
        origin = headers.get(b"origin")
        if origin is not None and scope.get("method", "GET") not in ("GET", "HEAD", "OPTIONS"):
            origin_host = urlsplit(origin.decode("latin-1")).hostname or ""
            if origin_host.lower() not in self.allowed:
                await _json_error(send, 403, "Requests from other web sites are not accepted.")
                return
        await self.app(scope, receive, send)
