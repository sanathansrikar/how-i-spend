import base64
import secrets

from starlette.types import ASGIApp, Receive, Scope, Send

# Health stays open so the host's liveness probe works without credentials.
OPEN_PATHS = {"/api/v1/health"}


class BasicAuthMiddleware:
    """Single-user password gate: any username, one shared password (HTTP Basic).

    Pure ASGI middleware (pattern: decorator around the app): runs before routing, so it also
    protects the static frontend. Browsers show a native login prompt and remember it.
    """

    def __init__(self, app: ASGIApp, password: str) -> None:
        self.app = app
        self.password = password

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in OPEN_PATHS or self._authorized(scope):
            await self.app(scope, receive, send)
            return
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"www-authenticate", b'Basic realm="how-i-spend", charset="UTF-8"'),
                    (b"content-type", b"text/plain"),
                    (b"content-length", b"12"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"Unauthorized"})

    def _authorized(self, scope: Scope) -> bool:
        headers = dict(scope["headers"])
        scheme, _, token = headers.get(b"authorization", b"").decode().partition(" ")
        if scheme.lower() != "basic":
            return False
        try:
            _, _, supplied = base64.b64decode(token).decode().partition(":")
        except ValueError:
            return False
        # compare_digest: constant-time comparison, so response timing can't leak the password.
        return secrets.compare_digest(supplied.encode(), self.password.encode())
