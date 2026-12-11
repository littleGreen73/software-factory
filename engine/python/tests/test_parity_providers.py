"""Paridad de usage.tests.ps1, providers.tests.ps1, proveedores-store.test.js y usage.test.js.

CLI falsos (procesos Python reales) y registros sinteticos: no gasta cuota ni usa red.
"""
import json
import sys

import pytest

from factory_core.budget import BudgetLedger
from factory_core.models import Configuration
from factory_core.prompts import Prompt
from factory_core.provider_registry import load_router
from factory_core.providers import (
    Invocation, ProviderConfig, ProviderFailure, ProviderRouter, cli_arguments, invoke_cli,
)
from factory_core.results import parse_result
from factory_core.storage import write_json
from factory_core.tools import WorkspaceTools
from test_objects import store, client  # noqa: F401  (fixtures)
from test_parity_publication import make_pipeline
from test_project_settings import post
from test_provider_api import api, cipher, config  # noqa: F401  (fixtures)
from test_task_actions import actions  # noqa: F401  (fixture)

pytestmark = pytest.mark.usefixtures("no_external_network")

JSON_RESULT = {
    "type": "result", "subtype": "success", "is_error": False, "duration_ms": 4200,
    "duration_api_ms": 3100, "num_turns": 3, "result": "Revisado.\nVEREDICTO: OK\nRIESGO: bajo",
    "total_cost_usd": 0.0421, "usage": {"input_tokens": 5},
    "modelUsage": {"claude-opus-5-5": {"inputTokens": 1200, "outputTokens": 340,
                                       "cacheReadInputTokens": 9000, "cacheCreationInputTokens": 2500,
                                       "costUSD": 0.0421}},
}
STREAM = [
    {"type": "system", "subtype": "init", "cwd": "x"},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ok.js"}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "export const a = 1;"}]}},
    {"type": "system", "subtype": "task_summary", "detail": "Reading ok.js"},
    {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "rateLimitType": "seven_day",
                                                     "utilization": 0.42, "resetsAt": 1793559600}},
    {"type": "assistant", "message": {"content": [{"type": "text", "text": "Todo bien."}]}},
    {"duration_ms": 900, "duration_api_ms": 500, "num_turns": 2,
     "result": "Revisado.\nVEREDICTO: OK\nRIESGO: bajo", "total_cost_usd": 0.02, "is_error": False,
     "type": "result", "modelUsage": {"m": {"inputTokens": 7, "outputTokens": 3, "cacheReadInputTokens": 100,
                                             "cacheCreationInputTokens": 10, "costUSD": 0.02}}},
]


@pytest.fixture
def review(tmp_path):
    workspace = tmp_path / "workspace"
    (workspace / "src").mkdir(parents=True)
    (workspace / "src" / "ok.js").write_text("export const a = 1;")
    factory = tmp_path / ".factory"
    factory.mkdir()
    invocation = Invocation(BudgetLedger(factory), Configuration(), "T-9", "reviewer",
                            Prompt("Rules", "1.0.0", "a" * 64), "test", factory / "usage.jsonl")
    return WorkspaceTools(workspace, "reviewer"), invocation, factory


def fake_cli(monkeypatch, lines, record=None):
    """CLI falso: imprime las lineas dadas; opcionalmente anota sus argumentos reales."""
    script = "import sys\n" + "".join(f"print({line!r})\n" for line in lines)

    def arguments(config, prompt_file, output_file, role, test_cmd=""):
        real = cli_arguments(config.model_copy(update={"executable": sys.executable}),
                             prompt_file, output_file, role, test_cmd)
        if record is not None:
            record.append(real[1:])
        if config.kind == "codex":
            # codex writes the final message to -o; emulate that with the same text.
            final = "VEREDICTO: OK\nRIESGO: bajo"
            return [sys.executable, "-c", f"open({str(output_file)!r},'w').write({final!r})\n" + script]
        return [sys.executable, "-c", script]

    monkeypatch.setattr("factory_core.providers.cli_arguments", arguments)


def usage_rows(factory):
    path = factory / "usage.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if path.exists() else []


def live_events(factory):
    return [json.loads(line) for line in (factory / "live.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]


def run_review(tools, invocation, kind="claude", model="claude-opus-5-5"):
    router = ProviderRouter([ProviderConfig(kind=kind, model=model)], enabled=True)
    return router.invoke_validated(tools, "diff", invocation, lambda text: parse_result("reviewer", text))


# ---------------------------------------------------------------- usage.tests.ps1

def test_usage_stub_agents_do_not_record_usage(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    assert pipeline.run()["result"] == "merge"
    assert not (pipeline.project / ".factory" / "usage.jsonl").exists()


def test_usage_claude_json_result_records_tokens_cache_cost_and_turns(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, [json.dumps(JSON_RESULT)])
    result = run_review(tools, invocation)
    assert result.ok
    rows = usage_rows(factory)
    assert len(rows) == 1
    row = rows[0]
    assert row["agent"] == "reviewer" and row["task"] == "T-9" and row["retry"] is False
    assert row["measured"] is True
    assert (row["input"], row["output"], row["cacheRead"], row["cacheWrite"]) == (1200, 340, 9000, 2500)
    assert abs(row["costUSD"] - 0.0421) < 0.00001 and row["turns"] == 3
    assert row["model"]


def test_usage_plain_text_output_fails_closed_and_records_unmeasured_call(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, ["VEREDICTO: OK", "RIESGO: bajo"])
    with pytest.raises(ProviderFailure):
        run_review(tools, invocation)
    rows = usage_rows(factory)
    assert rows and all(row["measured"] is False for row in rows)
    assert len(rows) == 1


def test_usage_stream_json_records_usage_and_live_activity(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, [json.dumps(event) for event in STREAM])
    assert run_review(tools, invocation).ok
    rows = usage_rows(factory)
    assert len(rows) == 1 and rows[0]["measured"] is True and rows[0]["input"] == 7
    live = factory / "live.jsonl"
    assert live.is_file()
    events = live_events(factory)
    assert [event["kind"] for event in events].count("start") == 1
    assert [event["kind"] for event in events].count("end") == 1
    assert [event for event in events if event["kind"] == "tool"
            and event["name"] == "Read" and event["target"] == "src/ok.js"]
    assert len([event for event in events if event["kind"] == "detail"]) == 1
    assert len([event for event in events if event["kind"] == "text"]) == 1
    assert len([event for event in events if event["kind"] == "quota" and event["utilization"] == 0.42]) == 1
    assert "tool_result" not in live.read_text(encoding="utf-8")
    assert all(event["agent"] == "reviewer" and event["task"] == "T-9" for event in events)


# ---------------------------------------------------------------- providers.tests.ps1

CODEX_EVENTS = [
    '{"type":"item.completed","item":{"type":"command_execution","command":"npm test"}}',
    '{"type":"item.completed","item":{"type":"agent_message","text":"hecho"}}',
    '{"type":"turn.completed","usage":{"input_tokens":700,"cached_input_tokens":50,"output_tokens":120}}',
]


def test_providers_codex_usage_has_tokens_and_unknown_cost(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, CODEX_EVENTS)
    assert run_review(tools, invocation, "codex", "gpt-test").ok
    [row] = usage_rows(factory)
    assert (row["provider"], row["model"], row["input"], row["output"]) == ("codex", "gpt-test", 700, 120)
    assert row["usdKnown"] is False and row["costUSD"] is None


def test_providers_codex_live_activity_shows_provider_and_tools(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, CODEX_EVENTS)
    assert run_review(tools, invocation, "codex", "gpt-test").ok
    live = (factory / "live.jsonl").read_text(encoding="utf-8")
    assert '"provider":"codex"' in live and "npm test" in live


def test_providers_copilot_live_activity_shows_provider_and_tool(review, monkeypatch):
    tools, invocation, factory = review
    fake_cli(monkeypatch, [
        '{"type":"session.warning","data":{"message":"x"},"ephemeral":true}',
        '{"type":"tool.execution_start","data":{"toolName":"view","arguments":{"path":"src/ok.js"}}}',
        '{"type":"assistant.message","data":{"content":"VEREDICTO: OK\\nRIESGO: bajo","toolRequests":[]}}',
        '{"type":"result","exitCode":0,"usage":{"premiumRequests":2}}',
    ])
    assert run_review(tools, invocation, "copilot", "fake").ok
    live = (factory / "live.jsonl").read_text(encoding="utf-8")
    assert '"provider":"copilot"' in live and '"name":"view"' in live


def test_providers_copilot_never_receives_shell_or_raw_claude_permissions(tmp_path):
    for role in ("reviewer", "builder"):
        args = cli_arguments(ProviderConfig(kind="copilot", model="fake", executable="copilot"),
                             tmp_path / "prompt.txt", tmp_path / "out.txt", role)
        joined = " ".join(args)
        assert "--deny-tool shell" in joined and "--allow-tool shell" not in joined
        assert "Bash(" not in joined


def test_providers_assistant_roles_use_configured_provider_and_model(tmp_path, monkeypatch):
    config = Configuration(Provider="codex", Model="modelo-asistente")
    factory = tmp_path / ".factory"
    factory.mkdir()
    workspace = tmp_path / "vault"
    workspace.mkdir()
    sandboxes = []
    fake_cli(monkeypatch, CODEX_EVENTS, sandboxes)
    for role in ("chat", "chat", "chat", "vault_prompt"):  # chat, ask, gendoc and vault prompt
        router = load_router(config, role, enabled=True)
        invocation = Invocation(BudgetLedger(factory), config, "", role,
                                Prompt("Rules", "1.0.0", "a" * 64), "test", factory / "usage.jsonl")
        assert router.invoke(WorkspaceTools(workspace, role), "pregunta", invocation)
    rows = usage_rows(factory)
    assert len(rows) == 4
    assert all(row["provider"] == "codex" and row["model"] == "modelo-asistente" for row in rows)
    joined = [" ".join(args) for args in sandboxes]
    # Python vault prompts stay read-only for the agent; edits are applied as a validated batch.
    assert len(joined) == 4 and all("-s read-only" in args for args in joined)


# ---------------------------------------------------------------- proveedores-store.test.js

def test_provider_store_plaintext_migration_is_idempotent_and_malformed_is_preserved(store, api, cipher):
    path = api.app.state.engine / "providers.json"
    write_json(path, {"x1": dict(adaptador="codex", env={"OPENAI_API_KEY": "legacy-1234"})})
    assert config(api).json()["propios"][0]["env"][0]["protegida"] is False
    assert api.post("/api/proveedores/proteger", json={}).json() == dict(ok=True, proveedores=1)
    encrypted = path.read_bytes()
    assert b"legacy-1234" not in encrypted
    api.post("/api/proveedores/proteger", json={})
    assert path.read_bytes() == encrypted
    path.write_text("{bad")
    response = api.post("/api/proveedores/guardar", json=dict(nombre="x1", adaptador="codex", env=[]))
    assert response.status_code >= 400
    assert path.read_text() == "{bad"


def test_provider_limits_read_defaults_and_add_missing_keys(store, api):
    path = store.home / "factory.psd1"
    path.write_bytes(b"@{\r\n    MaxRounds  = 3   # vueltas\r\n    MaxCallsPerTask = 0\r\n}\r\n")
    limits = config(api).json()["limites"]
    assert limits == dict(MaxCallsPerTask=0, MaxCallsPerProject=0, MaxCostUSDPerTask=0,
                          MaxCostUSDPerProject=0, MaxRounds=3)
    saved = post(api, "limites", limites=dict(MaxCallsPerTask="12", MaxCostUSDPerTask="0.29", MaxRounds=4))
    assert saved.status_code == 200
    assert saved.json()["limites"]["MaxCostUSDPerTask"] == 0.29
    text = path.read_bytes().decode()
    assert "MaxRounds  = 4   # vueltas" in text and "MaxCostUSDPerTask" in text
