import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_p0.inventory import ROOT

TOKEN = "0123456789abcdef" * 4
AUTH = {"x-factory-token": TOKEN}


@pytest.fixture
def client(tmp_path, no_external_network):
    registry = tmp_path / "projects.json"
    registry.write_text(json.dumps({}))
    app = create_app(ROOT / "engine", registry, token=TOKEN, max_body=4096)
    return TestClient(app, base_url="http://127.0.0.1:5680")


def test_token_bootstraps_only_through_host_validated_html(client):
    response = client.get("/")
    assert response.status_code == 200 and TOKEN in response.text
    assert "__TOKEN__" not in response.text
    assert '<html data-factory-engine="py"' in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    assert client.get("/api/health").status_code == 403
    health = client.get("/api/health", headers=AUTH)
    assert health.status_code == 200 and health.json()["engine"] == "py-experimental"
    assert client.get("/api/projects", headers=AUTH).json() == []


def test_health_and_tutorial_resources_work_without_ai_credentials(client):
    health = client.get("/api/health", headers=AUTH)
    assert health.status_code == 200 and health.json()["engine"] == "py-experimental"
    for resource in ("/tutorial.js", "/tutorial-model.js", "/documentos.js", "/chat-ui.js"):
        assert client.get(resource).status_code == 200


@pytest.mark.parametrize("headers", [
    {"host": "evil.invalid:5680"}, {"host": "127.0.0.1:5681"},
    {"host": "localhost.evil.invalid:5680"},
    {"origin": "http://evil.invalid"}, {"origin": "null"},
    {"origin": "http://localhost:5680"}, {"sec-fetch-site": "cross-site"},
])
def test_static_and_api_reject_foreign_host_or_origin(client, headers):
    assert client.get("/", headers=headers).status_code == 403
    assert client.get("/api/health", headers={**AUTH, **headers}).status_code == 403


def test_no_localhost_bypass_and_no_open_cors(client):
    assert client.get("/api/projects", headers={"host": "localhost:5680"}).status_code == 403
    result = client.get("/api/projects", headers={**AUTH, "host": "localhost:5680",
                                                "origin": "http://localhost:5680"})
    assert result.status_code == 200
    assert "access-control-allow-origin" not in result.headers
    assert client.options("/api/projects", headers=AUTH).status_code == 405


def test_unsupported_http_methods_are_rejected(client):
    assert client.put("/api/design/new", json={}, headers=AUTH).status_code == 405
    assert client.delete("/api/status", headers=AUTH).status_code == 405


@pytest.mark.parametrize("body", ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', '[]', '{broken'])
def test_writes_validate_json_before_dispatch(client, body):
    response = client.post("/api/missing", content=body,
                           headers={**AUTH, "content-type": "application/json"})
    assert response.status_code == 400
    assert response.json() == {"error": "JSON no valido"}


def test_write_token_type_and_streamed_body_bounds(client):
    assert client.post("/api/missing", json={}).status_code == 403
    assert client.post("/api/missing", content="{}", headers=AUTH).status_code == 415
    response = client.post("/api/missing", content=iter([b'{"x":"', b"x" * 4096, b'"}']),
                           headers={**AUTH, "content-type": "application/json"})
    assert response.status_code == 413
    assert client.post("/api/missing", json={}, headers=AUTH).status_code == 404
    assert client.post("/api/missing", json={}, headers={
        **AUTH, "content-length": "9" * 5000,
    }).status_code == 413
    assert client.post("/ui.js", json={}, headers=AUTH).status_code == 404


def test_static_allowlist_never_serves_backend_or_registry(client):
    index = client.get("/")
    assert index.status_code == 200 and TOKEN in index.text and "__TOKEN__" not in index.text
    for path in ("/server.js", "/mdstore.js", "/projects.json", "/../providers.json",
                 "/api/openapi.json", "/docs"):
        assert client.get(path, headers=AUTH).status_code == 404
    assert client.get("/ui.js").status_code == 200


def test_duplicate_auth_or_host_headers_fail_closed(client):
    assert client.get("/api/health", headers=[("x-factory-token", TOKEN),
                                              ("x-factory-token", TOKEN)]).status_code == 403
    assert client.get("/", headers=[("host", "127.0.0.1:5680"),
                                   ("host", "127.0.0.1:5680")]).status_code == 403


def test_each_app_has_independent_random_token(tmp_path):
    first = create_app(ROOT / "engine", tmp_path / "missing.json")
    second = create_app(ROOT / "engine", tmp_path / "missing.json")
    assert first.state.token != second.state.token
    assert len(first.state.token) == 64


def test_real_ui_helpers_authenticate_reads_and_writes_without_leaking_token():
    module = json.dumps((ROOT / "engine" / "dashboard" / "ui.js").as_uri())
    script = f"""
        import assert from 'node:assert/strict';
        globalThis.document = {{ querySelector: () => ({{ content: 'synthetic-token' }}) }};
        const calls = [];
        globalThis.fetch = async (url, opts) => {{
            calls.push(url);
            assert.equal(opts.headers['x-factory-token'], 'synthetic-token');
            assert.equal(opts.redirect, 'error');
            return {{ ok: true, json: async () => ({{ ok: true }}) }};
        }};
        const {{ getJson, postJson }} = await import({module});
        await getJson('/api/health');
        await postJson('/api/md/guardar', {{ markdown: 'synthetic' }});
        await assert.rejects(getJson('https://foreign.invalid/api/health'));
        await assert.rejects(postJson('//foreign.invalid/api/write', {{}}));
        assert.equal(calls.length, 2);
    """
    subprocess.run(["node", "--input-type=module", "-e", script],
                   check=True, capture_output=True, timeout=30)
