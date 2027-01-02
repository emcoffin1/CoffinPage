import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import httpx
from fastapi import FastAPI, WebSocket
from uvicorn import Config

from api.https_gate import HTTPSGate


POLLING_URL = "/_nicegui_ws/socket.io/?EIO=4&transport=polling"
WEBSOCKET_URL = "/_nicegui_ws/socket.io/?EIO=4&transport=websocket"


def make_app(*, enabled=True):
    @asynccontextmanager
    async def lifespan(app):
        app.state.started = True
        yield
        app.state.started = False

    app = FastAPI(lifespan=lifespan)
    if enabled:
        app.add_middleware(HTTPSGate)

    @app.get("/")
    async def dashboard():
        return {"started": getattr(app.state, "started", False)}

    @app.post("/api/readings")
    async def readings(payload: dict):
        return {"ack": True, "readings": payload["readings"]}

    @app.get("/api/other")
    @app.get("/filex-assets/asset.js")
    @app.get("/_nicegui_ws/socket.io/")
    async def protected_route():
        return {"ok": True}

    @app.websocket("/_nicegui_ws/socket.io/")
    async def dashboard_socket(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_text(websocket.scope["scheme"])
        await websocket.close()

    return app


def behind_uvicorn(app):
    config = Config(app, proxy_headers=True, forwarded_allow_ips="127.0.0.1", log_config=None)
    config.load()
    return config.loaded_app


def make_client(*, enabled=True, peer="192.168.68.53", scheme="http"):
    transport = httpx.ASGITransport(app=behind_uvicorn(make_app(enabled=enabled)), client=(peer, 50000))
    return httpx.AsyncClient(transport=transport, base_url=f"{scheme}://coffin.test")


async def connect_websocket(*, scheme="ws", peer="192.168.68.53", headers=()):
    path, query = WEBSOCKET_URL.split("?", 1)
    scope = {
        "type": "websocket", "scheme": scheme, "path": path, "query_string": query.encode(),
        "headers": list(headers), "client": (peer, 50000), "root_path": "",
    }
    receive = AsyncMock(return_value={"type": "websocket.connect"})
    send = AsyncMock()
    await behind_uvicorn(make_app())(scope, receive, send)
    return [call.args[0] for call in send.await_args_list]


class HTTPSEnforcementTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_allows_http_dashboard(self):
        async with make_client(enabled=False) as client:
            response = await client.get("/")
            self.assertEqual(response.status_code, 200)

    async def test_enabled_preserves_lifespan(self):
        app = make_app()
        receive = AsyncMock(side_effect=[{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])
        send = AsyncMock()
        await behind_uvicorn(app)({"type": "lifespan"}, receive, send)
        self.assertEqual([call.args[0]["type"] for call in send.await_args_list],
                         ["lifespan.startup.complete", "lifespan.shutdown.complete"])
        self.assertFalse(app.state.started)

    async def test_dashboard_requires_https(self):
        async with make_client() as client:
            self.assertEqual((await client.get("/")).status_code, 403)
        async with make_client(scheme="https") as client:
            self.assertEqual((await client.get("/")).status_code, 200)

    async def test_readings_are_allowed_over_both_schemes(self):
        payload = {"readings": {"Kitchen": 72.5}}
        for scheme in ("http", "https"):
            async with make_client(scheme=scheme) as client:
                response = await client.post("/api/readings", json=payload)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"ack": True, **payload})

    async def test_http_exception_requires_exact_path_and_method(self):
        async with make_client() as client:
            for method, path in (
                ("GET", "/api/readings"),
                ("PUT", "/api/readings"),
                ("POST", "/api/readings/"),
                ("POST", "/api/readings/other"),
                ("GET", "/api/other"),
            ):
                with self.subTest(method=method, path=path):
                    self.assertEqual((await client.request(method, path, follow_redirects=False)).status_code, 403)

    async def test_static_assets_and_polling_require_https(self):
        for scheme, status in (("http", 403), ("https", 200)):
            async with make_client(scheme=scheme) as client:
                for path in ("/filex-assets/asset.js", POLLING_URL):
                    self.assertEqual((await client.get(path)).status_code, status)

    async def test_websocket_requires_wss(self):
        self.assertEqual(await connect_websocket(), [{"type": "websocket.close", "code": 1008}])
        messages = await connect_websocket(scheme="wss")
        self.assertEqual(messages[0]["type"], "websocket.accept")
        self.assertEqual(messages[1]["text"], "wss")

    async def test_untrusted_proxy_headers_do_not_override_scheme(self):
        headers = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "127.0.0.1"}
        async with make_client() as client:
            self.assertEqual((await client.get("/", headers=headers)).status_code, 403)
        messages = await connect_websocket(headers=((b"x-forwarded-proto", b"https"),
                                                    (b"x-forwarded-for", b"127.0.0.1")))
        self.assertEqual(messages, [{"type": "websocket.close", "code": 1008}])

    async def test_trusted_proxy_can_forward_https_and_wss(self):
        headers = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "100.64.0.2"}
        async with make_client(peer="127.0.0.1") as client:
            self.assertEqual((await client.get("/")).status_code, 403)
            self.assertEqual((await client.get("/", headers=headers)).status_code, 200)
            self.assertEqual((await client.get(POLLING_URL, headers=headers)).status_code, 200)
        messages = await connect_websocket(peer="127.0.0.1", headers=((b"x-forwarded-proto", b"https"),
                                                                     (b"x-forwarded-for", b"100.64.0.2")))
        self.assertEqual(messages[0]["type"], "websocket.accept")
        self.assertEqual(messages[1]["text"], "wss")

    async def test_legacy_ota_path_gets_no_http_exception_or_route(self):
        path = "/api/firmware/xiao/manifest"
        async with make_client() as client:
            self.assertEqual((await client.get(path)).status_code, 403)
        async with make_client(scheme="https") as client:
            self.assertEqual((await client.get(path)).status_code, 404)


if __name__ == "__main__":
    unittest.main()
