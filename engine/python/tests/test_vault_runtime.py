import asyncio
import json
import shutil

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from factory_api import vault_runtime
from factory_api.console_worker import execute
from factory_core.mutations import MARKER
from factory_core.providers import ProviderConfig, invoke_api
from factory_core.tools import ToolDenied
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions, snapshot
from test_console_jobs import console, wait_job

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def vault_request(store, console):
    engine = console.app.state.engine
    (engine / "prompts").mkdir()
    shutil.copy2(ROOT / "engine/prompts/vault_prompt.md", engine / "prompts/vault_prompt.md")
    (store.home / ".factory/state.json").unlink(missing_ok=True)
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';Provider='claude';Models=@{vault_prompt='fake'};MaxCallsPerTask=3}")
    store.new("prompts/update.md", "Actualiza la nota de ejemplo con evidencia.")
    store.new("prompts/builder.override.md", "No es un prompt ejecutable.")
    (store.vault / "prompts" / "raro nombre.md").write_text("Nombre no permitido.")
    (store.vault / "prompts" / "notas.txt").write_text("Extension no permitida.")
    store.new("wiki/temas/example.md", "# Before")
    return dict(project="demo", action="vault-prompt", args=dict(prompt="update.md", nota="F1"))


def payload(console, request):
    response = console.post("/api/console/preview", json=request)
    assert response.status_code == 200, response.text
    selected = console.app.state.registry.project("demo")
    return dict(project="demo", home=str(selected.home), vault=str(selected.vault),
                engine=str(console.app.state.engine), version="test", confirmed=True,
                action=request["action"], args=request["args"], reviewedVersion=response.json()["version"])


def answer(monkeypatch, response):
    monkeypatch.setattr(vault_runtime, "invoke", lambda *args: response)


def change(path="wiki/temas/example.md", text="# After"):
    return f"<<<CAMBIO {path}>>>\n{text}\n<<<FIN>>>"


def test_catalog_review_confirmation_and_exact_prompt_binding(store, console, vault_request):
    request = vault_request
    before = snapshot(store)
    result = payload(console, request)
    assert console.post("/api/console/preview", json=request).json()["providers"]["vault_prompt"]["model"] == "fake"
    catalog = console.get("/api/console/actions", params=dict(project="demo")).json()
    action = next(item for item in catalog["acciones"] if item["id"] == "vault-prompt")
    assert action["campos"][0]["opciones"] == ["update.md"]
    for confirm in (None, False, 1, "true"):
        assert console.post("/api/console/start", json=request | dict(
            reviewedVersion=result["reviewedVersion"], confirmar=confirm)).status_code == 400
    prompt = store.vault / "prompts/update.md"
    prompt.write_text("changed prompt")
    assert console.post("/api/console/start", json=request | dict(
        reviewedVersion=result["reviewedVersion"], confirmar=True)).status_code == 409
    prompt.write_text(before["prompts/update.md"].decode())
    assert snapshot(store) == before
    assert not (store.home / ".factory/budget.json").exists()


def test_fake_sdk_readonly_tools_account_requests_and_apply_only_validated_batch(
    store, console, vault_request, monkeypatch, capsys
):
    request = vault_request
    body = payload(console, request)
    original_usage = (store.home / ".factory/usage.jsonl").read_bytes()
    def factory(config, role, registry, *, enabled):
        assert role == "vault_prompt" and enabled
        assert config.Provider == "claude" and config.Models["vault_prompt"] == "fake"
        class Fake:
            def invoke(self, tools, prompt, invocation):
                assert "Actualiza la nota" in prompt and "F1" in prompt
                assert tools.role == "vault_prompt"
                assert tools.root != store.vault and not tools.root.is_relative_to(store.home)
                assert not (tools.root / "prompts/update.md").exists()
                assert not (tools.root / "03_Arquitectura_y_Codigo/tasks").exists()
                assert {fn.__name__ for fn in tools.functions()} == {"read_file", "list_files", "search_files"}
                with pytest.raises(ToolDenied):
                    tools.write_file("wiki/temas/example.md", "not allowed")
                def model(messages, info):
                    if len(messages) == 1:
                        return ModelResponse(parts=[ToolCallPart("read_file", {"path": "wiki/temas/example.md"})])
                    return ModelResponse(parts=[TextPart(change() + "\n" + change("wiki/temas/new.md", "# New"))])
                return asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"), tools,
                                              prompt, invocation, model=FunctionModel(model)))
        return Fake()
    monkeypatch.setattr(vault_runtime, "load_router", factory)
    execute(body)
    assert store.read("wiki/temas/example.md")["markdown"] == "# After"
    assert store.read("wiki/temas/new.md")["markdown"] == "# New"
    assert any(path.read_text() == "# Before" for path in (store.home / ".factory/md-backups").glob("*.md"))
    assert vault_runtime.load(store.home).complete
    assert not (console.app.state.engine / MARKER).exists()
    usage = [json.loads(line) for line in (store.home / ".factory/usage.jsonl").read_text().splitlines()]
    assert (store.home / ".factory/usage.jsonl").read_bytes().startswith(original_usage)
    assert len([row for row in usage if row["agent"] == "vault_prompt"]) == 2
    assert "Documentos aplicados:" in capsys.readouterr().out


@pytest.mark.parametrize("response", [
    change("../outside.md"), change("AGENTS.md"), change("prompts/update.md"),
    change("03_Arquitectura_y_Codigo/tasks/pending/T-001.md"), change("raw/source.md"),
    change(".env.md"), change("wiki/temas/secrets.md"), change("inputs_cliente/original.md"),
    change() + "\n" + change(), change(text=""), "<<<CAMBIO incomplete",
    "\n".join(change(f"wiki/new-{n}.md") for n in range(6)),
], ids=["traversal", "instructions", "prompt", "task", "raw", "env", "secret", "input",
        "duplicate", "empty", "partial", "six-documents"])
def test_invalid_batch_never_partially_applies(store, console, vault_request, monkeypatch, response):
    request = vault_request
    body = payload(console, request)
    before = snapshot(store)
    answer(monkeypatch, response)
    with pytest.raises(ValueError):
        execute(body)
    assert snapshot(store) == before
    assert vault_runtime.load(store.home) is None


def test_document_changed_while_provider_runs_is_not_overwritten(store, console, vault_request, monkeypatch):
    request = vault_request
    body = payload(console, request)
    def external(*args):
        (store.vault / "wiki/temas/example.md").write_text("# External")
        return change()
    monkeypatch.setattr(vault_runtime, "invoke", external)
    with pytest.raises(ValueError, match="cambio"):
        execute(body)
    assert store.read("wiki/temas/example.md")["markdown"] == "# External"
    assert vault_runtime.load(store.home) is None


@pytest.mark.parametrize("point", ["first-document", "second-document", "completion"])
def test_interrupted_batch_recovers_without_second_provider_call_and_blocks_editor(
    store, console, vault_request, monkeypatch, point
):
    request = vault_request
    body = payload(console, request)
    calls = []
    def response(*args):
        calls.append(True)
        return change() + "\n" + change("wiki/temas/new.md", "# New")
    monkeypatch.setattr(vault_runtime, "invoke", response)
    original_atomic, original_exclusive, original_json = (
        vault_runtime.atomic_write, vault_runtime.exclusive_write, vault_runtime.write_json)
    def failed(*args, **kwargs):
        raise OSError("private path")
    if point == "first-document":
        monkeypatch.setattr(vault_runtime, "atomic_write", failed)
    elif point == "second-document":
        def selective(path, raw):
            if path.name == "new.md":
                raise OSError("private path")
            return original_exclusive(path, raw)
        monkeypatch.setattr(vault_runtime, "exclusive_write", selective)
    else:
        def completion(path, value):
            if value.get("complete"):
                raise OSError("private path")
            return original_json(path, value)
        monkeypatch.setattr(vault_runtime, "write_json", completion)
    with pytest.raises(ValueError, match="interrumpido"):
        execute(body)
    assert not vault_runtime.load(store.home).complete
    assert (console.app.state.engine / MARKER).exists()
    with pytest.raises(ValueError, match="pendiente"):
        store.new("wiki/user.md", "must wait")
    monkeypatch.setattr(vault_runtime, "atomic_write", original_atomic)
    monkeypatch.setattr(vault_runtime, "exclusive_write", original_exclusive)
    monkeypatch.setattr(vault_runtime, "write_json", original_json)
    execute(body)
    assert len(calls) == 1
    assert store.read("wiki/temas/example.md")["markdown"] == "# After"
    assert store.read("wiki/temas/new.md")["markdown"] == "# New"
    assert vault_runtime.load(store.home).complete and not (console.app.state.engine / MARKER).exists()


def test_active_task_is_checked_by_preview_and_worker_after_review(store, console, vault_request, monkeypatch):
    request = vault_request
    body = payload(console, request)
    state = store.home / ".factory/state.json"
    state.write_text(json.dumps(dict(id="T-001", task="T-001.md", status="en curso", nextStage="build")))
    assert console.post("/api/console/preview", json=request).status_code == 409
    def forbidden(*args):
        pytest.fail("No provider while active task exists")
    monkeypatch.setattr(vault_runtime, "invoke", forbidden)
    with pytest.raises(ValueError, match="tarea en curso"):
        execute(body)


def test_no_change_response_does_not_create_journal_or_document(store, console, vault_request, monkeypatch):
    request = vault_request
    body = payload(console, request)
    before = snapshot(store)
    answer(monkeypatch, "No hay evidencia suficiente para cambiar documentos.")
    execute(body)
    assert snapshot(store) == before and vault_runtime.load(store.home) is None


def test_real_worker_without_auth_stops_before_budget_or_journal(store, console, vault_request):
    (store.home / "factory.psd1").write_text("@{ProjectName='demo';Provider='openai-api';Model='fake'}")
    body = payload(console, vault_request)
    result = console.post("/api/console/start", json=vault_request | dict(
        reviewedVersion=body["reviewedVersion"], confirmar=True))
    assert result.status_code == 202, result.text
    job = wait_job(console, result.json()["id"])
    assert job["status"] == "error" and job["exit"] == 2
    assert "auth" in "\n".join(job["lineas"])
    assert not (store.home / ".factory/budget.json").exists()
    assert vault_runtime.load(store.home) is None


def test_recovery_preserves_conflicting_external_document_and_its_global_marker(
    store, console, vault_request, monkeypatch
):
    body = payload(console, vault_request)
    answer(monkeypatch, change() + "\n" + change("wiki/temas/new.md", "# New"))
    original = vault_runtime.atomic_write
    def failed(*args):
        raise OSError("interruption")
    monkeypatch.setattr(vault_runtime, "atomic_write", failed)
    with pytest.raises(ValueError):
        execute(body)
    (store.vault / "wiki/temas/example.md").write_text("# External")
    monkeypatch.setattr(vault_runtime, "atomic_write", original)
    def no_provider(*args):
        pytest.fail("Recovery must not invoke provider again")
    monkeypatch.setattr(vault_runtime, "invoke", no_provider)
    with pytest.raises(ValueError, match="externamente"):
        execute(body)
    assert store.read("wiki/temas/example.md")["markdown"] == "# External"
    assert not (store.vault / "wiki/temas/new.md").exists()
    assert not vault_runtime.load(store.home).complete
    assert (console.app.state.engine / MARKER).exists()


def test_provider_changes_to_staging_are_not_applied_without_validated_response(
    store, console, vault_request, monkeypatch
):
    body = payload(console, vault_request)
    roots = []
    class Fake:
        def invoke(self, tools, prompt, invocation):
            roots.append(tools.root)
            (tools.root / "wiki/temas/example.md").write_text("# Unauthorized direct edit")
            return "No propongo cambios."
    monkeypatch.setattr(vault_runtime, "load_router", lambda *args, **kwargs: Fake())
    execute(body)
    assert store.read("wiki/temas/example.md")["markdown"] == "# Before"
    assert not roots[0].exists()
    assert vault_runtime.load(store.home) is None
