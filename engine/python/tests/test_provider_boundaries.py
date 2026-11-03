import json
import socket
import subprocess

import pytest
from pydantic import ValidationError

from factory_core.providers import ProviderConfig, ProviderFailure, parse_cli
from factory_core.tools import ToolDenied, WorkspaceTools

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.mark.parametrize("value", [-1, True, "2", None, float("nan")])
def test_cli_rejects_malformed_token_counts(value):
    raw = json.dumps({"type": "result", "result": "done", "usage": {"input_tokens": value}})
    with pytest.raises(ProviderFailure, match="metricas"):
        parse_cli("claude", raw)


@pytest.mark.parametrize("value", [-1, True, "0.5", float("inf")])
def test_cli_rejects_unverifiable_cost(value):
    raw = json.dumps({"type": "result", "result": "done", "total_cost_usd": value})
    with pytest.raises(ProviderFailure, match="coste"):
        parse_cli("claude", raw)


@pytest.mark.parametrize("kind,event", [
    ("claude", {"type": "result", "result": "done", "usage": None}),
    ("copilot", {"type": "assistant.message", "data": []}),
    ("codex", {"type": "item.completed", "item": None}),
])
def test_cli_rejects_malformed_event_objects(kind, event):
    with pytest.raises(ProviderFailure):
        parse_cli(kind, json.dumps(event))


@pytest.mark.parametrize("endpoint", ["https:///v1", "https://host:bad/v1", "https://host:0/v1"])
def test_endpoint_requires_host_and_valid_port(endpoint):
    with pytest.raises(ValidationError):
        ProviderConfig(kind="openai-api", model="fake", endpoint=endpoint)


def test_provider_tests_block_external_network():
    with pytest.raises(AssertionError, match="external"):
        socket.getaddrinfo("provider.invalid", 443)
    with socket.socket() as connection:
        with pytest.raises(AssertionError, match="external"):
            connection.connect(("203.0.113.1", 443))


def test_git_diff_uses_sensitive_filter_and_literal_paths(tmp_path):
    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=Factory Test", "-c", "user.email=test@invalid", *args],
            cwd=tmp_path, check=True, capture_output=True, timeout=120,
        )

    git("init", "--quiet")
    (tmp_path / "source.txt").write_text("before")
    (tmp_path / ".env").write_text("synthetic-before")
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "hidden.txt").write_text("synthetic-before")
    git("add", ".")
    git("commit", "--quiet", "-m", "fixture")
    (tmp_path / "source.txt").write_text("after")
    (tmp_path / ".env").write_text("synthetic-never-display")
    (tmp_path / "secrets" / "hidden.txt").write_text("synthetic-never-display")
    tools = WorkspaceTools(tmp_path, "builder")
    diff = tools.git_diff()
    assert "+after" in diff and "synthetic-never-display" not in diff
    (tmp_path / "source.txt").write_text("x" * 40_000)
    with pytest.raises(ToolDenied, match="demasiado grande"):
        tools.git_diff()
