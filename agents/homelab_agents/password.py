"""Password check for a web application."""

import hmac
from typing import Any

MIN_LENGTH = 32


class RequirePassword:
    """Pass a request on only with `Authorization: Bearer <password>`. Health checks need none."""

    def __init__(self, app: Any, password: str) -> None:
        if len(password) < MIN_LENGTH:
            raise ValueError(f"The password needs at least {MIN_LENGTH} characters.")
        self._app = app
        self._expected = f"Bearer {password}".encode()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan" or (scope["type"] == "http" and scope["path"] == "/health"):
            await self._app(scope, receive, send)
            return
        given = dict(scope["headers"]).get(b"authorization", b"")
        if scope["type"] == "http" and hmac.compare_digest(given, self._expected):
            await self._app(scope, receive, send)
            return
        await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"Wrong or missing password"})
