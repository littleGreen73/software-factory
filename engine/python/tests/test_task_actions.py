import json
import subprocess

import pytest

from factory_core.mutations import MARKER, MutationTransaction
from factory_p0.inventory import ROOT
from test_objects import store, client


@pytest.fixture
def actions(client, store):
    # Never create the engine-wide recovery marker in the user's real engine.
    client.app.state.engine = store.home / "synthetic-engine"
    return client


def snapshot(store):
    return {path.relative_to(store.vault).as_posix(): path.read_bytes() for path in store.vault.rglob("*.md")}


def legacy_plans(store, bodies):
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    script = f"""
        const {{createServer}} = await import({json.dumps(module)});
        const app = createServer({{registryFile:{json.dumps(str(store.home / 'projects.json'))},
            providersFile:{json.dumps(str(store.home / 'providers.json'))},token:'synthetic'}});
        const port=await app.listen(0), results=[];
        try {{
            for(const body of {json.dumps(bodies)}) {{
                const response=await fetch(`http://127.0.0.1:${{port}}/api/plan`,{{
                    method:'POST',headers:{{'content-type':'application/json','x-factory-token':'synthetic'}},
                    body:JSON.stringify(body)}});
                if(!response.ok) throw new Error(await response.text());
                const {{planHash,...plan}}=await response.json(); results.push(plan);
            }}
            console.log(JSON.stringify(results));
        }} finally {{ await app.close(); }}
    """
    completed = subprocess.run(["node", "-e", "(async()=>{" + script + "})().catch(error=>{"
                                "console.error(error);process.exitCode=1;});"],
                               capture_output=True, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    return json.loads(completed.stdout)


def post(actions, op, ids, **extra):
    path = "/api/design/handoff" if op == "handoff" else "/api/tareas/" + op
    return actions.post(path, json=dict(project="demo", ids=ids, **extra))


def test_all_seven_preview_effects_match_legacy_without_writing_notes(store, actions):
    before = snapshot(store)
    bodies = [dict(project="demo", op=op, ids=["T-001", "T-003", "T-004", "T-005", "T-006", "T-099"],
                   motivo="Synthetic reason", altos=["T-006"])
              for op in ("descartar", "restaurar", "devolver", "pausar", "reanudar", "cerrar", "handoff")]
    plans = []
    for body in bodies:
        response = actions.post("/api/plan", json=body)
        assert response.status_code == 200, response.text
        plan = response.json()
        assert len(plan.pop("planHash")) == 64
        plans.append(plan)
    assert plans == legacy_plans(store, bodies)
    assert snapshot(store) == before
    assert not (actions.app.state.engine / MARKER).exists()
    assert not (store.home / ".factory" / "task-mutation.json").exists()


def test_pause_resume_discard_restore_and_return_to_backlog(store, actions):
    assert post(actions, "pausar", ["T-001"], motivo="Later").json()["enEspera"] == [dict(id="T-001")]
    text = store.read("03_Arquitectura_y_Codigo/tasks/pending/T-001.md")["markdown"]
    assert "en_espera: true" in text
    assert post(actions, "reanudar", ["T-001"]).json()["reanudadas"] == [dict(id="T-001")]
    response = post(actions, "descartar", ["T-001"], confirmar=True, motivo="Duplicate")
    assert response.status_code == 200, response.text
    assert response.json()["descartadas"][0]["desde"] == "pending"
    assert post(actions, "restaurar", ["T-001"]).json()["restauradas"] == [dict(id="T-001", a="pending")]
    response = post(actions, "devolver", ["T-001"])
    assert response.status_code == 200
    archive = response.json()["devueltas"][0]["archivo"]
    assert (store.home / archive).is_file()
    assert not (store.vault / "03_Arquitectura_y_Codigo/tasks/pending/T-001.md").exists()
    assert not (store.home / ".factory" / "state.json").exists()
    assert not (actions.app.state.engine / MARKER).exists()


def test_waiting_stub_handoff_risk_owner_and_manual_closure(store, actions):
    assert post(actions, "pausar", ["T-006"], motivo="Not yet").json()["enEspera"] == [dict(id="T-006")]
    response = post(actions, "handoff", ["T-006"], altos=["T-006"])
    assert response.status_code == 201, response.text
    text = (store.home / response.json()["creadas"][0]).read_text(encoding="utf-8")
    assert "riesgo: alto" in text and "proyecto: demo" in text and "origen:" in text
    duplicate = post(actions, "handoff", ["T-006"])
    assert duplicate.status_code == 201 and duplicate.json()["creadas"] == []
    assert len(list((store.vault / "03_Arquitectura_y_Codigo/tasks/pending").glob("T-006*"))) == 1
    assert not list((store.vault / "03_Arquitectura_y_Codigo/tasks/waiting").glob("T-006*"))
    assert post(actions, "cerrar", ["T-003"], motivo="Manual").json()["cerradas"] == [dict(id="T-003")]
    completed = list((store.vault / "03_Arquitectura_y_Codigo/tasks/done").glob("T-003*"))
    assert len(completed) == 1 and "cierre: manual" in completed[0].read_text(encoding="utf-8")
    assert not list((store.vault / "03_Arquitectura_y_Codigo/tasks/waiting").glob("T-003*"))


def test_bulk_requires_current_plan_hash_and_writes_nothing_when_stale(store, actions):
    ids = ["T-001", "T-002"]
    before = snapshot(store)
    response = post(actions, "pausar", ids)
    assert response.status_code == 409 and response.json()["codigo"] == "PLAN_CAMBIADO"
    assert snapshot(store) == before
    plan = response.json()["plan"]
    path = "03_Arquitectura_y_Codigo/tasks/pending/T-001.md"
    document = store.read(path)
    store.save(path, document["markdown"] + "\nExternal\n", document["version"])
    updated = snapshot(store)
    response = post(actions, "pausar", ids, planHash=plan["planHash"])
    assert response.status_code == 409
    assert snapshot(store) == updated
    response = post(actions, "pausar", ids, planHash=response.json()["plan"]["planHash"])
    assert response.status_code == 200 and len(response.json()["enEspera"]) == 2


@pytest.mark.parametrize("confirm,reason", [(1, "Why"), (True, ""), (True, "x" * 201)])
def test_discard_requires_boolean_confirmation_and_valid_reason(store, actions, confirm, reason):
    before = snapshot(store)
    assert post(actions, "descartar", ["T-001"], confirmar=confirm, motivo=reason).status_code == 400
    assert snapshot(store) == before


def test_active_corrupt_state_and_shared_ownership_are_not_bypassed(store, actions):
    state = store.home / ".factory" / "state.json"
    state.write_text(json.dumps(dict(id="T-001", nextStage="build")))
    before = snapshot(store)
    assert post(actions, "cerrar", ["T-001"]).json()["omitidas"][0]["motivo"] == "se está ejecutando ahora"
    assert snapshot(store) == before
    state.write_text("{")
    corrupt = snapshot(store)
    assert post(actions, "pausar", ["T-001"]).status_code == 503
    assert post(actions, "descartar", ["T-001"], confirmar=True, motivo="Synthetic").status_code == 503
    assert snapshot(store) == corrupt
    state.unlink()
    (store.home / "factory.psd1").write_text("@{ SharedVault = $true; ProjectName = 'demo' }")
    assert "otro proyecto" in post(actions, "cerrar", ["T-007"]).json()["omitidas"][0]["motivo"]
    assert "sin proyecto" in post(actions, "cerrar", ["T-002"]).json()["omitidas"][0]["motivo"]
    assert snapshot(store) == before


def test_http_recovers_interrupted_change_with_the_same_request(store, actions, monkeypatch):
    original = MutationTransaction._create
    def interrupted(path, raw):
        original(path, raw)
        if path.parent.name == "done":
            raise OSError("Synthetic interruption")
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(interrupted))
    response = post(actions, "cerrar", ["T-001"], motivo="Manual")
    assert response.status_code == 503
    assert (actions.app.state.engine / MARKER).exists()
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(original))
    response = post(actions, "cerrar", ["T-001"], motivo="Manual")
    assert response.status_code == 200 and response.json()["cerradas"] == [dict(id="T-001")]
    assert not (actions.app.state.engine / MARKER).exists()


def test_reviewed_recovery_survives_losing_the_original_http_body(store, actions, monkeypatch):
    original = MutationTransaction._create
    def interrupted(path, raw):
        original(path, raw)
        if path.parent.name == "done":
            raise OSError("Synthetic interruption")
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(interrupted))
    assert post(actions, "cerrar", ["T-001"], motivo="Manual").status_code == 503
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(original))
    viewed = actions.get("/api/tareas/recuperacion", params=dict(project="demo")).json()
    assert viewed["pendiente"] and viewed["motorBloqueado"] and viewed["op"] == "cerrar"
    assert "edits" not in viewed
    body = dict(project="demo", transaction=viewed["transaction"], confirmar=1)
    assert actions.post("/api/tareas/recuperar", json=body).status_code == 400
    body["confirmar"] = True
    assert actions.post("/api/tareas/recuperar", json=dict(body, transaction="stale")).status_code == 409
    response = actions.post("/api/tareas/recuperar", json=body)
    assert response.status_code == 200 and response.json()["cerradas"] == [dict(id="T-001")]
    assert not actions.get("/api/tareas/recuperacion", params=dict(project="demo")).json()["pendiente"]


def test_bom_crlf_and_existing_false_wait_flag_survive_updates(store, actions):
    path = store.vault / "03_Arquitectura_y_Codigo/tasks/pending/T-001.md"
    raw = b"\xef\xbb\xbf---\r\nid: T-001\r\nen_espera: false\r\n---\r\nContent\r\n"
    path.write_bytes(raw)
    assert post(actions, "pausar", ["T-001"], motivo="Later").status_code == 200
    paused = path.read_bytes()
    assert paused.startswith(b"\xef\xbb\xbf") and b"\r\n" in paused
    assert b"en_espera: false" not in paused and paused.count(b"en_espera: true") == 1
    assert post(actions, "reanudar", ["T-001"]).status_code == 200
    assert path.read_bytes().startswith(b"\xef\xbb\xbf") and b"en_espera" not in path.read_bytes()


def test_shared_waiting_stubs_keep_owner_and_cannot_be_resumed_by_another_project(store, actions):
    config = store.home / "factory.psd1"
    config.write_text("@{ SharedVault = $true; ProjectName = 'demo' }")
    assert post(actions, "pausar", ["T-006"]).json()["enEspera"] == [dict(id="T-006")]
    before = snapshot(store)
    assert any("proyecto: demo" in value.decode("utf-8") for path, value in before.items()
               if "/waiting/T-006" in path)
    config.write_text("@{ SharedVault = $true; ProjectName = 'another' }")
    assert "otro proyecto" in post(actions, "reanudar", ["T-006"]).json()["omitidas"][0]["motivo"]
    assert snapshot(store) == before


def test_disappearing_source_is_a_conflict_not_a_successful_archive(store, actions, monkeypatch):
    from factory_api.task_routes import TaskPlan
    original = TaskPlan.existing
    def remove_before_read(self, record):
        (store.vault / self.path(record)).unlink()
        return original(self, record)
    monkeypatch.setattr(TaskPlan, "existing", remove_before_read)
    assert post(actions, "devolver", ["T-001"]).status_code == 409
    assert not list((store.vault / "archivo").glob("*T-001*"))
    assert not (actions.app.state.engine / MARKER).exists()


def test_completed_journal_does_not_claim_another_projects_pending_marker(store, actions):
    assert post(actions, "cerrar", ["T-001"]).status_code == 200
    foreign = MutationTransaction(actions.app.state.engine, store.home / "another", store.vault)
    with foreign.locked():
        record = foreign.start("pausar", "f" * 64, [], {})
    response = actions.get("/api/tareas/recuperacion", params=dict(project="demo"))
    assert response.status_code == 200
    assert response.json() == dict(pendiente=False, motorBloqueado=True)
    with foreign.locked():
        foreign.apply(record)


@pytest.mark.parametrize("body", [dict(op={}), dict(op="pausar", ids=[]),
                                 dict(op="pausar", ids=["T-001"], planHash=[]),
                                 dict(op="pausar", ids=["T-001"], motivo={})])
def test_invalid_action_input_is_explicit(store, actions, body):
    before = snapshot(store)
    assert actions.post("/api/plan", json=dict(project="demo", **body)).status_code == 400
    assert snapshot(store) == before
