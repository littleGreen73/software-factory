"""Paridad de api-runner.test.js: adaptadores de API directa contra servidores HTTP locales reales."""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import pytest
from pydantic import SecretStr

from factory_core.budget import BudgetLedger
from factory_core.models import Configuration
from factory_core.prompts import Prompt
from factory_core.providers import Invocation, ProviderConfig, invoke_api
from factory_core.tools import WorkspaceTools

KEY = "dummy-api-value"
CASES = {
    "openai-api": ("/v1", "/v1/chat/completions", lambda body: {
        "id": "x", "object": "chat.completion", "created": 1, "model": "fixture-model",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "RESULTADO: LISTO"},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}}),
    "deepseek-api": ("", "/chat/completions", lambda body: {
        "id": "x", "object": "chat.completion", "created": 1, "model": "fixture-model",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "VEREDICTO: OK"},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}),
    "anthropic-api": ("", "/v1/messages", lambda body: {
        "id": "x", "type": "message", "role": "assistant", "model": "fixture-model",
        "content": [{"type": "text", "text": "RESULTADO: LISTO"}], "stop_reason": "end_turn",
        "usage": {"input_tokens": 9, "output_tokens": 4}}),
    "gemini-api": ("", "/v1beta/models/fixture-model:generateContent", lambda body: {
        "candidates": [{"content": {"parts": [{"text": "RESULTADO: LISTO"}], "role": "model"},
                        "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 6, "candidatesTokenCount": 2, "totalTokenCount": 8}}),
}


class Fixture:
    def __init__(self, respond):
        self.requests = []
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fixture.requests.append(dict(path=self.path, headers={k.lower(): v for k, v in self.headers.items()},
                                             body=body))
                raw = json.dumps(respond(body)).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.mark.parametrize("kind", list(CASES))
def test_direct_api_adapters_use_local_http_and_report_tokens_without_known_usd(kind, tmp_path, monkeypatch):
    prefix, endpoint, respond = CASES[kind]
    fixture = Fixture(respond)
    monkeypatch.setattr(ProviderConfig, "secret", lambda self: SecretStr(KEY))
    workdir = tmp_path / "repo"
    workdir.mkdir()
    (workdir / "sample.md").write_text("fixture file content", encoding="utf-8")
    invocation = Invocation(BudgetLedger(tmp_path / "ledger"), Configuration(), "T-001", "builder",
                            Prompt("Fixture prompt; no real user data.", "1.0.0", "a" * 64), kind,
                            tmp_path / "usage.jsonl")
    try:
        config = ProviderConfig(kind=kind, model="fixture-model", endpoint=fixture.base + prefix)
        output = asyncio.run(invoke_api(config, WorkspaceTools(workdir, "builder"), "Fixture prompt", invocation))
    finally:
        fixture.close()
    assert output in ("RESULTADO: LISTO", "VEREDICTO: OK")
    assert len(fixture.requests) == 1
    request = fixture.requests[0]
    assert urlparse(request["path"]).path == endpoint
    headers, body = request["headers"], request["body"]
    if kind in ("openai-api", "deepseek-api"):
        assert headers["authorization"] == f"Bearer {KEY}"
        assert body["model"] == "fixture-model"
        if kind == "openai-api":
            assert body["store"] is False
        else:
            assert "store" not in body
    elif kind == "anthropic-api":
        assert headers["x-api-key"] == KEY and headers["anthropic-version"] == "2023-06-01"
    else:
        assert headers["x-goog-api-key"] == KEY
        assert "key" not in parse_qs(urlparse(request["path"]).query)
    usage = json.loads((tmp_path / "usage.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert usage["costUSD"] is None, "el coste USD de una API directa es desconocido, nunca 0"
    assert usage["input"] > 0 and usage["model"] == "fixture-model"
    assert usage.get("turns", 1) == 1
    ledger = invocation.ledger.read().total
    assert ledger.calls == 1 and ledger.unknown == 1
    live = tmp_path / "live.jsonl"
    text = output + (live.read_text(encoding="utf-8") if live.exists() else "") + json.dumps(usage)
    assert KEY not in text


@pytest.mark.skipif(__import__("shutil").which("node") is None, reason="La puerta del piloto usa node --test")
def test_pipeline_routes_selected_api_provider_for_review_and_reserves_one_call(tmp_path, monkeypatch):
    from factory_core import provider_registry
    from factory_core.models import Configuration
    from factory_core.pipeline import Pipeline
    from factory_core.provider_registry import load_router
    from factory_core.runner import run_queue
    from test_parity_pilot import Pilot

    fixture = Fixture(lambda body: {
        "id": "x", "object": "chat.completion", "created": 1, "model": "fixture-model",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "Sin defectos.\nVEREDICTO: OK\nRIESGO: bajo"},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 17, "completion_tokens": 5, "total_tokens": 22}})
    # Credenciales sintéticas: en Windows irían cifradas con DPAPI; aquí se descifran como texto.
    monkeypatch.setattr(provider_registry, "unprotect", lambda value: value["data"])
    monkeypatch.setattr(ProviderConfig, "secret", lambda self: SecretStr(KEY))
    pilot = Pilot(tmp_path)
    pilot.config = Configuration(TestCmd="node --test", Providers={"reviewer": "localapi"})
    registry = tmp_path / "providers.json"
    registry.write_text(json.dumps({"localapi": {"adaptador": "openai-api", "modelo": "fixture-model", "env": {
        "OPENAI_API_KEY": {"protection": "synthetic", "data": KEY},
        "OPENAI_BASE_URL": {"protection": "synthetic", "data": fixture.base + "/v1"}}}}), encoding="utf-8")
    pilot.add_task("T-9")

    class Fake:
        def invoke_validated(self, tools, prompt, invocation, parser):
            return parser(pilot.respond(tools, prompt, invocation))

    pipeline = Pipeline(pilot.engine, pilot.home, pilot.vault, pilot.config, "0.0.1", target=pilot.target,
                        router_factory=lambda role: load_router(pilot.config, role, registry, enabled=True)
                        if role == "reviewer" else Fake())
    try:
        lines = []
        assert run_queue(pipeline, 1, lines.append) == 0, lines
    finally:
        fixture.close()
    assert pilot.merged("T-9")
    assert [urlparse(r["path"]).path for r in fixture.requests] == ["/v1/chat/completions"]
    factory = pilot.home / ".factory"
    usage = [json.loads(line) for line in (factory / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(usage) == 1
    assert usage[0]["provider"] == "localapi" and usage[0]["agent"] == "reviewer"
    assert usage[0]["costUSD"] is None and usage[0]["usdKnown"] is False and usage[0]["input"] == 17
    budget = json.loads((factory / "budget.json").read_text(encoding="utf-8"))
    assert budget["total"]["calls"] == 1 and budget["total"]["unknown"] == 1
    assert KEY not in json.dumps(usage)
