import hmac
import json

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from factory_core.storage import _invalid_constant, _unique_pairs


class LocalSecurity:
    def __init__(self, app: ASGIApp, *, token: str, port: int, max_body: int = 16_000_000):
        self.app, self.token = app, token.encode("ascii")
        self.hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}
        self.max_body = max_body

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        headers: dict[bytes, list[bytes]] = {}
        for key, value in scope["headers"]:
            headers.setdefault(key.lower(), []).append(value)

        async def secured(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []),
                                      (b"cache-control", b"no-store"),
                                      (b"x-content-type-options", b"nosniff"),
                                      (b"x-frame-options", b"DENY"),
                                      (b"referrer-policy", b"no-referrer")]
            await send(message)

        async def error(status: int, text: str):
            await JSONResponse({"error": text}, status_code=status)(scope, receive, secured)

        hosts, origins = headers.get(b"host", []), headers.get(b"origin", [])
        if len(hosts) != 1 or hosts[0] not in self.hosts:
            return await error(403, "Host no permitido")
        if origins and (len(origins) != 1 or origins[0] != b"http://" + hosts[0]):
            return await error(403, "Origen no permitido")
        if any(value.lower() == b"cross-site" for value in headers.get(b"sec-fetch-site", [])):
            return await error(403, "Solicitud entre sitios no permitida")
        api = scope["path"].startswith("/api/")
        if api:
            tokens = headers.get(b"x-factory-token", [])
            if len(tokens) != 1 or not hmac.compare_digest(tokens[0], self.token):
                return await error(403, "Token invalido")
        if scope["method"] not in ("GET", "POST"):
            return await error(405, "Metodo no permitido")
        if scope["method"] == "POST":
            media = headers.get(b"content-type", [])
            if len(media) != 1 or media[0].split(b";", 1)[0].strip().lower() != b"application/json":
                return await error(415, "Se espera JSON")
        lengths = headers.get(b"content-length", [])
        if lengths and (len(lengths) != 1 or not lengths[0].isdigit()):
            return await error(400, "Longitud no valida")
        if lengths and (len(lengths[0]) > 20 or int(lengths[0]) > self.max_body):
            return await error(413, "Demasiado grande")
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_body:
                return await error(413, "Demasiado grande")
            if not message.get("more_body", False):
                break
        if scope["method"] == "POST":
            try:
                value = json.loads(bytes(body).decode("utf-8-sig"),
                                   object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
                if not isinstance(value, dict):
                    raise ValueError("Se necesita un objeto JSON")
            except (ValueError, RecursionError):
                return await error(400, "JSON no valido")
            scope.setdefault("state", {})["body"] = value
        consumed = False

        async def replay():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, secured)
