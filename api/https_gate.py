from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class HTTPSGate:
    """Require a secure ASGI scheme, except for the ESP32 readings endpoint."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Uvicorn resolves the scheme using headers from the trusted proxy.
        scheme = scope.get("scheme")
        if scope["type"] == "http" and scheme != "https":
            is_reading = scope["method"] == "POST" and scope["path"] == "/api/readings"
            if not is_reading:
                await PlainTextResponse("HTTPS required.", status_code=403)(scope, receive, send)
                return
        elif scope["type"] == "websocket" and scheme != "wss":
            await send({"type": "websocket.close", "code": 1008})
            return

        await self.app(scope, receive, send)
