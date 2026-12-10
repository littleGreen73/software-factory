import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from factory_api import tutorial_demo
from factory_api.console_worker import execute
from factory_core.directory_links import directory_link
from factory_core.mutations import MARKER
from factory_core.repository import Repository
from factory_core.storage import read_json
from test_project_creation import setup

pytestmark = pytest.mark.usefixtures("no_external_network")


def post(setup, suffix="", **body):
    return setup[0].post("/api/tutorial/" + (suffix or "demo"), json=body)


def create(setup):
    result = post(setup)
    assert result.status_code == 201, result.text
    return setup[2] / "demo"


def handoff(setup):
    client = setup[0]
    body = dict(project="demo", op="handoff", ids=["T-001", "T-002"])
    preview = client.post("/api/plan", json=body)
    assert preview.status_code == 200, preview.text
    response = client.post("/api/design/handoff", json=dict(project="demo", ids=body["ids"],
                                                           planHash=preview.json()["planHash"]))
    assert response.status_code == 201, response.text


def test_native_tutorial_create_design_and_seeded_proposal_without_providers(setup):
    home = create(setup)
    client = setup[0]
    assert client.get("/api/tutorial/demo").json() == dict(
        existe=True, motor=0, etapas=tutorial_demo.MOTOR, ocupado="")
    design = client.get("/api/design", params=dict(project="demo", fase="todas", all=1))
    assert design.status_code == 200, design.text
    value = design.json()
    assert len(value["docs"]["propuestas"]) == 1 and value["docs"]["dudas"] == 1
    assert value["docs"]["reqs"][0]["rf"] == 2
    assert sorted((spec["id"], spec["aprobada"]) for spec in value["docs"]["specs"]) == [
        ("SPEC-001", True), ("SPEC-002", False)]
    assert sorted(task["id"] for task in value["handoff"]) == ["T-001", "T-002", "T-003"]
    task2 = next(task for task in value["handoff"] if task["id"] == "T-002")
    dependency = task2.get("dependeDe", task2.get("depende"))
    assert dependency == "T-001" or dependency == ["T-001"]
    chat = client.get("/api/chat", params=dict(project="demo", id="tutorialdemo"))
    assert chat.status_code == 200 and "<<<CAMBIO" in (home / ".factory/chat/tutorialdemo.jsonl").read_text()
    assert not (home / ".factory/budget.json").exists()
    assert not (home / ".factory/usage.jsonl").exists()


def test_simulating_everything_until_closure_closes_t001_and_refuses_a_second_time(setup):
    home = create(setup)
    handoff(setup)
    response = post(setup, "simular", etapa="todo")
    assert response.status_code == 200, response.text
    assert response.json()["etapa"] == "todo" and response.json()["fin"] is True
    assert list((home / "vault" / tutorial_demo.TASKS / "done").glob("T-001-*.md"))
    assert post(setup, "simular", etapa="todo").status_code == 409


def test_complete_simulation_real_tests_pause_resume_and_preserving_retirement(setup):
    home = create(setup)
    handoff(setup)
    assert post(setup, "simular", etapa="unknown").status_code == 400
    assert post(setup, "simular", project="not-demo", etapa="siguiente").status_code == 403
    stages = []
    for _ in range(7):
        response = post(setup, "simular", etapa="siguiente")
        assert response.status_code == 200, response.text
        stages.append(response.json()["etapa"])
    assert stages == tutorial_demo.MOTOR
    status = setup[0].get("/api/status", params=dict(project="demo", git="0"))
    assert status.status_code == 200, status.text
    assert sorted(step["agent"] for step in status.json()["steps"]) == ["builder", "builder", "reviewer", "reviewer"]
    assert all("simulado" in step["salida"] for step in status.json()["steps"])
    reviews = [step["salida"] for step in status.json()["steps"] if step["agent"] == "reviewer"]
    assert "VEREDICTO: FALLOS" in reviews[0] and "VEREDICTO: OK" in reviews[1]
    assert not (home / ".factory/state.json").exists()
    assert list((home / "vault" / tutorial_demo.TASKS / "done").glob("T-001-*.md"))
    assert "pass" in (home / ".factory/logs/T-001-tests.log").read_text()
    target = Repository(home / "target")
    assert not target.git("branch", "--list", "factory/T-001").strip()
    assert target.git("log", "-1", "--format=%s").strip() == "Fusion local simulada T-001"
    assert not (home / ".factory/budget.json").exists()
    assert post(setup, "simular", etapa="siguiente").status_code == 409
    assert post(setup, "simular", etapa="pausa").status_code == 200
    state = read_json(home / ".factory/state.json")
    assert state["status"] == "pausada" and state["pauseReason"] == "cuota" and state["id"] == "T-002"
    assert post(setup, "simular", etapa="reanudar").status_code == 200
    resumed = read_json(home / ".factory/state.json")
    assert resumed["status"] == "en curso" and resumed["resumed"] is True and resumed["id"] == "T-002"
    assert "pauseReason" not in resumed
    (home / "vault/user-training-note.md").write_text("Keep my edits")
    response = post(setup, "demo/borrar")
    assert response.status_code == 200, response.text
    backup = Path(response.json()["respaldo"])
    assert response.json()["borrado"] and not home.exists()
    assert (backup / "vault/user-training-note.md").read_text() == "Keep my edits"
    assert "demo" not in read_json(setup[3])
    assert not (setup[1] / "engine" / MARKER).exists()
    assert post(setup, "demo/borrar").json()["borrado"] is False


def test_foreign_demo_is_neither_moved_deleted_nor_unregistered(setup):
    home = setup[2] / "demo"
    home.mkdir(parents=True)
    (home / "private.txt").write_text("untouched")
    setup[3].write_text(json.dumps(dict(demo=str(home))))
    before = setup[3].read_bytes()
    assert post(setup).status_code == 409
    assert post(setup, "demo/borrar").status_code == 409
    assert (home / "private.txt").read_text() == "untouched"
    assert setup[3].read_bytes() == before
    assert len(list(setup[2].iterdir())) == 1


def test_regenerating_owned_demo_preserves_all_previous_training_notes(setup):
    first = create(setup)
    (first / "vault/custom.md").write_text("previous edits")
    response = post(setup)
    assert response.status_code == 201, response.text
    backup = Path(response.json()["respaldo"])
    assert (backup / "vault/custom.md").read_text() == "previous edits"
    assert not (first / "vault/custom.md").exists()
    status = setup[0].get("/api/status", params=dict(project="demo", git="0")).json()
    assert status["hechas"] == [] and status["pendientes"] == [] and status["steps"] == []
    assert setup[0].get("/api/tutorial/demo").json()["motor"] == 0


def test_tutorial_forbids_charged_api_and_direct_worker_actions(setup):
    home = create(setup)
    for action, args in (("run", dict(max=1)), ("ask", dict(pregunta="test")),
                         ("gendoc", dict(plantilla="informe-fase")), ("chat", dict(conv="native01", mensaje="test")),
                         ("vault-prompt", dict(prompt="update.md", nota="test")),
                         ("import-issues", dict(repo="acme/demo", label="factory"))):
        body = dict(project="demo", action=action, args=args)
        assert setup[0].post("/api/console/preview", json=body).status_code == 403
        assert setup[0].post("/api/console/start", json=body | dict(confirmar=True)).status_code == 403
        with pytest.raises(ValueError, match="solo admite simulacion"):
            execute(body | dict(home=str(home), vault=str(home / "vault"), engine=str(setup[1] / "engine"),
                                version="test", reviewedVersion="not-used", confirmed=True))
    assert not (home / ".factory/budget.json").exists()


def test_busy_demo_and_http_auth_protections(setup):
    client = setup[0]
    assert client.post("/api/tutorial/demo", json={}, headers={"x-factory-token": ""}).status_code == 403
    assert client.post("/api/tutorial/demo/borrar", json={},
                       headers={"x-factory-token": ""}).status_code == 403
    create(setup)
    manager = client.app.state.tutorial
    with manager.exclusive("synthetic wait"):
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = executor.submit(post, setup, "simular", etapa="siguiente").result(timeout=15)
            assert response.status_code == 409
        assert client.get("/api/tutorial/demo").json()["ocupado"] == "synthetic wait"
    assert client.get("/api/tutorial/demo").json()["ocupado"] == ""


def test_simulation_requires_handoff_and_cannot_retire_linked_demo(setup, tmp_path):
    home = create(setup)
    response = post(setup, "simular", etapa="siguiente")
    assert response.status_code == 409 and "Desarrollo" in response.text
    target = tmp_path / "external"
    target.mkdir()
    (target / "keep.txt").write_text("private")
    directory_link(home / "vault" / "external-link", target)
    assert post(setup, "demo/borrar").status_code == 409
    assert post(setup, "simular", etapa="siguiente").status_code == 409
    assert (target / "keep.txt").read_text() == "private"
    assert home.exists() and "demo" in read_json(setup[3])


@pytest.mark.parametrize("failure", [OSError, PermissionError])
def test_interrupted_stage_remains_blocked_and_regeneration_preserves_checkpoint(setup, monkeypatch, failure):
    home = create(setup)
    handoff(setup)
    manager = setup[0].app.state.tutorial
    def failed(*args):
        raise failure("private details")
    monkeypatch.setattr(manager, "step", failed)
    response = post(setup, "simular", etapa="siguiente")
    assert response.status_code == 409 and "private details" not in response.text
    assert (home / tutorial_demo.PENDING).exists()
    assert post(setup, "simular", etapa="siguiente").status_code == 409
    response = post(setup)
    assert response.status_code == 201, response.text
    assert (Path(response.json()["respaldo"]) / tutorial_demo.PENDING).exists()


def test_retirement_resumes_after_registry_failure_without_deleting_backup(setup, monkeypatch):
    home = create(setup)
    original = tutorial_demo.write_json
    def interrupted(path, value, **kwargs):
        if path == setup[3]:
            raise OSError("synthetic interruption")
        return original(path, value, **kwargs)
    monkeypatch.setattr(tutorial_demo, "write_json", interrupted)
    assert post(setup, "demo/borrar").status_code == 409
    assert not home.exists() and "demo" in read_json(setup[3])
    monkeypatch.setattr(tutorial_demo, "write_json", original)
    response = post(setup, "demo/borrar")
    assert response.status_code == 200, response.text
    assert Path(response.json()["respaldo"]).is_dir()
    assert "demo" not in read_json(setup[3])


def test_tutorial_saved_diff_uses_normal_confirmed_apply_and_preserves_backup(setup):
    home = create(setup)
    client = setup[0]
    text = (home / "vault/wiki/temas/cantidades.md").read_bytes()
    chat = client.get("/api/chat", params=dict(project="demo", id="tutorialdemo")).json()
    change = chat["mensajes"][1]["cambios"][0]
    body = dict(project="demo", id="tutorialdemo", msg=1, i=0, version=change["version"],
                historyVersion=change["historyVersion"])
    assert client.post("/api/chat/aplicar", json=body | dict(version="stale")).status_code == 400
    assert (home / "vault/wiki/temas/cantidades.md").read_bytes() == text
    response = client.post("/api/chat/aplicar", json=body)
    assert response.status_code == 200, response.text
    assert "mayor que cero" in (home / "vault/wiki/temas/cantidades.md").read_text(encoding="utf-8")
    assert any(path.read_bytes() == text for path in (home / ".factory/md-backups").glob("*.md"))
    assert client.post("/api/chat/aplicar", json=body).status_code == 409
    assert not (home / ".factory/budget.json").exists()


@pytest.mark.parametrize("invalid", ["{broken", "[]", '{"id":true}', "x" * 1_000_001],
                         ids=["malformed-json", "array", "wrong-id", "oversized"])
def test_invalid_demo_state_is_preserved_and_never_overwritten(setup, invalid):
    home = create(setup)
    path = home / ".factory/state.json"
    path.write_text(invalid)
    assert post(setup, "simular", etapa="siguiente").status_code == 503
    assert path.read_text() == invalid
    assert not (home / tutorial_demo.PENDING).exists()


def test_old_completed_retirement_cannot_clear_another_project_mutation(setup):
    home = create(setup)
    control = setup[1] / "engine/.factory"
    other = setup[2] / "other"
    record = dict(transaction="a" * 32, home=str(other), backup=str(other),
                  registry=read_json(setup[3]), pending=False)
    (control / "tutorial-retire.json").write_text(json.dumps(record))
    (control / Path(MARKER).name).write_text(json.dumps(dict(transaction=record["transaction"], home=str(other))))
    before = (setup[1] / "engine" / MARKER).read_bytes()
    assert post(setup, "demo/borrar").status_code == 409
    assert (setup[1] / "engine" / MARKER).read_bytes() == before
    assert home.exists()


def test_tutorial_root_alias_is_rejected_without_moving_the_original(setup, tmp_path):
    home = create(setup)
    alias = tmp_path / "projects-alias"
    directory_link(alias, setup[2])
    setup[0].app.state.tutorial.requested_root = alias
    assert post(setup, "demo/borrar").status_code == 409
    assert post(setup).status_code == 409
    assert post(setup, "simular", etapa="siguiente").status_code == 409
    assert home.exists() and "demo" in read_json(setup[3])


def test_direct_native_pipeline_and_assistant_cannot_bypass_tutorial_guard(setup):
    from factory_api.chat_runtime import invoke_assistant
    from factory_api.pipeline_runtime import execute as run_pipeline
    home = create(setup)
    body = dict(home=str(home), vault=str(home / "vault"), engine=str(setup[1] / "engine"), confirmed=True)
    with pytest.raises(ValueError, match="solo admite simulacion"):
        run_pipeline(body)
    with pytest.raises(ValueError, match="solo admite simulacion"):
        invoke_assistant(body, None, "not used")
    assert not (home / ".factory/budget.json").exists()
