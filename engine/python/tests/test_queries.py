import asyncio
import json
import subprocess
import unicodedata

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from factory_api import chat_runtime, queries
from factory_api.console_worker import execute
from factory_core.providers import ProviderConfig, invoke_api
from factory_core.tools import ToolDenied
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions, snapshot
from test_console_jobs import console, wait_job
from test_chat_runtime import chat

pytestmark = pytest.mark.usefixtures("no_external_network")


def body(action="ask", **args):
    return dict(project="demo", action=action,
                args=(dict(pregunta="Que falta en el proyecto?") if action == "ask"
                      else dict(plantilla="informe-fase", nota="fase F1")) | args)


def payload(console, request):
    response = console.post("/api/console/preview", json=request)
    assert response.status_code == 200, response.text
    selected = console.app.state.registry.project("demo")
    return dict(home=str(selected.home), vault=str(selected.vault), engine=str(console.app.state.engine),
                project="demo", version="test", action=request["action"], args=request["args"],
                reviewedVersion=response.json()["version"], confirmed=True)


@pytest.mark.parametrize("action", ["ask", "gendoc"])
def test_preview_is_readonly_and_confirmation_binds_query_and_config(store, console, chat, action):
    request = body(action)
    result = payload(console, request)
    preview = console.post("/api/console/preview", json=request).json()
    assert preview["providers"]["assistant"]["model"] == "fake"
    assert "solo lee" in preview["effects"]
    assert ("No guarda conversaciones" if action == "ask" else "sin guardarlo") in preview["effects"]
    for confirmation in (None, False, 1, "true"):
        response = console.post("/api/console/start", json=request | dict(
            reviewedVersion=result["reviewedVersion"], confirmar=confirmation))
        assert response.status_code == 400
    changed = body(action, **({"pregunta": "Different query"} if action == "ask" else {"nota": "different phase"}))
    assert console.post("/api/console/start", json=changed | dict(
        reviewedVersion=result["reviewedVersion"], confirmar=True)).status_code == 409
    (store.home / "factory.psd1").write_text("@{ProjectName='demo';Model='different'}")
    assert console.post("/api/console/start", json=request | dict(
        reviewedVersion=result["reviewedVersion"], confirmar=True)).status_code == 409
    assert not console.app.state.console.jobs
    assert not (store.home / ".factory" / "budget.json").exists()
    assert not (store.home / ".factory" / "chat").exists()


@pytest.mark.parametrize("question,valid", [
    ("x" * 600, True), ("\U0001f600" * 300, True), ("x" * 601, False),
    ("\U0001f600" * 301, False), ("", False), (" ", False), (1, False), ("\ud800", False), ("x\0", False),
])
def test_question_exact_utf16_limits_and_invalid_inputs(console, chat, question, valid):
    response = console.post("/api/console/preview", content=json.dumps(body(pregunta=question), ensure_ascii=True),
                            headers={"content-type": "application/json"})
    assert response.status_code == (200 if valid else 400), response.text


@pytest.mark.parametrize("args,valid", [
    (dict(nota="x" * 300), True), (dict(nota="\U0001f600" * 150), True),
    (dict(nota="x" * 301), False), (dict(nota="\U0001f600" * 151), False),
    (dict(plantilla="../outside"), False), (dict(plantilla=[]), False),
    (dict(nota=None), False), (dict(nota="\ud800"), False), (dict(command="arbitrary"), False),
])
def test_draft_templates_and_indication_are_bounded(console, chat, args, valid):
    response = console.post("/api/console/preview", content=json.dumps(body("gendoc", **args), ensure_ascii=True),
                            headers={"content-type": "application/json"})
    assert response.status_code == (200 if valid else 400), response.text


@pytest.mark.parametrize("action", ["ask", "gendoc"])
def test_real_sdk_tool_call_is_readonly_and_only_stdout_is_returned(store, console, chat, monkeypatch, capsys, action):
    request = payload(console, body(action))
    before = snapshot(store)
    calls = []
    def model(messages, info):
        calls.append(messages)
        assert {tool.name for tool in info.function_tools} == {"read_file", "list_files", "search_files"}
        if len(calls) == 1:
            return ModelResponse(parts=[ToolCallPart("read_file", {"path": "00_STATUS_CLIENTE.md"})])
        assert "# Project" in str(messages[-1])
        return ModelResponse(parts=[TextPart("# Draft\nEvidence in 00_STATUS_CLIENTE.md")])
    class Native:
        def invoke(self, tools, text, invocation):
            assert "CONTEXTO" in text
            assert "Pregunta:" in text if action == "ask" else "Encargo:" in text
            with pytest.raises(ToolDenied):
                tools.write_file("wiki/not-applied.md", "do not write")
            return asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                                          tools, text, invocation, model=FunctionModel(model)))
    def factory(config, role, registry, *, enabled):
        assert enabled is True and role == "chat"
        assert config.Providers["chat"] == "claude"
        assert config.Models["chat"] == "fake"
        return Native()
    monkeypatch.setattr(chat_runtime, "load_router", factory)
    execute(request)
    assert capsys.readouterr().out == "# Draft\nEvidence in 00_STATUS_CLIENTE.md\n"
    assert snapshot(store) == before
    assert not (store.home / ".factory" / "chat").exists()
    assert not (store.vault / "documentos-ia").exists()
    usage = (store.home / ".factory" / "usage.jsonl").read_text()
    assert usage.count('"agent":"chat"') == 2
    assert (store.home / ".factory" / "budget.json").exists()


def test_worker_rechecks_review_after_waiting_for_global_lock(store, console, chat, monkeypatch):
    request = payload(console, body())
    original = queries.Core.operation
    from contextlib import contextmanager
    @contextmanager
    def changed(service):
        with original(service):
            (store.home / "factory.psd1").write_text("@{ProjectName='demo';Model='changed'}")
            yield
    monkeypatch.setattr(queries.Core, "operation", changed)
    monkeypatch.setattr(chat_runtime, "load_router", lambda *args, **kwargs: pytest.fail("No provider after stale review"))
    with pytest.raises(ValueError, match="cambio desde"):
        execute(request)
    assert not (store.home / ".factory" / "budget.json").exists()


@pytest.mark.parametrize("action", ["ask", "gendoc"])
def test_real_worker_without_auth_stops_before_budget_or_network(store, console, chat, action):
    (store.home / "factory.psd1").write_text("@{ProjectName='demo';Provider='openai-api';Model='fake'}")
    request = body(action)
    version = payload(console, request)["reviewedVersion"]
    response = console.post("/api/console/start", json=request | dict(reviewedVersion=version, confirmar=True))
    assert response.status_code == 202, response.text
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "error" and result["exit"] == 2
    assert "auth" in "\n".join(result["lineas"])
    assert not (store.home / ".factory" / "budget.json").exists()
    assert not (store.home / ".factory" / "chat").exists()


def test_template_catalogue_preserves_existing_node_choices_and_instructions():
    script = "import {DOC_TEMPLATES} from './engine/dashboard/console.js';console.log(JSON.stringify(DOC_TEMPLATES))"
    raw = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True,
                         timeout=30, check=True, encoding="utf-8").stdout
    reference = json.loads(raw)
    def normalized(text):
        return "".join(char for char in unicodedata.normalize("NFD", text) if not unicodedata.combining(char))
    assert list(reference) == list(queries.DOCUMENTS)
    for key, (label, instruction) in queries.DOCUMENTS.items():
        assert normalized(reference[key]["label"]) == label
        assert normalized(reference[key]["pide"]) == instruction
