import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from factory_core.budget import BudgetLedger
from factory_core.models import Configuration
from factory_core.prompts import Prompt, load_prompt
from factory_core.results import parse_result
from factory_core.providers import (
    Invocation, ProviderConfig, ProviderFailure, ProviderPaused, ProviderRouter,
    cli_arguments, invoke_api, invoke_cli, issue, make_model, parse_cli,
)
from factory_core.tools import ToolDenied, WorkspaceTools
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def setup(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "source.txt").write_text("visible")
    tools = WorkspaceTools(workspace, "builder")
    invocation = Invocation(BudgetLedger(tmp_path / "ledger"), Configuration(),
                            "T-1", "builder", Prompt("Rules", "1.0.0", "a" * 64),
                            "test", tmp_path / "usage.jsonl")
    return tools, invocation


def test_pydanticai_tool_rounds_reserve_individually(setup):
    tools, invocation = setup
    calls = []
    def fake(messages, info):
        calls.append(messages)
        if len(calls) == 1:
            assert {tool.name for tool in info.function_tools} == {
                "read_file", "list_files", "search_files", "write_file", "git_status", "git_diff",
            }
            return ModelResponse(parts=[ToolCallPart("read_file", {"path": "source.txt"})])
        assert "visible" in str(messages[-1])
        return ModelResponse(parts=[TextPart("RESULTADO: LISTO")])
    output = asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                                   tools, "data", invocation, model=FunctionModel(fake)))
    assert output == "RESULTADO: LISTO"
    budget = invocation.ledger.read()
    assert budget.total.calls == 2 and budget.total.unknown == 2 and not budget.pending
    usage = [json.loads(line) for line in invocation.usage_file.read_text().splitlines()]
    assert len(usage) == 2 and all(row["costUSD"] is None for row in usage)


def test_tool_round_quota_does_not_make_second_request(setup):
    tools, invocation = setup
    invocation.config = Configuration(MaxCallsPerTask=1)
    count = 0
    def fake(messages, info):
        nonlocal count
        count += 1
        return ModelResponse(parts=[ToolCallPart("read_file", {"path": "source.txt"})])
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                              tools, "data", invocation, model=FunctionModel(fake)))
    assert caught.value.reason == "presupuesto" and count == 1
    assert invocation.ledger.read().total.calls == 1


def test_timeout_leaves_conservative_cost_and_telemetry(setup):
    tools, invocation = setup
    async def fake(messages, info):
        await asyncio.sleep(10)
        return ModelResponse(parts=[TextPart("late")])
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="ollama", model="fake", timeout=1),
                              tools, "data", invocation, model=FunctionModel(fake)))
    assert caught.value.reason == "timeout"
    assert invocation.ledger.read().total.unknown == 1
    assert json.loads(invocation.usage_file.read_text())["timedOut"] is True


@pytest.mark.parametrize("expire", [True, False])
def test_sdk_channel_teardown_is_timeout_only_after_owned_deadline(setup, monkeypatch, expire):
    from anyio import ClosedResourceError

    tools, invocation = setup
    class ClosingAgent:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def run(self, *args, **kwargs):
            if expire:
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    raise ClosedResourceError from None
            raise ClosedResourceError

    monkeypatch.setattr("pydantic_ai.Agent", ClosingAgent)
    with pytest.raises(ProviderPaused if expire else ClosedResourceError) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="ollama", model="fake", timeout=1),
                              tools, "synthetic", invocation,
                              model=FunctionModel(lambda *args: ModelResponse(parts=[TextPart("unused")]))))
    if expire:
        assert caught.value.reason == "timeout"
    assert invocation.ledger.read().total.calls == 0


def test_agent_timeout_bounds_all_tool_rounds_not_each_request_only(setup):
    tools, invocation = setup
    calls = 0
    async def fake(messages, info):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1 if calls == 1 else 2.95)
        if calls == 1:
            return ModelResponse(parts=[ToolCallPart("read_file", {"path": "source.txt"})])
        return ModelResponse(parts=[TextPart("too late overall")])
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="ollama", model="fake", timeout=3),
                              tools, "synthetic", invocation, model=FunctionModel(fake)))
    assert caught.value.reason == "timeout" and calls == 2
    rows = [json.loads(line) for line in invocation.usage_file.read_text().splitlines()]
    assert [row["timedOut"] for row in rows] == [False, True]
    assert invocation.ledger.read().total.calls == 2


def test_network_execution_opt_in_and_role_consistency(setup):
    tools, invocation = setup
    router = ProviderRouter([ProviderConfig(kind="ollama", model="fake")])
    with pytest.raises(ProviderPaused) as caught:
        router.invoke(tools, "do not call", invocation)
    assert caught.value.reason == "consentimiento"
    assert invocation.ledger.read().total.calls == 0
    with pytest.raises(ValueError):
        ProviderRouter(router.providers, enabled=True).invoke(
            WorkspaceTools(tools.root, "reviewer"), "mismatch", invocation)


def test_fallback_only_quota_or_auth_and_each_attempt_accounted(setup, monkeypatch):
    tools, invocation = setup
    seen = []
    def fake(config, tools, text, inv):
        reservation = inv.reserve()
        import time
        inv.complete(reservation, config, time.monotonic())
        seen.append(config.kind)
        if config.kind == "claude":
            raise ProviderPaused("cuota", "synthetic")
        return "OK"
    monkeypatch.setattr("factory_core.providers.invoke_cli", fake)
    router = ProviderRouter([ProviderConfig(kind=kind, model="fake") for kind in ("claude", "codex")],
                            enabled=True)
    assert router.invoke(tools, "data", invocation) == "OK"
    assert seen == ["claude", "codex"] and invocation.ledger.read().total.calls == 2
    def timeout(*args):
        raise ProviderPaused("timeout", "synthetic")
    monkeypatch.setattr("factory_core.providers.invoke_cli", timeout)
    with pytest.raises(ProviderPaused):
        router.invoke(tools, "data", invocation)


def test_fallback_stops_when_shared_budget_is_exhausted(setup, monkeypatch):
    tools, invocation = setup
    invocation.config = Configuration(MaxCallsPerProject=1)
    seen = []

    def fake(config, tools, text, inv):
        reservation = inv.reserve()
        import time
        inv.complete(reservation, config, time.monotonic())
        seen.append(config.kind)
        if config.kind == "claude":
            raise ProviderPaused("cuota", "synthetic")
        return "unexpected"

    monkeypatch.setattr("factory_core.providers.invoke_cli", fake)
    router = ProviderRouter(
        [ProviderConfig(kind=kind, model="fake") for kind in ("claude", "codex")],
        enabled=True,
    )
    with pytest.raises(ProviderPaused) as caught:
        router.invoke(tools, "data", invocation)

    assert caught.value.reason == "presupuesto"
    assert seen == ["claude"]
    assert invocation.ledger.read().total.calls == 1


@pytest.mark.parametrize("kinds", [("claude",), ("claude", "codex")])
def test_quota_pauses_without_fallback_and_after_entire_chain(setup, monkeypatch, kinds):
    tools, invocation = setup
    seen = []

    def exhausted(config, workspace, text, inv):
        reservation = inv.reserve()
        import time
        inv.complete(reservation, config, time.monotonic())
        seen.append(config.kind)
        raise ProviderPaused("cuota", "synthetic quota")

    monkeypatch.setattr("factory_core.providers.invoke_cli", exhausted)
    router = ProviderRouter([ProviderConfig(kind=kind, model="fake") for kind in kinds], enabled=True)
    with pytest.raises(ProviderPaused) as caught:
        router.invoke(tools, "data", invocation)

    assert caught.value.reason == "cuota"
    assert seen == list(kinds)


def test_invalid_marker_retry_is_counted_and_recorded(setup, monkeypatch):
    tools, invocation = setup
    count = 0
    def fake(config, workspace, text, inv):
        nonlocal count
        import time
        reservation = inv.reserve()
        inv.complete(reservation, config, time.monotonic())
        count += 1
        return "missing" if count == 1 else "FICHEROS: a.py\nRESULTADO: LISTO"
    monkeypatch.setattr("factory_core.providers.invoke_cli", fake)
    router = ProviderRouter([ProviderConfig(kind="claude", model="fake")], enabled=True)
    result = router.invoke_validated(tools, "data", invocation, lambda text: parse_result("builder", text))
    assert result.ready and result.files == ["a.py"]
    assert invocation.ledger.read().total.calls == 2
    rows = [json.loads(row) for row in invocation.usage_file.read_text().splitlines()]
    assert [row["retry"] for row in rows] == [False, True]
    with pytest.raises(ProviderFailure):
        router.invoke_validated(tools, "data", invocation, lambda text: parse_result("reviewer", text))
    assert invocation.ledger.read().total.calls == 4


def test_reviewer_contract_retries_malformed_output_then_parses_result(setup, monkeypatch):
    tools, invocation = setup
    answers = iter(("Todo parece bien.", "VEREDICTO: OK\nRIESGO: bajo"))
    calls = []

    def fake(config, workspace, text, inv):
        calls.append(text)
        return next(answers)

    monkeypatch.setattr("factory_core.providers.invoke_cli", fake)
    router = ProviderRouter([ProviderConfig(kind="claude", model="fake")], enabled=True)
    result = router.invoke_validated(
        tools, "review", invocation, lambda text: parse_result("reviewer", text)
    )
    assert result.ok and result.risk == "bajo"
    assert len(calls) == 2


@pytest.mark.parametrize("role", ["reviewer", "verifier", "chat", "triaje",
                                "documentation", "release_manager", "knowledge_curator", "vault_prompt"])
def test_read_only_roles_never_receive_write_git_or_shell(setup, role):
    tools, _ = setup
    reader = WorkspaceTools(tools.root, role)
    assert {function.__name__ for function in reader.functions()} == {
        "read_file", "list_files", "search_files",
    }
    with pytest.raises(ToolDenied):
        reader.write_file("file", "bad")
    with pytest.raises(ToolDenied):
        reader.git_diff()


def test_agent_tools_never_read_git_metadata_or_offer_staging(setup):
    tools, _ = setup
    names = {function.__name__ for function in tools.functions()}
    assert "git_add" not in names and "run_tests" not in names
    with pytest.raises(ToolDenied):
        tools.read_file(".git/config")
    with pytest.raises(ToolDenied):
        tools.write_file(".git/config", "never")


@pytest.mark.parametrize("path", ["../outside", r"C:\outside", ".env", ".git/config",
                                "providers.json", ".factory/state.json", "x/private.pem",
                                "x/../.env", "secret.key", "credentials.json", "wiki/secrets.md", "credentials.md"])
def test_sensitive_and_external_paths_denied(setup, path):
    tools, _ = setup
    with pytest.raises((ToolDenied, ValueError)):
        tools.write_file(path, "never")


def test_spec_writer_only_writes_design_specs(setup):
    tools, _ = setup
    writer = WorkspaceTools(tools.root, "spec_writer")
    with pytest.raises(ToolDenied):
        writer.write_file("src/evil.py", "x")
    writer.write_file("02_Requisitos_y_Consultoria/specs/SPEC-1-x.md", "safe")
    assert writer.read_file("02_Requisitos_y_Consultoria/specs/SPEC-1-x.md") == "safe"


def test_list_search_exclude_credentials_and_binary(setup):
    tools, _ = setup
    (tools.root / ".env").write_text("secret")
    (tools.root / "binary").write_bytes(b"\xff")
    assert ".env" not in tools.list_files()
    assert tools.search_files("visible") == "source.txt:1:visible"
    assert "secret" not in tools.search_files("secret")


@pytest.mark.parametrize("kind,event,expected", [
    ("claude", {"type": "result", "result": "ok", "is_error": False, "total_cost_usd": 0.1},
     ("ok", 0.1, 0, 0, None)),
    ("copilot", None, ("ok", None, 0, 0, None)),
    ("codex", {"type": "turn.completed", "usage": {"input_tokens": 2, "output_tokens": 3}},
     ("ok", None, 2, 3, None)),
])
def test_cli_structured_usage_not_fabricated(kind, event, expected):
    raw = json.dumps(event) if event else (
        '{"type":"assistant.message","data":{"content":"ok"}}\n'
        '{"type":"result","exitCode":0}'
    )
    assert parse_cli(kind, raw, "ok" if kind == "codex" else None) == expected


def test_copilot_premium_usage_and_custom_alias_are_recorded_from_fake_cli(setup, monkeypatch):
    tools, invocation = setup
    script = (
        "import json; "
        "print(json.dumps({'type':'assistant.message','data':{'content':'Respuesta'}})); "
        "print(json.dumps({'type':'result','exitCode':0,'usage':{'premiumRequests':2}}))"
    )
    monkeypatch.setattr(
        "factory_core.providers.cli_arguments",
        lambda *args: [sys.executable, "-c", script],
    )
    config = ProviderConfig(kind="copilot", model="fake")

    assert invoke_cli(config, tools, "synthetic prompt", invocation) == "Respuesta"
    row = json.loads(invocation.usage_file.read_text(encoding="utf-8").strip())
    assert row["provider"] == "copilot" and row["model"] == "fake"
    assert row["premiumRequests"] == 2 and row["measured"] is True
    assert row["usdKnown"] is False and row["costUSD"] is None


def test_codex_usage_records_tokens_with_unknown_cost(setup, monkeypatch):
    tools, invocation = setup
    script = (
        "import json; "
        "print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Review'}})); "
        "print(json.dumps({'type':'turn.completed','usage':{'input_tokens':2,'output_tokens':3}}))"
    )
    monkeypatch.setattr("factory_core.providers.cli_arguments",
                        lambda *args: [sys.executable, "-c", script])
    config = ProviderConfig(kind="codex", model="gpt-test")

    assert invoke_cli(config, tools, "synthetic prompt", invocation) == "Review"
    row = json.loads(invocation.usage_file.read_text(encoding="utf-8").strip())
    assert (row["provider"], row["model"], row["input"], row["output"]) == (
        "codex", "gpt-test", 2, 3,
    )
    assert row["measured"] is True
    assert row["usdKnown"] is False and row["costUSD"] is None


def test_codex_review_contract_uses_fake_cli_and_validates_final_message(setup, monkeypatch):
    tools, invocation = setup
    reviewer_tools = WorkspaceTools(tools.root, "reviewer")
    invocation.role = "reviewer"
    script = (
        "import json; "
        "print(json.dumps({'type':'item.completed','item':{'type':'agent_message',"
        "'text':'VEREDICTO: OK\\nRIESGO: bajo'}})); "
        "print(json.dumps({'type':'turn.completed','usage':{'input_tokens':2,'output_tokens':3}}))"
    )
    monkeypatch.setattr("factory_core.providers.cli_arguments",
                        lambda *args: [sys.executable, "-c", script])
    router = ProviderRouter([ProviderConfig(kind="codex", model="gpt-test")], enabled=True)

    result = router.invoke_validated(
        reviewer_tools, "Review", invocation, lambda text: parse_result("reviewer", text),
    )

    assert result.ok is True and result.risk == "bajo"
    usage = json.loads(invocation.usage_file.read_text(encoding="utf-8").strip())
    assert (usage["agent"], usage["task"], usage["retry"]) == ("reviewer", "T-1", False)


def test_custom_codex_alias_passes_dpapi_value_to_child_and_records_alias(setup, monkeypatch):
    tools, invocation = setup
    marker = tools.root / "child-key.txt"
    script = (
        "import json,os,sys; "
        "open(sys.argv[1],'w').write(os.environ['SYNTHETIC_API_KEY']); "
        "print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Review'}})); "
        "print(json.dumps({'type':'turn.completed','usage':{'input_tokens':2,'output_tokens':3}}))"
    )
    monkeypatch.setattr("factory_core.providers.unprotect", lambda value: "synthetic-child-key")
    monkeypatch.setattr("factory_core.providers.cli_arguments",
                        lambda *args: [sys.executable, "-c", script, str(marker)])
    monkeypatch.setenv("SYNTHETIC_API_KEY", "existing-parent-value")
    config = ProviderConfig(
        kind="codex", alias="miia", model="custom-model",
        environment={"SYNTHETIC_API_KEY": {"protection": "test", "data": "blob"}},
    )

    assert invoke_cli(config, tools, "synthetic prompt", invocation) == "Review"
    row = json.loads(invocation.usage_file.read_text(encoding="utf-8").strip())
    assert marker.read_text() == "synthetic-child-key"
    assert os.environ["SYNTHETIC_API_KEY"] == "existing-parent-value"
    assert row["provider"] == "miia" and row["model"] == "custom-model"
    assert (row["input"], row["output"]) == (2, 3)


def test_invalid_dpapi_blob_fails_before_invocation_or_usage(setup, monkeypatch):
    tools, invocation = setup
    from factory_p0.dpapi import ProtectionError

    def reject(_value):
        raise ProtectionError("Invalid credential blob; no provider was invoked")

    monkeypatch.setattr("factory_core.providers.unprotect", reject)
    monkeypatch.setattr(
        "factory_core.providers.cli_arguments",
        lambda *args: [sys.executable, "-c", "raise SystemExit('unexpected invocation')"],
    )
    monkeypatch.setattr(
        "factory_core.providers.subprocess.Popen",
        lambda *args, **kwargs: pytest.fail("Provider process must not start"),
    )
    config = ProviderConfig(
        kind="codex", model="fake",
        environment={"SYNTHETIC_API_KEY": {"protection": "test", "data": "invalid"}},
    )
    with pytest.raises(ProtectionError, match="no provider was invoked"):
        invoke_cli(config, tools, "synthetic prompt", invocation)
    assert invocation.ledger.read().total.calls == 0
    assert not invocation.usage_file.exists()


@pytest.mark.parametrize("raw,reason", [("usage limit reached", "cuota"), ("Not logged in", "auth")])
def test_unstructured_cli_issue_is_pause_not_success(raw, reason):
    with pytest.raises(ProviderPaused) as caught:
        parse_cli("claude", raw)
    assert caught.value.reason == reason


@pytest.mark.skipif(os.name != "nt", reason="shims npm de Windows")
@pytest.mark.parametrize("installed", [True, False])
def test_cli_resolves_npm_claude_shim_to_native_binary(tmp_path, monkeypatch, installed):
    shim = tmp_path / "claude.CMD"
    shim.write_text("@echo off", encoding="utf-8")
    native = tmp_path / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
    if installed:
        native.parent.mkdir(parents=True)
        native.write_bytes(b"")
    monkeypatch.setattr("factory_core.providers.shutil.which", lambda name: str(shim))
    config = ProviderConfig(kind="claude", model="m")
    if installed:
        assert cli_arguments(config, tmp_path / "prompt", tmp_path / "out", "builder")[0] == str(native)
    else:
        with pytest.raises(ProviderFailure, match="ejecutable nativo"):
            cli_arguments(config, tmp_path / "prompt", tmp_path / "out", "builder")


def test_cli_missing_final_is_not_success():
    with pytest.raises(ProviderFailure):
        parse_cli("codex", '{"type":"item.completed"}', "unverified")


@pytest.mark.parametrize("kind", ["claude", "codex", "copilot"])
@pytest.mark.parametrize("role", ["reviewer", "vault_prompt"])
def test_cli_policy_and_model_argument(kind, tmp_path, role):
    config = ProviderConfig(kind=kind, model="fake", executable="fake.exe")
    args = cli_arguments(config, tmp_path / "prompt", tmp_path / "out", role)
    assert "workspace-write" not in args and "Read,Glob,Grep,Write,Edit" not in args
    assert not any(arg == "--allow-all" for arg in args)
    if kind == "codex":
        assert args[1:4] == ["exec", "--json", "--skip-git-repo-check"]
        assert args[args.index("-m") + 1] == "fake"
        assert args[args.index("-s") + 1] == "read-only"
    elif kind == "copilot":
        assert args[args.index("-p") + 1] == f"Lee las instrucciones del fichero {tmp_path / 'prompt'}"
        assert args[args.index("--output-format") + 1] == "json"
        assert "--no-ask-user" in args
        assert args[args.index("--deny-tool") + 1] == "shell"
        assert args[args.index("--deny-tool", args.index("--deny-tool") + 1) + 1] == "web"
    else:
        assert args[args.index("--model") + 1] == "fake"
        assert args[args.index("--allowedTools") + 1] == "Read,Glob,Grep"


def test_cli_builder_runs_tests_but_never_commits(tmp_path):
    config = ProviderConfig(kind="claude", model="fake", executable="fake.exe")
    def rules(role, test_cmd, flag):
        args = cli_arguments(config, tmp_path / "prompt", tmp_path / "out", role, test_cmd)
        return args[args.index(flag) + 1].split(",")
    allowed = rules("builder", "node --test", "--allowedTools")
    assert [rule for rule in allowed if rule.startswith("Bash")] == [
        "Bash(git status:*)", "Bash(git diff:*)", "Bash(node --test:*)"]
    denied = rules("builder", "node --test", "--disallowedTools")
    assert "Bash(git commit:*)" in denied and "Bash(git push:*)" in denied and "Bash" not in denied
    assert "x" not in rules("builder", "node),x", "--allowedTools")
    assert not any("Bash(node" in rule for rule in rules("builder", "node),x", "--allowedTools"))
    for role in ("spec_writer", "reviewer"):
        assert "Bash" in rules(role, "node --test", "--disallowedTools")
        assert not any("Bash" in rule for rule in rules(role, "node --test", "--allowedTools"))


def test_cli_real_subprocess_and_timeout_use_fakes_only(setup, monkeypatch):
    tools, invocation = setup
    config = ProviderConfig(kind="claude", model="fake", timeout=120)
    monkeypatch.setattr("factory_core.providers.cli_arguments", lambda *args: [
        sys.executable, "-c",
        "import json; print(json.dumps({'type':'result','result':'done','total_cost_usd':0.0}))",
    ])
    assert invoke_cli(config, tools, "synthetic", invocation) == "done"
    assert invocation.ledger.read().total.costUSD == 0
    config.timeout = 1
    marker = tools.root / "timeout-completed"
    monkeypatch.setattr("factory_core.providers.cli_arguments", lambda *args: [
        sys.executable, "-c",
        f"import time; from pathlib import Path; time.sleep(20); Path({str(marker)!r}).write_text('late')",
    ])
    started = time.monotonic()
    with pytest.raises(ProviderPaused) as caught:
        invoke_cli(config, tools, "synthetic", invocation)
    elapsed = time.monotonic() - started
    assert caught.value.reason == "timeout"
    assert elapsed < 10 and not marker.exists()
    assert invocation.ledger.read().total.calls == 2


@pytest.mark.parametrize("endpoint", ["http://evil.example/v1", "https://key@host/v1",
                                    "https://host/v1?token=x", "file:///tmp/x"])
def test_invalid_endpoints_rejected(endpoint):
    with pytest.raises(ValidationError):
        ProviderConfig(kind="openai-api", model="fake", endpoint=endpoint)


def test_ollama_local_only_and_cloud_requires_dpapi():
    with pytest.raises(ValidationError):
        ProviderConfig(kind="ollama", model="fake", endpoint="https://cloud.example/v1")
    assert ProviderConfig(kind="ollama", model="fake").secret().get_secret_value() == "ollama-local"
    with pytest.raises(ProviderPaused):
        ProviderConfig(kind="openai-api", model="fake").secret()


@pytest.mark.parametrize("kind", ["openai-api", "deepseek-api", "anthropic-api", "gemini-api", "ollama"])
def test_sdk_models_construct_without_network_and_disable_hidden_retries(kind, monkeypatch):
    from pydantic import SecretStr
    monkeypatch.setattr(ProviderConfig, "secret", lambda self: SecretStr("fake-not-real"))
    model = make_model(ProviderConfig(kind=kind, model="fake"))
    assert model.model_name == "fake"


@pytest.mark.parametrize("kind", ["openai-api", "deepseek-api", "ollama"])
def test_openai_protocol_uses_mock_http_only(setup, kind):
    import httpx
    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    tools, invocation = setup
    requests = []
    def handle(request):
        requests.append(request)
        body = json.loads(request.content)
        assert body["model"] == "fake"
        assert {tool["function"]["name"] for tool in body["tools"]} == {
            function.__name__ for function in tools.functions()
        }
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 1, "model": "fake",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "done"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
        })
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            async with AsyncOpenAI(api_key="synthetic", base_url="https://fake.invalid/v1",
                                   http_client=http, max_retries=0) as client:
                model = OpenAIChatModel("fake", provider=OpenAIProvider(openai_client=client))
                return await invoke_api(ProviderConfig(kind=kind, model="fake"), tools,
                                        "synthetic", invocation, model=model)
    assert asyncio.run(run()) == "done"
    assert len(requests) == 1
    row = json.loads(invocation.usage_file.read_text())
    assert row["input"] == 2 and row["output"] == 3 and row["costUSD"] is None


def test_sdk_does_not_retry_rate_limit_unaccounted(setup):
    import httpx
    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    tools, invocation = setup
    calls = []
    def handle(request):
        calls.append(request)
        return httpx.Response(429, json={"error": {"message": "synthetic", "type": "rate_limit"}})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            async with AsyncOpenAI(api_key="synthetic", base_url="https://fake.invalid/v1",
                                   http_client=http, max_retries=0) as client:
                model = OpenAIChatModel("fake", provider=OpenAIProvider(openai_client=client))
                return await invoke_api(ProviderConfig(kind="openai-api", model="fake"), tools,
                                        "synthetic", invocation, model=model)
    with pytest.raises(ProviderPaused):
        asyncio.run(run())
    assert len(calls) == invocation.ledger.read().total.calls == 1


@pytest.mark.parametrize("kind", ["anthropic-api", "gemini-api"])
def test_anthropic_and_google_use_mock_http_only(setup, kind):
    import httpx
    tools, invocation = setup
    calls = []
    def handle(request):
        calls.append(request)
        if kind == "anthropic-api":
            payload = {
                "id": "test", "type": "message", "role": "assistant", "model": "fake",
                "content": [{"type": "text", "text": "done"}], "stop_reason": "end_turn",
                "usage": {"input_tokens": 2, "output_tokens": 3},
            }
        else:
            payload = {
                "candidates": [{"content": {"parts": [{"text": "done"}], "role": "model"},
                                "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 3, "totalTokenCount": 5},
            }
        return httpx.Response(200, json=payload)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            if kind == "anthropic-api":
                from anthropic import AsyncAnthropic
                from pydantic_ai.models.anthropic import AnthropicModel
                from pydantic_ai.providers.anthropic import AnthropicProvider
                client = AsyncAnthropic(api_key="synthetic", http_client=http, max_retries=0)
                model = AnthropicModel("fake", provider=AnthropicProvider(anthropic_client=client))
            else:
                from pydantic_ai.models.google import GoogleModel
                from pydantic_ai.providers.google import GoogleProvider
                model = GoogleModel("fake", provider=GoogleProvider(
                    api_key="synthetic", http_client=http, base_url="https://fake.invalid",
                ))
            return await invoke_api(ProviderConfig(kind=kind, model="fake"), tools,
                                    "synthetic", invocation, model=model)
    assert asyncio.run(run()) == "done"
    assert len(calls) == 1 and invocation.ledger.read().total.calls == 1
    usage = json.loads(invocation.usage_file.read_text())
    assert usage["input"] == 2 and usage["output"] == 3 and usage["costUSD"] is None


@pytest.mark.parametrize("status,expected", [(429, "cuota"), (401, "auth"), (403, "auth")])
def test_api_errors_are_sanitized_and_accounted(setup, status, expected):
    from pydantic_ai.exceptions import ModelHTTPError
    tools, invocation = setup
    def fake(messages, info):
        raise ModelHTTPError(status, "fake", body="synthetic-secret-never-show")
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"), tools,
                              "data", invocation, model=FunctionModel(fake)))
    assert caught.value.reason == expected and "secret" not in str(caught.value)
    assert invocation.ledger.read().total.calls == 1
    assert invocation.ledger.read().total.unknown == 1


def test_prompt_version_and_additive_override(tmp_path):
    vault = tmp_path / "vault"
    (vault / "prompts").mkdir(parents=True)
    prompt = load_prompt(ROOT / "engine", vault, "reviewer")
    assert "Seguridad (obligatorio)" in prompt.text
    (vault / "prompts" / "reviewer.override.md").write_text("extra")
    adjusted = load_prompt(ROOT / "engine", vault, "reviewer")
    assert prompt.version and prompt.hash != adjusted.hash
    assert prompt.text in adjusted.text and "extra" in adjusted.text
    assert "prompt-version:" not in adjusted.text
    for role in ("builder", "spec_writer", "verifier", "chat", "triaje",
                 "documentation", "release_manager", "knowledge_curator", "vault_prompt"):
        assert load_prompt(ROOT / "engine", vault, role).version


def test_core_prompt_templates_are_versioned_and_security_scoped():
    for role in ("spec_writer", "builder", "reviewer"):
        prompt = (ROOT / "engine" / "prompts" / f"{role}.md").read_text(encoding="utf-8")
        assert re.search(r"(?m)^<!--\s*prompt-version:\s*\d+\.\d+\.\d+\s*-->", prompt)
        assert "Seguridad (obligatorio)" in prompt


def test_typed_agent_contracts_are_legacy_compatible():
    assert parse_result("reviewer", "VEREDICTO: FALLOS\nRIESGO: alto").ok is False
    result = parse_result("verifier", "H1: REFUTADO | evidencia\nVERIFICACION: HECHA")
    assert result.findings == {"H1": "REFUTADO"}
    assert result.reasons == {"H1": "evidencia"}
    assert parse_result("spec_writer", "RESULTADO: BLOQUEADA").blocked is True
    for role, text in [("builder", "claimed done"), ("reviewer", "VEREDICTO: OK"),
                       ("verifier", "H1: REFUTADO"), ("spec_writer", "approved"),
                       ("builder", "RESULTADO: LISTO\nRESULTADO: BLOQUEADO"),
                       ("reviewer", "VEREDICTO: OK\nRIESGO: bajo\nRIESGO: alto")]:
        with pytest.raises(ValueError):
            parse_result(role, text)
