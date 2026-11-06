import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from factory_api import pipeline_runtime
from factory_api.pipeline_runtime import PipelineRuntimeError
from factory_core.configuration import load_configuration
from factory_core.providers import ProviderPaused
from factory_core.providers import ProviderFailure
from factory_core.integrity import RestoreFailure, Snapshot
from factory_api.markdown import MarkdownError
from factory_core.repository import Repository
from test_objects import store, client
from test_task_actions import actions
from test_console_jobs import console, fake_worker, wait_job
from test_pipeline import FakeRouter
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def runtime(store, console):
    engine = console.app.state.engine
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    specs = store.vault / "02_Requisitos_y_Consultoria" / "specs"
    (specs / "SPEC-001.md").rename(specs / "SPEC-001-design.md")
    target = store.home / "target"
    target.mkdir()
    subprocess.run(["git", "init", "-b", "main", "--quiet", str(target)],
                   capture_output=True, check=True, timeout=120)
    repo = Repository(target)
    repo.git("config", "user.name", "Factory Test")
    repo.git("config", "user.email", "fixture@invalid")
    (target / "source.txt").write_text("before")
    repo.git("add", ".")
    repo.git("-c", "commit.gpgsign=false", "commit", "-m", "fixture")
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';Provider='native-test';Model='fake';TestCmd='echo synthetic';AutoPR=$false}")
    (engine / "providers.json").write_text(json.dumps({
        "native-test": dict(adaptador="openai-api", modelo="fake", env={}),
    }))
    args = dict(max=1)
    config = load_configuration(store.home / "factory.psd1")
    return dict(project="demo", home=str(store.home), engine=str(engine), vault=str(store.vault),
                args=args, version="test", confirmed=True,
                reviewedVersion=pipeline_runtime.version(store.home, engine, store.vault, args, config),
                cancelFile=str(store.home / ".factory" / "console-cancel" / ("a" * 32)))


def output_panel(lines, status):
    module = (ROOT / "engine" / "dashboard" / "salida.js").as_uri()
    script = f"""
        import fs from 'node:fs';
        const {{parseRun,salidaHTML}}=await import({json.dumps(module)});
        const lines=JSON.parse(fs.readFileSync(0,'utf8'));
        console.log(JSON.stringify({{...parseRun(lines),
            html:salidaHTML('run',lines,{json.dumps(status)})}}));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               input=json.dumps(lines).encode("utf-8"), capture_output=True,
                               check=True, timeout=30)
    return json.loads(completed.stdout)


def test_native_empty_queue_output_is_human_readable_and_dashboard_compatible(
        store, console, runtime, monkeypatch, capsys):
    pending = store.vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    for task in pending.glob("*.md"):
        task.write_text(task.read_text(encoding="utf-8") + "\nen_espera: true\n", encoding="utf-8")
    (pending / "T-999-waiting.md").write_text(
        "id: T-999\nproyecto: demo\nen_espera: true\n", encoding="utf-8"
    )
    runtime["reviewedVersion"] = pipeline_runtime.version(
        store.home, console.app.state.engine, store.vault, runtime["args"],
        load_configuration(store.home / "factory.psd1"))
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: pytest.fail("No agent"))

    pipeline_runtime.execute(runtime)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Cola vacía."
    assert any("T-999" in line and "no se ejecutan hasta que se reanuden" in line for line in lines)
    parsed = output_panel(lines, "ok")
    assert parsed["avisos"] == lines
    assert "T-999" in parsed["html"] and '{"empty"' not in parsed["html"]


def test_native_runner_reviews_and_tests_but_preserves_high_risk_branch(store, console, runtime, monkeypatch, capsys):
    calls = []
    def respond(tools, text, invocation):
        calls.append(invocation.role)
        if invocation.role == "builder":
            tools.write_file("source.txt", "implemented")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        return "VEREDICTO: OK\nRIESGO: bajo"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    pipeline_runtime.execute(runtime)
    # T-001 declares high risk; its branch stays for review, never merged.
    assert calls == ["builder", "reviewer"]
    assert (store.home / "target" / "source.txt").read_text() == "before"
    assert (store.home / "work" / "T-001" / "source.txt").read_text() == "implemented"
    assert not (store.home / ".factory" / "state.json").exists()
    assert (store.vault / "03_Arquitectura_y_Codigo/tasks/done/T-001.md").exists()
    assert not (store.home / ".factory" / "budget.json").exists()
    parsed = output_panel(capsys.readouterr().out.splitlines(), "ok")
    assert len(parsed["tareas"]) == 1 and parsed["tareas"][0]["id"] == "T-001"
    assert [stage["etapa"] for stage in parsed["tareas"][0]["etapas"]] == ["build", "review", "gate", "finish"]
    assert parsed["tareas"][0]["cierre"] == dict(riesgo="alto", resultado="pr-pendiente")
    assert "Tests en verde" in parsed["html"] and "en marcha…" not in parsed["html"]
    assert '{"round"' not in parsed["html"] and parsed["avisos"] == []


def test_runner_rejects_missing_consent_or_stale_prompt_before_agent(store, console, runtime, monkeypatch):
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: pytest.fail("No agent"))
    with pytest.raises(PipelineRuntimeError, match="confirmacion"):
        pipeline_runtime.execute(runtime | dict(confirmed=False))
    (console.app.state.engine / "prompts" / "builder.md").write_text("<!-- prompt-version: 1.0.1 -->\nChanged")
    with pytest.raises(PipelineRuntimeError, match="configuracion cambio"):
        pipeline_runtime.execute(runtime)
    assert not (store.home / ".factory" / "state.json").exists()


def test_runner_cancel_before_selection_preserves_pending_task(store, console, runtime, monkeypatch):
    marker = Path(runtime["cancelFile"])
    marker.parent.mkdir()
    marker.write_text("stop")
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: pytest.fail("No agent"))
    with pytest.raises(ProviderPaused) as caught:
        pipeline_runtime.execute(runtime)
    assert caught.value.reason == "cancelado"
    assert not (store.home / ".factory" / "state.json").exists()


@pytest.mark.parametrize("maximum", [0, 6, True, "1", None])
def test_runner_maximum_never_coerces_invalid_values(maximum):
    with pytest.raises(ValueError):
        pipeline_runtime.arguments(dict(max=maximum))


def test_runner_cancel_channel_must_be_owned_uuid_path(store, console, runtime):
    with pytest.raises(PipelineRuntimeError, match="Canal"):
        pipeline_runtime.execute(runtime | dict(cancelFile=str(store.home / "external")))


@pytest.mark.parametrize("forbidden", [False, True])
def test_native_runner_stop_unwinds_integrity_guards_before_reporting_pause(
        store, console, runtime, monkeypatch, forbidden, capsys):
    marker = Path(runtime["cancelFile"])
    def respond(tools, text, call):
        if forbidden:
            (store.home / "target" / "source.txt").write_text("forbidden")
        else:
            tools.write_file("source.txt", "unfinished")
        marker.parent.mkdir(exist_ok=True)
        marker.write_text("stop")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    with pytest.raises(PipelineRuntimeError, match="pausada"):
        pipeline_runtime.execute(runtime)
    state = json.loads((store.home / ".factory" / "state.json").read_text())
    assert state["nextStage"] == ("block" if forbidden else "build") and state["status"] == "pausada"
    assert (store.home / "target" / "source.txt").read_text() == "before"
    assert not (store.vault / "03_Arquitectura_y_Codigo/tasks/done/T-001.md").exists()
    parsed = output_panel(capsys.readouterr().out.splitlines(), "error")
    assert parsed["tareas"][0]["pausa"]["motivo"] == "cancelado"
    assert "Pausada" in parsed["html"] and "en marcha…" not in parsed["html"]
    if forbidden:
        assert state["guardRisk"] == "alto"
    else:
        assert (store.home / "work" / "T-001" / "source.txt").read_text() == "unfinished"
        marker.unlink()
        def finish(tools, text, call):
            if call.role == "builder":
                tools.write_file("source.txt", "finished after resume")
                return "FICHEROS: source.txt\nRESULTADO: LISTO"
            return "VEREDICTO: OK\nRIESGO: bajo"
        monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(finish))
        pipeline_runtime.execute(runtime)
        assert not (store.home / ".factory" / "state.json").exists()
        assert (store.home / "work" / "T-001" / "source.txt").read_text() == "finished after resume"
        resumed = output_panel(capsys.readouterr().out.splitlines(), "ok")
        assert resumed["tareas"][0]["reanuda"] == "build"
        assert resumed["tareas"][0]["estadoPrevio"] == "pausada"
        assert "en marcha…" not in resumed["html"]


@pytest.mark.parametrize("maximum", [1, 2])
def test_native_runner_honors_maximum_instead_of_draining_queue(store, console, runtime, monkeypatch, maximum):
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-009.md"
    store.new(task, "titulo: Second\nproyecto: demo\norigen: TEC · F1\nspec: SPEC-001\n")
    calls = []
    def respond(tools, text, call):
        calls.append(call.role)
        if call.role == "builder":
            tools.write_file("source.txt", f"implementation {len(calls)}")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        return "VEREDICTO: OK\nRIESGO: bajo"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    runtime["args"] = dict(max=maximum)
    runtime["reviewedVersion"] = pipeline_runtime.version(
        store.home, console.app.state.engine, store.vault, runtime["args"],
        load_configuration(store.home / "factory.psd1"))
    pipeline_runtime.execute(runtime)
    assert calls == ["builder", "reviewer"] * maximum
    assert (store.vault / task).exists() == (maximum == 1)
    assert not (store.home / ".factory" / "state.json").exists()


def test_blocked_task_is_not_reported_as_successful_execution(store, console, runtime, monkeypatch):
    def respond(tools, text, call):
        (store.home / "target" / "source.txt").write_text("forbidden")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    with pytest.raises(PipelineRuntimeError, match="Tarea bloqueada"):
        pipeline_runtime.execute(runtime)
    assert (store.home / "target" / "source.txt").read_text() == "before"
    assert (store.vault / "03_Arquitectura_y_Codigo/tasks/blocked/T-001.md").exists()
    assert not (store.home / ".factory" / "state.json").exists()


def test_unexpected_stage_failure_preserves_checkpoint_and_blocks_automatic_resume(
        store, console, runtime, monkeypatch, capsys):
    def failed(*args):
        raise ProviderFailure("synthetic")
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(failed))
    with pytest.raises(ProviderFailure):
        pipeline_runtime.execute(runtime)
    parsed = output_panel(capsys.readouterr().out.splitlines(), "error")
    assert parsed["tareas"][0]["id"] == "T-001"
    assert "Ejecución detenida" in parsed["html"] and "en marcha…" not in parsed["html"]
    checkpoint = store.home / ".factory" / "pipeline-step.pending.json"
    original = checkpoint.read_bytes()
    assert json.loads(original) == dict(task="T-001", stage="build", recoveryRequired=True)
    with pytest.raises(MarkdownError, match="Etapa interrumpida"):
        pipeline_runtime.execute(runtime)
    assert console.post("/api/console/preview", json=dict(
        project="demo", action="run", args=dict(max=1))).status_code == 409
    assert checkpoint.read_bytes() == original


def test_failed_restoration_preserves_backup_location_and_requires_manual_recovery(
        store, console, runtime, monkeypatch):
    snapshots = []
    original_restore = Snapshot.restore
    def fail_restore(snapshot):
        snapshots.append(snapshot)
        raise RestoreFailure(f"Restauracion incompleta; conservar copia en {snapshot.backup}")
    def respond(tools, text, call):
        (store.home / "target" / "source.txt").write_text("forbidden")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    monkeypatch.setattr(Snapshot, "restore", fail_restore)
    try:
        with pytest.raises(RestoreFailure):
            pipeline_runtime.execute(runtime)
        checkpoint = store.home / ".factory" / "pipeline-step.pending.json"
        assert str(snapshots[0].backup) in json.loads(checkpoint.read_text())["detail"]
        assert snapshots[0].backup.is_dir()
        assert console.post("/api/console/preview", json=dict(
            project="demo", action="run", args=dict(max=1))).status_code == 409
    finally:
        for snapshot in snapshots:
            original_restore(snapshot)
            snapshot.close()


def reviewed(console):
    body = dict(project="demo", action="run", args=dict(max=1))
    response = console.post("/api/console/preview", json=body)
    assert response.status_code == 200, response.text
    return body | dict(reviewedVersion=response.json()["version"], confirmar=True), response.json()


def test_http_review_covers_roles_effects_and_requires_exact_confirmation(store, console, runtime):
    body, preview = reviewed(console)
    assert set(preview["providers"]) == {"spec_writer", "builder", "reviewer"}
    assert all(role["model"] == "fake" for role in preview["providers"].values())
    assert "No publica" in preview["effects"] and "Parada cooperativa" in preview["isolation"]
    for changed in (dict(confirmar=False), dict(confirmar=1), dict(reviewedVersion=None)):
        assert console.post("/api/console/start", json=body | changed).status_code in (400, 409)
    assert not console.app.state.console.jobs


@pytest.mark.parametrize("changed", ["args", "providers", "prompt", "override"])
def test_review_changes_are_rejected_without_selecting_or_spending(store, console, runtime, changed):
    body, _ = reviewed(console)
    engine = console.app.state.engine
    if changed == "args":
        body["args"] = dict(max=2)
    elif changed == "providers":
        path = engine / "providers.json"
        path.write_text(path.read_text().replace('"fake"', '"other"'))
    elif changed == "prompt":
        path = engine / "prompts" / "builder.md"
        path.write_bytes(path.read_bytes() + b"\nChanged")
    else:
        (store.vault / "prompts").mkdir(exist_ok=True)
        (store.vault / "prompts" / "builder.override.md").write_text("Changed")
    assert console.post("/api/console/start", json=body).status_code == 409
    assert not console.app.state.console.jobs
    assert not (store.home / ".factory" / "state.json").exists()
    assert not (store.home / ".factory" / "budget.json").exists()


def test_review_includes_verifier_and_real_per_role_fallback_models(store, console, runtime):
    config = store.home / "factory.psd1"
    config.write_text(config.read_text().replace("AutoPR=$false", (
        "AutoPR=$false;VerifyFindings=$true;Providers=@{builder='native-backup'};"
        "ProviderFallback=@('native-test')")))
    registry = console.app.state.engine / "providers.json"
    entries = json.loads(registry.read_text())
    entries["native-backup"] = dict(adaptador="openai-api", modelo="backup-model", env={})
    registry.write_text(json.dumps(entries))
    _, preview = reviewed(console)
    assert set(preview["providers"]) == {"spec_writer", "builder", "builder-fallback-1", "reviewer", "verifier"}
    assert preview["providers"]["builder"]["model"] == "backup-model"
    assert preview["providers"]["builder-fallback-1"]["model"] == "fake"


def test_configuration_changed_during_builder_pauses_before_next_agent(store, console, runtime, monkeypatch):
    calls = []
    def respond(tools, text, call):
        calls.append(call.role)
        tools.write_file("source.txt", "built under reviewed configuration")
        path = console.app.state.engine / "providers.json"
        path.write_text(path.read_text().replace('"fake"', '"changed"'))
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    monkeypatch.setattr(pipeline_runtime, "load_router", lambda *args, **kwargs: FakeRouter(respond))
    with pytest.raises(PipelineRuntimeError, match="configuracion"):
        pipeline_runtime.execute(runtime)
    state = json.loads((store.home / ".factory" / "state.json").read_text())
    assert calls == ["builder"] and state["nextStage"] == "review" and state["status"] == "pausada"
    assert not (store.home / ".factory" / "pipeline-step.pending.json").exists()
    assert not (store.home / ".factory" / "budget.json").exists()


def wait_started(service, identifier):
    deadline = time.monotonic() + 15
    while not service.poll(identifier)["lineas"] and time.monotonic() < deadline:
        time.sleep(0.02)
    assert service.poll(identifier)["lineas"]


@pytest.mark.parametrize("mode", ["stop", "timeout", "shutdown", "output"])
def test_cooperative_job_never_kills_worker_and_waits_for_cleanup(store, console, runtime, monkeypatch, mode):
    service = console.app.state.console
    cleanup = store.home / "restored"
    script = f"""
import json,sys,time
from pathlib import Path
p=json.load(sys.stdin)
marker=Path(p["cancelFile"])
print("started",flush=True)
{"sys.stdout.buffer.write(b'x'*4000001);sys.stdout.buffer.flush()" if mode == "output" else ""}
deadline=time.monotonic()+15
while not marker.exists() and time.monotonic()<deadline: time.sleep(.02)
assert marker.exists()
time.sleep(.2)
Path({str(cleanup)!r}).write_text("restored")
print("cleaned",flush=True)
sys.exit(2)
"""
    fake_worker(monkeypatch, script)
    monkeypatch.setattr("factory_core.providers.stop_process", lambda *args: pytest.fail("No hardkill allowed"))
    body, _ = reviewed(console)
    if mode == "timeout":
        original = service.start
        monkeypatch.setattr(service, "start", lambda payload, label: original(payload | dict(timeout=1), label))
    response = console.post("/api/console/start", json=body)
    assert response.status_code == 202
    identifier = response.json()["id"]
    wait_started(service, identifier)
    if mode == "stop":
        assert service.stop() == dict(parado=True, id=identifier)
        assert service.poll(identifier)["status"] == "running"
    elif mode == "shutdown":
        service.close()
    result = wait_job(console, identifier)
    assert result["status"] == ("parado" if mode in ("stop", "shutdown") else "error")
    assert cleanup.read_text() == "restored"
    assert service.jobs[identifier].process.poll() == 2
    assert not service.jobs[identifier].cancel_file.exists()


def test_real_queued_worker_cancels_without_taking_lock_or_invoking_provider(store, console, runtime):
    from factory_core.storage import file_lock
    service = console.app.state.console
    body, _ = reviewed(console)
    with file_lock(console.app.state.engine / ".factory" / "global-run.lock"):
        response = console.post("/api/console/start", json=body)
        assert response.status_code == 202
        identifier = response.json()["id"]
        service.stop()
        result = wait_job(console, identifier)
        assert result["status"] == "parado" and result["exit"] == 2
    assert not (store.home / ".factory" / "state.json").exists()
    assert not (store.home / ".factory" / "budget.json").exists()


def test_real_worker_with_no_credentials_pauses_without_billable_call(store, console, runtime):
    body, _ = reviewed(console)
    response = console.post("/api/console/start", json=body)
    assert response.status_code == 202
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "error" and result["exit"] == 2
    state = json.loads((store.home / ".factory" / "state.json").read_text())
    assert state["pauseReason"] == "auth" and state["nextStage"] == "build"
    assert not (store.home / ".factory" / "budget.json").exists()
