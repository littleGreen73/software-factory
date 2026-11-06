import asyncio
import base64
import json
import shutil
import time

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from factory_api import chat_runtime
from factory_api.chat_routes import parse_changes
from factory_api.chat_runtime import ChatRuntimeError, chat_configuration, describe
from factory_api.console_worker import execute
from factory_core.budget import BudgetLedger
from factory_core.configuration import load_configuration
from factory_core.providers import ProviderConfig, ProviderPaused, invoke_api
from factory_core.tools import ToolDenied
from factory_p0.dpapi import PROTECTION
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions, snapshot
from test_console_jobs import console, wait_job, fake_worker

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def chat(store, console):
    engine = console.app.state.engine
    (engine / "prompts").mkdir()
    shutil.copy2(ROOT / "engine" / "prompts" / "chat.md", engine / "prompts" / "chat.md")
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';Provider='claude';Models=@{assistant='fake'};MaxCallsPerTask=3}")
    return dict(project="demo", action="chat", args=dict(conv="native01", mensaje="Explain the project"))


def payload(console, body):
    response = console.post("/api/console/preview", json=body)
    assert response.status_code == 200, response.text
    selected = console.app.state.registry.project("demo")
    return dict(home=str(selected.home), vault=str(selected.vault), engine=str(console.app.state.engine),
                project="demo", version="test", action="chat", args=body["args"],
                reviewedVersion=response.json()["version"], confirmed=True)


def fake_router(monkeypatch, fn):
    class Fake:
        def invoke(self, tools, text, invocation):
            return fn(tools, text, invocation)
    def factory(config, role, registry, *, enabled):
        assert enabled is True and role == "chat"
        assert config.Providers["chat"] == "claude"
        assert config.Models["chat"] == "fake"
        return Fake()
    monkeypatch.setattr(chat_runtime, "load_router", factory)


def records(store):
    return [json.loads(line) for line in
            (store.home / ".factory" / "chat" / "native01.jsonl").read_text(encoding="utf-8-sig").splitlines()]


def test_preview_describes_effective_assistant_and_does_not_spend_or_append(store, console, chat):
    result = console.post("/api/console/preview", json=chat)
    assert result.status_code == 200, result.text
    value = result.json()
    assert value["providers"]["assistant"]["provider"] == "claude"
    assert value["providers"]["assistant"]["model"] == "fake"
    assert "Envia contexto" in value["effects"] and len(value["version"]) == 64
    assert not (store.home / ".factory" / "chat").exists()
    assert not (store.home / ".factory" / "budget.json").exists()
    assert "chat" not in {item["id"] for item in console.get("/api/console/actions").json()["acciones"]}


@pytest.mark.parametrize("confirmation", [None, False, 1, "true"])
def test_charged_start_requires_actual_confirmation_and_review(store, console, chat, confirmation):
    version = payload(console, chat)["reviewedVersion"]
    response = console.post("/api/console/start", json=chat | dict(reviewedVersion=version, confirmar=confirmation))
    assert response.status_code == 400
    assert not console.app.state.console.jobs
    assert not (store.home / ".factory" / "chat").exists()


def test_review_binds_message_and_all_configuration_sources(store, console, chat):
    original = payload(console, chat)["reviewedVersion"]
    changed = chat | dict(args=dict(conv="native01", mensaje="Different action"))
    assert console.post("/api/console/start",
                        json=changed | dict(reviewedVersion=original, confirmar=True)).status_code == 409
    for path, data in [
        (console.app.state.engine / "providers.json", "{}"),
        (console.app.state.engine / "prompts" / "chat.md", "<!-- prompt-version: 1.0.1 -->\nNew rules"),
        (store.vault / "prompts" / "chat.override.md", "Project adjustment"),
        (store.home / "factory.psd1", "@{Model='new';ProjectName='demo'}"),
    ]:
        current = payload(console, chat)["reviewedVersion"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        assert console.post("/api/console/start",
                            json=chat | dict(reviewedVersion=current, confirmar=True)).status_code == 409
    assert not console.app.state.console.jobs


@pytest.mark.parametrize("message,valid", [("x" * 2000, True), ("\u4e00" * 2000, True),
                                         ("\U0001f600" * 1000, True), ("x" * 2001, False),
                                         ("\U0001f600" * 1001, False), ("", False), (1, False),
                                         ("\ud800", False)])
def test_message_exact_utf16_boundary_and_invalid_unicode(console, chat, message, valid):
    body = chat | dict(args=dict(conv="native01", mensaje=message))
    response = console.post("/api/console/preview", content=json.dumps(body, ensure_ascii=True),
                            headers={"content-type": "application/json"})
    assert response.status_code == (200 if valid else 400), response.text


def test_invalid_chat_conversations_and_change_blocks_reject_or_parse(console, chat):
    invalid = [
        chat | dict(args=dict(conv="../outside", mensaje="valid")),
        chat | dict(args=dict(conv="native01", mensaje="   ")),
    ]
    for body in invalid:
        assert console.post("/api/console/preview", json=body).status_code == 400
    text = ("Done.\n<<<CAMBIO a.md>>>\nuno\ndos\n<<<FIN>>>\n"
            "<<<CAMBIO nueva/b.md>>>\n# B\n<<<FIN>>>")
    assert parse_changes(text) == [
        dict(ruta="a.md", markdown="uno\ndos"),
        dict(ruta="nueva/b.md", markdown="# B"),
    ]


def test_missing_assistant_model_fails_before_spawning(store, console, chat):
    (store.home / "factory.psd1").write_text("@{Models=@{builder='not-an-assistant-model'}}")
    response = console.post("/api/console/preview", json=chat)
    assert response.status_code == 409
    assert "modelo" in response.text
    assert not console.app.state.console.jobs


def test_native_chat_function_model_reads_vault_and_only_proposes_changes(store, console, chat, monkeypatch):
    body = payload(console, chat)
    before = snapshot(store)
    requests = []
    def model(messages, info):
        requests.append(messages)
        assert {tool.name for tool in info.function_tools} == {"read_file", "list_files", "search_files"}
        if len(requests) == 1:
            return ModelResponse(parts=[ToolCallPart("read_file", {"path": "00_STATUS_CLIENTE.md"})])
        assert "# Project" in str(messages[-1])
        return ModelResponse(parts=[TextPart("Explanation\n<<<CAMBIO wiki/new.md>>>\n# Proposed\n<<<FIN>>>")])
    class NativeRouter:
        def invoke(self, tools, text, invocation):
            return asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                                          tools, text, invocation, model=FunctionModel(model)))
    def factory(config, role, registry, *, enabled):
        assert enabled is True and role == "chat"
        assert config.Providers["chat"] == "claude"
        assert config.Models["chat"] == "fake"
        return NativeRouter()
    monkeypatch.setattr(chat_runtime, "load_router", factory)
    execute(body)
    saved = records(store)
    assert [row["rol"] for row in saved] == ["usuario", "asistente"]
    assert "<<<CAMBIO wiki/new.md>>>" in saved[1]["texto"]
    assert snapshot(store) == before
    budget = BudgetLedger(store.home / ".factory").read()
    assert budget.total.calls == 2 and budget.total.unknown == 2 and not budget.pending
    displayed = console.get("/api/chat", params=dict(project="demo", id="native01")).json()
    assert displayed["mensajes"][-1]["cambios"][0]["ruta"] == "wiki/new.md"


def test_native_project_quota_stops_tool_round_and_stays_exhausted_after_retry(store, console, chat, monkeypatch):
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';Provider='claude';Model='fake';MaxCallsPerProject=1}")
    calls = []
    def model(messages, info):
        calls.append(messages)
        return ModelResponse(parts=[ToolCallPart("read_file", {"path": "00_STATUS_CLIENTE.md"})])
    class NativeRouter:
        def invoke(self, tools, text, invocation):
            return asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                                          tools, text, invocation, model=FunctionModel(model)))
    monkeypatch.setattr(chat_runtime, "load_router", lambda *args, **kwargs: NativeRouter())
    for _ in range(2):
        with pytest.raises(ChatRuntimeError, match="presupuesto"):
            execute(payload(console, chat))
    assert len(calls) == 1
    assert [row["rol"] for row in records(store)] == ["usuario", "error", "usuario", "error"]
    budget = BudgetLedger(store.home / ".factory").read()
    assert budget.total.calls == budget.total.unknown == 1 and not budget.tasks


def test_native_ui_can_assign_custom_assistant_with_explicit_model(store, console, chat):
    response = console.post("/api/proveedores/guardar",
                            json=dict(nombre="localchat", adaptador="ollama", modelo="fake", env=[]))
    assert response.status_code == 200, response.text
    response = console.post("/api/proveedores/asignar",
                            json=dict(project="demo", porRol=dict(builder="claude", assistant="localchat"), respaldo=[]))
    assert response.status_code == 200, response.text
    preview = console.post("/api/console/preview", json=chat).json()
    assert preview["providers"]["assistant"]["provider"] == "localchat"
    assert preview["providers"]["assistant"]["adapter"] == "ollama"
    cfg = console.get("/api/proveedores/config", params=dict(project="demo")).json()
    assert "assistant" in cfg["rolesAsignables"] and cfg["porRol"]["assistant"] == "localchat"


def test_cancellation_keeps_unknown_reservation_without_fabricated_reply(store, console, chat, monkeypatch):
    script = """
import json,sys,time
from pathlib import Path
from factory_core.budget import BudgetLedger
from factory_core.models import Configuration
data=json.load(sys.stdin)
directory=Path(data['home'])/'.factory'
path=directory/'chat'/'native01.jsonl'
path.parent.mkdir()
path.write_text('{"rol":"usuario","texto":"interrupted"}\\n')
BudgetLedger(directory).reserve(Configuration(), '')
print('reserved',flush=True)
time.sleep(60)
"""
    fake_worker(monkeypatch, script)
    version = payload(console, chat)["reviewedVersion"]
    response = console.post("/api/console/start", json=chat | dict(reviewedVersion=version, confirmar=True))
    assert response.status_code == 202, response.text
    identifier = response.json()["id"]
    service = console.app.state.console
    deadline = time.monotonic() + 30
    while not service.poll(identifier)["lineas"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert service.poll(identifier)["lineas"] == ["reserved"]
    assert console.post("/api/console/stop", json={}).json()["parado"] is True
    assert wait_job(console, identifier)["status"] == "parado"
    budget = BudgetLedger(store.home / ".factory").read()
    assert budget.total.calls == budget.total.unknown == 1 and len(budget.pending) == 1
    assert [row["rol"] for row in records(store)] == ["usuario"]


def test_only_last_twelve_messages_are_bounded_and_unterminated_valid_source_is_preserved(
    store, console, chat, monkeypatch,
):
    path = store.home / ".factory" / "chat" / "native01.jsonl"
    path.parent.mkdir()
    original = b"\xef\xbb\xbf" + "\n".join(
        json.dumps(dict(rol="usuario" if i % 2 == 0 else "asistente",
                        texto=f"sentinel-{i:02} " + "x" * 5000)) for i in range(20)
    ).encode()
    path.write_bytes(original)
    calls = []
    def answer(tools, text, invocation):
        calls.append(text)
        assert "sentinel-07" not in text and "sentinel-08" in text and "sentinel-19" in text
        assert "x" * 3001 not in text
        assert text.endswith(chat["args"]["mensaje"])
        with pytest.raises(ToolDenied):
            tools.write_file("wiki/forbidden.md", "not allowed")
        with pytest.raises(ValueError):
            tools.read_file("../factory.psd1")
        return "Reply"
    fake_router(monkeypatch, answer)
    execute(payload(console, chat))
    assert path.read_bytes().startswith(original + b"\n")
    assert len(records(store)) == 22
    partial = path.read_bytes() + b'{"rol":"asistente","texto":'
    path.write_bytes(partial)
    with pytest.raises(ValueError):
        execute(payload(console, chat))
    assert path.read_bytes() == partial and len(calls) == 1


@pytest.mark.parametrize("suffix", ['{"rol":"usuario"', '{"rol":"usuario","texto":42}\n', 'not json\n'])
def test_partial_or_corrupt_history_is_preserved_and_provider_not_called(store, console, chat, monkeypatch, suffix):
    path = store.home / ".factory" / "chat" / "native01.jsonl"
    path.parent.mkdir()
    path.write_text(suffix)
    fake_router(monkeypatch, lambda *args: pytest.fail("No provider call permitted"))
    with pytest.raises(ValueError):
        execute(payload(console, chat))
    assert path.read_text() == suffix
    assert not (store.home / ".factory" / "budget.json").exists()


def test_worker_rechecks_configuration_and_confirmation(store, console, chat, monkeypatch):
    body = payload(console, chat)
    fake_router(monkeypatch, lambda *args: pytest.fail("No provider call permitted"))
    with pytest.raises(ChatRuntimeError, match="confirmacion"):
        execute(body | dict(confirmed=False))
    (console.app.state.engine / "prompts" / "chat.md").write_text(
        "<!-- prompt-version: 1.0.1 -->\nChanged")
    with pytest.raises(ChatRuntimeError, match="cambio"):
        execute(body)
    assert not (store.home / ".factory" / "chat").exists()


def test_missing_review_and_unknown_arguments_do_not_start(console, chat):
    assert console.post("/api/console/start", json=chat | dict(confirmar=True)).status_code == 400
    unknown = chat | dict(args=chat["args"] | dict(command="not permitted"))
    assert console.post("/api/console/preview", json=unknown).status_code == 400
    assert not console.app.state.console.jobs


def test_pending_document_apply_blocks_sender_without_changing_history(store, console, chat, monkeypatch):
    from factory_api.chat_apply import ApplyJournal
    path = store.home / ".factory" / "chat-apply.json"
    journal = ApplyJournal(id="native01", msg=1, i=0, expected="", ruta="wiki/new.md",
                           markdown="# New", source_size=0, source_hash="a" * 64, event="event")
    path.write_text(journal.model_dump_json())
    fake_router(monkeypatch, lambda *args: pytest.fail("No provider call permitted"))
    with pytest.raises(ChatRuntimeError, match="Recupera primero"):
        execute(payload(console, chat))
    assert path.read_text() == journal.model_dump_json()
    assert not (store.home / ".factory" / "chat").exists()


def test_empty_provider_reply_records_failure_without_success(store, console, chat, monkeypatch):
    fake_router(monkeypatch, lambda *args: "")
    with pytest.raises(ChatRuntimeError, match="respuesta de chat valida"):
        execute(payload(console, chat))
    assert [row["rol"] for row in records(store)] == ["usuario", "error"]


@pytest.mark.parametrize("filename", ["state.lock", "global-run.lock"])
def test_linked_operation_locks_fail_before_provider_or_history(store, console, chat, monkeypatch, filename):
    body = payload(console, chat)
    original = chat_runtime.linked
    monkeypatch.setattr(chat_runtime, "linked", lambda path: path.name == filename or original(path))
    fake_router(monkeypatch, lambda *args: pytest.fail("No provider call permitted"))
    with pytest.raises(ChatRuntimeError, match="bloqueos de chat"):
        execute(body)
    assert not (store.home / ".factory" / "chat").exists()


def test_fallback_models_in_preview_match_p2_router_without_decrypting_secrets(store, console, chat):
    engine = console.app.state.engine
    (engine / "providers.json").write_text(json.dumps({
        "backup": dict(adaptador="ollama", modelo="local-explicit", env={}),
    }))
    config = load_configuration(store.home / "factory.psd1").model_copy(update={
        "ProviderFallback": ["backup", "claude", "backup"],
        "ProviderModels": {"claude": "provider-explicit"},
    })
    shown = describe(config, engine)
    router = chat_runtime.load_router(chat_configuration(config), "chat", engine / "providers.json", enabled=False)
    assert [(item["adapter"], item["model"]) for item in shown] == [
        (provider.kind, provider.model) for provider in router.providers]
    assert [item["model"] for item in shown] == ["provider-explicit", "local-explicit"]
    secret = "synthetic-private-value"
    protected = dict(protection=PROTECTION, data=base64.b64encode(secret.encode()).decode(), hint="alue")
    (engine / "providers.json").write_text(json.dumps({
        "backup": dict(adaptador="ollama", modelo="local-explicit", env={"API_KEY": protected}),
    }))
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';Provider='backup';Model='local-explicit'}")
    preview = console.post("/api/console/preview", json=chat)
    assert preview.status_code == 200, preview.text
    assert secret not in preview.text
    version = preview.json()["version"]
    (engine / "providers.json").write_text(json.dumps({
        "backup": dict(adaptador="ollama", modelo="changed", env={}),
    }))
    assert console.post("/api/console/start", json=chat | dict(
        reviewedVersion=version, confirmar=True)).status_code == 409


def test_budget_pause_is_persisted_without_fake_success(store, console, chat, monkeypatch):
    def answer(tools, text, invocation):
        first = invocation.reserve()
        invocation.ledger.complete(first, 0)
        raise ProviderPaused("presupuesto", "private-provider-diagnostic")
    fake_router(monkeypatch, answer)
    with pytest.raises(ChatRuntimeError, match="presupuesto"):
        execute(payload(console, chat))
    saved = records(store)
    assert [row["rol"] for row in saved] == ["usuario", "error"]
    assert "private-provider-diagnostic" not in saved[1]["texto"]
    assert BudgetLedger(store.home / ".factory").read().total.calls == 1


def test_external_history_write_during_response_is_never_overwritten(store, console, chat, monkeypatch):
    path = store.home / ".factory" / "chat" / "native01.jsonl"
    def answer(*args):
        path.write_text('{"rol":"usuario","texto":"external change"}\n')
        return "Do not append this"
    fake_router(monkeypatch, answer)
    with pytest.raises(ChatRuntimeError, match="historial cambio"):
        execute(payload(console, chat))
    assert records(store) == [dict(rol="usuario", texto="external change")]


def test_real_worker_without_credentials_fails_safely_after_explicit_review(store, console, chat):
    # Unknown credentials are rejected by P2 before an API client/network request.
    (store.home / "factory.psd1").write_text("@{Provider='openai-api';Model='fake';ProjectName='demo'}")
    version = payload(console, chat)["reviewedVersion"]
    response = console.post("/api/console/start", json=chat | dict(reviewedVersion=version, confirmar=True))
    assert response.status_code == 202, response.text
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "error"
    assert result["action"] == "chat"
    assert not (store.home / ".factory" / "budget.json").exists()
    assert chat["args"]["mensaje"] not in (store.home / ".factory" / "console.log").read_text(encoding="utf-8")
