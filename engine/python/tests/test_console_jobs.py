import json
import shutil
import subprocess
import sys
import time

import pytest

from factory_api.console_jobs import ConsoleJobs, MAX_OUTPUT
from factory_core.context import context_pack
from factory_core.models import Configuration
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions


@pytest.fixture
def console(actions):
    actions.app.state.engine.mkdir(exist_ok=True)
    yield actions


def wait_job(console, identifier):
    service = console.app.state.console
    assert service.jobs[identifier].done.wait(30), "Native job did not finish"
    response = console.get("/api/console/job", params=dict(id=identifier))
    assert response.status_code == 200
    return response.json()


def start(console, action="status", **extra):
    return console.post("/api/console/start", json=dict(project="demo", action=action, args={}) | extra)


def test_native_http_status_is_a_real_python_worker_without_agents_or_git(store, console):
    response = console.get("/api/console/actions", params=dict(project="demo"))
    assert response.status_code == 200
    assert {action["id"] for action in response.json()["acciones"]} == {"status", "context", "prompt", "tests", "run", "ask", "gendoc", "vault-prompt", "import-issues"}
    assert all(not action["cuesta"] for action in response.json()["acciones"] if action["id"] in ("status", "context", "prompt", "tests"))
    assert next(action for action in response.json()["acciones"] if action["id"] == "run")["cuesta"]
    response = start(console)
    assert response.status_code == 202
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "ok" and result["exit"] == 0
    assert json.loads("".join(result["lineas"])) == dict(none=True)
    assert console.get("/api/console/actions").json()["actual"] is None
    assert not (store.home / ".factory" / "usage.jsonl").read_text().count('"agent": "assistant"')
    assert not (store.home / ".factory" / "budget.json").exists()
    assert "INICIO status" in (store.home / ".factory" / "console.log").read_text(encoding="utf-8")


def test_python_console_actions_match_legacy_ui_contract_except_remote_publish(store, console):
    module = (ROOT / "engine" / "dashboard" / "console.js").as_uri()
    script = f"""
        const {{listActions}} = await import({json.dumps(module)});
        console.log(JSON.stringify(listActions({json.dumps(str(store.home))})));
    """
    completed = subprocess.run(
        ["node", "-e", "(async()=>{" + script + "})().catch(error=>{console.error(error);process.exitCode=1;});"],
        capture_output=True, timeout=30)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    legacy = {action["id"]: action for action in json.loads(completed.stdout)}
    response = console.get("/api/console/actions", params=dict(project="demo"))
    assert response.status_code == 200, response.text
    native = {action["id"]: action for action in response.json()["acciones"]}

    assert set(legacy) - set(native) == {"publicar"}
    assert set(native) == set(legacy) - {"publicar"}
    mismatches = []
    for identifier, action in native.items():
        old = legacy[identifier]
        for key in ("label", "cuesta", "publica"):
            if action.get(key) != old.get(key):
                mismatches.append((identifier, key, action.get(key), old.get(key)))
        if len(action["campos"]) != len(old["campos"]):
            mismatches.append((identifier, "campos", len(action["campos"]), len(old["campos"])))
            continue
        for field, old_field in zip(action["campos"], old["campos"], strict=True):
            for key in ("name", "tipo", "etiqueta", "defecto", "min", "max", "opciones",
                        "etiquetas", "dinamica"):
                if field.get(key) != old_field.get(key):
                    mismatches.append((identifier, field.get("name"), key,
                                       field.get(key), old_field.get(key)))
            for key in ("requerido", "opcional"):
                if field.get(key, False) != old_field.get(key, False):
                    mismatches.append((identifier, field.get("name"), key,
                                       field.get(key, False), old_field.get(key, False)))
    assert not mismatches, json.dumps(mismatches, ensure_ascii=False)


def test_native_prompt_and_project_context_need_no_target_repository(store, console):
    directory = console.app.state.engine / "prompts"
    directory.mkdir()
    shutil.copy2(ROOT / "engine" / "prompts" / "builder.md", directory / "builder.md")
    store.new("prompts/builder.override.md", "Project adjustment")
    response = start(console, "prompt", **dict(args=dict(agent="builder")))
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "ok"
    assert result["lineas"][0].startswith("version=") and "hash=" in result["lineas"][0]
    assert "Project adjustment" in result["lineas"]
    store.new("03_Arquitectura_y_Codigo/CONVENCIONES.md", "Conventions")
    store.new("wiki/glosario.md", "Glossary")
    response = start(console, "context")
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "ok" and "Conventions" in result["lineas"] and "Glossary" in result["lineas"]


def test_preview_is_native_and_stale_configuration_is_not_executed(store, console):
    body = dict(project="demo", action="status", args={})
    preview = console.post("/api/console/preview", json=body)
    assert preview.status_code == 200
    reviewed = preview.json()
    assert reviewed["providers"] == {} and len(reviewed["version"]) == 64
    assert reviewed["config"]["autoPR"] is False
    (store.home / "factory.psd1").write_text("@{ProjectName='demo';MaxRounds=4}")
    response = start(console, reviewedVersion=reviewed["version"])
    assert response.status_code == 409
    assert not console.app.state.console.jobs
    (store.home / "factory.psd1").write_text("@{ProjectName='demo';Provider='claude';Model='fake'}")
    prompt_dir = console.app.state.engine / "prompts"
    prompt_dir.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "engine" / "prompts" / "chat.md", prompt_dir / "chat.md")
    chat = dict(project="demo", action="chat", args=dict(conv="preview1", mensaje="no escribir"))
    chat_preview = console.post("/api/console/preview", json=chat)
    assert chat_preview.status_code == 200, chat_preview.text
    assert not (store.home / ".factory" / "chat" / "preview1.jsonl").exists()


@pytest.mark.parametrize("body", [
    dict(action="vault-prompt"), dict(action="unknown"), dict(action="status", cmd="powershell"),
    dict(action="status", args=["bad"]), dict(action="status", args=dict(command="arbitrary")),
    dict(action="prompt", args=dict(agent="../secret")), dict(action={}),
])
def test_unavailable_actions_and_command_injection_never_spawn(store, console, body):
    response = console.post("/api/console/start", json=dict(project="demo", **body))
    assert response.status_code == 400
    assert not console.app.state.console.jobs


def test_console_start_and_stop_require_local_auth_token(console):
    headers = {"x-factory-token": ""}
    body = dict(project="demo", action="status", args={})
    assert console.post("/api/console/start", json=body, headers=headers).status_code == 403
    assert console.post("/api/console/stop", json={}, headers=headers).status_code == 403
    assert not console.app.state.console.jobs


def test_worker_failures_are_explicit_and_never_report_success_or_raw_state_secrets(store, console):
    state = store.home / ".factory" / "state.json"
    state.write_text(json.dumps(dict(secret="sentinel_private_state")))
    result = wait_job(console, start(console).json()["id"])
    assert result["status"] == "error" and result["exit"] == 1
    assert "sentinel_private_state" not in "\n".join(result["lineas"])


def fake_worker(monkeypatch, script):
    original = subprocess.Popen
    def launch(command, **options):
        if command == [sys.executable, "-m", "factory_api.console_worker"]:
            command = [sys.executable, "-u", "-c", script]
        return original(command, **options)
    monkeypatch.setattr("factory_api.console_jobs.subprocess.Popen", launch)


def test_successful_worker_streams_incremental_output_and_logs(store, console, monkeypatch):
    fake_worker(monkeypatch, "import sys;sys.stdin.buffer.read();print('hola');print('adios')")
    identifier = start(console).json()["id"]
    result = wait_job(console, identifier)
    assert result["status"] == "ok" and result["exit"] == 0
    assert result["lineas"] == ["hola", "adios"]
    page = console.get("/api/console/job", params=dict(id=identifier, desde=1)).json()
    assert page["lineas"] == ["adios"] and page["total"] == 2
    log = (store.home / ".factory" / "console.log").read_text(encoding="utf-8")
    assert "INICIO status" in log and "FIN status" in log


def test_one_active_worker_streams_and_cancels_only_its_owned_process(store, console, monkeypatch):
    fake_worker(monkeypatch, "import sys,time;sys.stdin.buffer.read();print('streaming',flush=True);time.sleep(30)")
    identifier = start(console).json()["id"]
    service = console.app.state.console
    deadline = time.monotonic() + 15
    while not service.poll(identifier)["lineas"] and time.monotonic() < deadline:
        time.sleep(0.02)
    assert service.poll(identifier)["lineas"] == ["streaming"]
    assert start(console).status_code == 409
    assert console.get("/api/console/actions").json()["actual"]["id"] == identifier
    assert console.post("/api/console/stop", json={}).json() == dict(parado=True, id=identifier)
    result = wait_job(console, identifier)
    assert result["status"] == "parado" and service.jobs[identifier].process.poll() is not None
    assert console.post("/api/console/stop", json={}).json() == dict(parado=False)
    monkeypatch.undo()
    next_job = start(console)
    assert next_job.status_code == 202
    assert wait_job(console, next_job.json()["id"])["status"] == "ok"
    assert console.get("/api/console/job", params=dict(id="missing")).status_code == 404


def test_output_pages_are_bounded_by_lines_and_utf16_units(store, console, monkeypatch):
    script = ("import sys;sys.stdin.buffer.read();sys.stdout.reconfigure(encoding='utf-8');"
              "print('x\\n'*2100,end='');print('\\U0001f600'*300)")
    fake_worker(monkeypatch, script)
    identifier = start(console).json()["id"]
    result = wait_job(console, identifier)
    assert result["status"] == "ok" and result["total"] == 2101 and result["desde"] == 101
    assert len(result["lineas"]) == 2000 and len(result["lineas"][-1].encode("utf-16-le")) == 1000
    tail = console.get("/api/console/job", params=dict(id=identifier, desde="2100")).json()
    assert len(tail["lineas"]) == 1
    assert console.get("/api/console/job", params=dict(id=identifier, desde="-1")).status_code == 400
    assert console.get("/api/console/job", params=dict(id="missing")).status_code == 404


@pytest.mark.parametrize("size,expected", [(MAX_OUTPUT, "ok"), (MAX_OUTPUT + 1, "error")])
def test_exact_output_byte_limit_is_enforced(store, console, monkeypatch, size, expected):
    fake_worker(monkeypatch, f"import sys;sys.stdin.buffer.read();sys.stdout.buffer.write(b'x'*{size})")
    result = wait_job(console, start(console).json()["id"])
    assert result["status"] == expected


def test_timeout_and_shutdown_reap_the_worker(store, console, monkeypatch):
    fake_worker(monkeypatch, "import sys,time;sys.stdin.buffer.read();time.sleep(30)")
    service = console.app.state.console
    service.timeout = 0.1
    identifier = start(console).json()["id"]
    result = wait_job(console, identifier)
    assert result["status"] == "error" and service.jobs[identifier].timed_out
    service.timeout = 60
    identifier = start(console).json()["id"]
    service.close()
    assert service.poll(identifier)["status"] == "parado"
    assert service.jobs[identifier].process.poll() is not None
    assert start(console).status_code == 503


def test_context_shared_with_pipeline_preserves_limits_exclusions_and_normalized_newlines(store):
    store.new("03_Arquitectura_y_Codigo/CONVENCIONES.md", "\ufeffConventions\r\nNext\r\n")
    store.new("03_Arquitectura_y_Codigo/DEC-00-template.md", "Must not include template")
    store.new("03_Arquitectura_y_Codigo/DEC-01-excluded.md", "Must not include excluded")
    store.new("03_Arquitectura_y_Codigo/DEC-02-large.md", "x" * 1500)
    value = context_pack(store.vault, Configuration(MaxContextChars=1000, ContextExclude=["DEC-01-excluded"]))
    assert "Conventions\nNext\n" in value and "\ufeff" not in value and "\r" not in value
    assert "Must not include" not in value and value.endswith("[contexto recortado]")
    assert len(value) == 1000 + len("\n[contexto recortado]")


def test_context_pack_is_deterministic_ordered_and_excludes_templates(store):
    store.new("03_Arquitectura_y_Codigo/CONVENCIONES.md", "Conventions")
    store.new("02_Requisitos_y_Consultoria/PRINCIPIOS.md", "Principles")
    store.new("wiki/glosario.md", "Glossary")
    store.new("03_Arquitectura_y_Codigo/DEC-00-template.md", "Template")
    store.new("03_Arquitectura_y_Codigo/DEC-01-excluded.md", "Excluded")
    store.new("03_Arquitectura_y_Codigo/DEC-02-decision.md", "Decision")
    config = Configuration(ContextExclude=["DEC-01-excluded"])

    first = context_pack(store.vault, config)
    second = context_pack(store.vault, config)
    assert first == second
    assert first.index("CONVENCIONES") < first.index("PRINCIPIOS") < first.index("DEC-02")
    assert all(value not in first for value in ("Template", "Excluded"))
    assert "Decision" in first


def test_oversized_context_fails_explicitly_instead_of_reading_unbounded_files(store):
    path = store.vault / "03_Arquitectura_y_Codigo" / "CONVENCIONES.md"
    path.write_bytes(b"x" * 1_600_001)
    with pytest.raises(ValueError, match="demasiado grande"):
        context_pack(store.vault, Configuration())


def test_worker_launch_failure_is_logged_and_never_admitted_as_a_running_job(store, console, monkeypatch):
    def failed(*args, **kwargs):
        raise OSError("Synthetic launch failure")
    monkeypatch.setattr("factory_api.console_jobs.subprocess.Popen", failed)
    assert start(console).status_code == 503
    assert not console.app.state.console.jobs and console.app.state.console.current() is None
    assert "error de lanzamiento" in (store.home / ".factory" / "console.log").read_text(encoding="utf-8")
