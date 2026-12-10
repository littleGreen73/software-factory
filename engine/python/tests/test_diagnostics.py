import json
import shutil
import subprocess

import pytest

from factory_api.diagnostics import TOOL_NAMES, diagnostics
from factory_p0.inventory import ROOT
from test_api import client, AUTH

pytestmark = pytest.mark.usefixtures("no_external_network")


def test_native_diagnostic_matches_node_metadata_without_executing_tools():
    seen = []
    def discover(name):
        seen.append(name)
        return "private-tool-location" if name == "git" else None
    result = diagnostics(ROOT / "engine", (ROOT / "engine" / "VERSION").read_text().strip(), discover=discover)
    assert seen == list(TOOL_NAMES)
    assert result["python"] and result["node"] is None
    assert result["authChecked"] is result["quotaChecked"] is False
    assert result["tools"] == [dict(name=name, available=name == "git") for name in TOOL_NAMES]
    script = f"""
        const {{ diagnostics, TOOL_NAMES }} = await import({json.dumps(
            (ROOT / 'engine' / 'dashboard' / 'diagnostics.js').as_uri())});
        console.log(JSON.stringify(await diagnostics(async () => ({{
            stdout: JSON.stringify(TOOL_NAMES.map(name => ({{name,available:name==='git'}})))
        }}))));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    legacy = json.loads(completed.stdout)
    for key in ("tools", "prompts", "platform", "authChecked", "quotaChecked"):
        assert result[key] == legacy[key]
    assert result["application"] == legacy["application"]
    raw = json.dumps(result)
    for secret in ("private-tool-location", "API_KEY", str(ROOT), "prompt-content"):
        assert secret not in raw


def test_http_diagnostic_is_authenticated_readonly_and_does_not_invoke_provider(client, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("No subprocess or provider invocation allowed")
    monkeypatch.setattr(subprocess, "Popen", fail)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert client.get("/api/diagnostics").status_code == 403
    response = client.get("/api/diagnostics", headers=AUTH)
    assert response.status_code == 200
    result = response.json()
    assert result["python"] and result["node"] is None
    assert not any(tool["available"] for tool in result["tools"])
    assert result["authChecked"] is result["quotaChecked"] is False
    assert len(result["prompts"]) == 3 and all(len(prompt["sha256"]) == 64 for prompt in result["prompts"])
    assert client.get("/api/diagnostics", headers=AUTH | dict(origin="https://evil.invalid")).status_code == 403


@pytest.mark.parametrize("kind", ["missing", "oversized", "invalid_utf8"])
def test_diagnostic_source_failure_is_visible_without_leaking_private_details(client, tmp_path, kind):
    engine = tmp_path / "synthetic-engine"
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    client.app.state.engine = engine
    path = engine / "prompts" / "builder.md"
    if kind == "missing":
        path.unlink()
    elif kind == "oversized":
        path.write_bytes(b"x" * 1_000_001)
    else:
        path.write_bytes(b"\xff")
    response = client.get("/api/diagnostics", headers=AUTH)
    assert response.status_code == 503
    assert str(tmp_path) not in response.text and "Traceback" not in response.text
