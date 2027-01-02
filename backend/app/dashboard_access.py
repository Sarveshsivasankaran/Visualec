"""Keep operator controls local while allowing the authenticated edge socket."""
import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Settings


def _ip(value: str):
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _local_host(value: str) -> bool:
    try:
        parsed = urlsplit("//" + value)
        host = parsed.hostname
        # Accessing port validates it; reject userinfo, paths, query and fragment.
        _ = parsed.port
        if not host or parsed.username is not None or parsed.path or parsed.query or parsed.fragment:
            return False
    except ValueError:
        return False
    address = _ip(host)
    return host == "localhost" or bool(address and address.is_loopback)


class DashboardAccessMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings

    async def _trusted_peer(self, scope: Scope) -> bool:
        peer = scope.get("client")
        address = _ip(peer[0]) if peer else None
        if address is None:
            return False
        if address.is_loopback:
            return True
        # Optional dedicated reverse proxy on a private container network.
        # Never consult X-Forwarded-For, Forwarded, or user-supplied identity.
        if self.settings.dashboard_proxy_host:
            try:
                entries = await asyncio.to_thread(
                    socket.getaddrinfo, self.settings.dashboard_proxy_host, None,
                    type=socket.SOCK_STREAM,
                )
            except OSError:
                return False
            return any(_ip(entry[4][0]) == address for entry in entries)
        return False

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        kind = scope["type"]
        if kind not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        # The edge protocol already checks its own dedicated device token.
        if kind == "websocket" and scope.get("path") == "/ws/edge":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        origin = headers.get("origin")
        scheme = "https" if scope.get("scheme") in ("https", "wss") else "http"
        allowed_origin = (
            origin is None
            or origin == f"{scheme}://{host}"
            or origin in self.settings.allowed_origins
        )
        if _local_host(host) and allowed_origin and await self._trusted_peer(scope):
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            await send({"type": "websocket.close", "code": 1008,
                        "reason": "Dashboard access is local only"})
        else:
            await JSONResponse({"detail": "Dashboard access is local only"}, status_code=403)(
                scope, receive, send
            )
