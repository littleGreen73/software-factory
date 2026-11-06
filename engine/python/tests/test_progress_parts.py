import json
import subprocess

import pytest

from factory_api.progress_parts import part_markdown
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_project_state import target
from test_task_actions import actions, snapshot


@pytest.mark.parametrize("case", ["comparison", "no-comparison", "no-tasks", "stale", "negative", "fraction"])
def test_complete_part_markdown_matches_node(case):
    actual = dict(pct=50, hechas=1, total=2, horasHechas=0.1, horasTotal=2.5)
    row = dict(codigo="F1", nombre="Base", tecnico=actual, pct=25, desvio=25, nivel="bad")
    comparison = dict(fases=[row], desactualizado=case == "stale")
    audit = dict(fases=[dict(codigo="F1", **actual)], commits=dict(total=1, ultimo=dict(
        hash="abc123", fecha="2026-01-02T03:04:05Z", asunto="Commit T-001")),
                 cola=dict(hechas=1, pendientes=2, bloqueadas=3), limpio=True, incoherencias=["Difference"])
    hours = 2.5
    if case in ("no-comparison", "no-tasks"):
        comparison["fases"] = []
    if case == "no-tasks":
        audit.update(fases=[], limpio=False, incoherencias=[], commits=dict(total=0, ultimo=None))
    if case == "negative":
        row.update(pct=75, desvio=-25, codigo="", nombre="Named phase")
    if case == "fraction":
        row.update(pct=None, desvio=None, tecnico=None, nivel="na")
        hours = 1e-7
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    fields = dict(fecha="2026-11-03", notas=" Notes\n", horas=hours, fase="F1")
    script = f"import {{parteMarkdown}} from {json.dumps(module)};console.log(JSON.stringify(parteMarkdown(" \
             f"{json.dumps(fields)},{{}},{json.dumps(audit)},{json.dumps(comparison)})));"
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               capture_output=True, timeout=30)
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    assert part_markdown("2026-11-03", " Notes\n", hours, "F1", audit, comparison) == json.loads(completed.stdout)


def test_http_part_snapshot_is_additive_readonly_and_visible_in_status(store, actions, target):
    before = snapshot(store)
    index = target.path / ".git" / "index"
    git_before = index.read_bytes(), index.stat().st_mtime_ns
    assert actions.post(
        "/api/estado/parte", json=dict(project="demo", notas="x"),
        headers={"x-factory-token": ""},
    ).status_code == 403
    assert actions.post(
        "/api/estado/parte", json=dict(project="demo", notas="x"),
        headers={"x-factory-token": actions.headers["x-factory-token"],
                 "origin": "http://evil.example"},
    ).status_code == 403
    paths = []
    for _ in range(2):
        response = actions.post("/api/estado/parte", json=dict(project="demo", notas="Business", horas="1.25", fase="F1"))
        assert response.status_code == 201, response.text
        path = response.json()["creado"]
        assert "horas_anotadas: 1.25" in (store.home / path).read_text(encoding="utf-8")
        paths.append(path)
    assert paths[0] != paths[1]
    after = snapshot(store)
    assert all(after[path] == text for path, text in before.items())
    assert (index.read_bytes(), index.stat().st_mtime_ns) == git_before
    status = actions.get("/api/estado", params=dict(project="demo")).json()
    assert len(status["partes"]) == 2 and status["resumen"]["horasAnotadas"] == 2.5
    assert not any(part["aplicado"] for part in status["partes"])


@pytest.mark.parametrize("fields", [
    dict(), dict(horas=-1), dict(horas=200.001), dict(horas=500), dict(horas="NaN"),
    dict(horas="mucho"), dict(horas=True),
    dict(horas={}), dict(notas=[]), dict(notas=""), dict(fase="F1\ninjection", horas=1),
    dict(fase="F1; rm", horas=1),
])
def test_invalid_parts_write_nothing(store, actions, fields):
    before = snapshot(store)
    assert actions.post("/api/estado/parte", json=dict(project="demo", **fields)).status_code == 400
    assert snapshot(store) == before


def test_missing_git_is_reported_without_creating_a_false_snapshot(store, actions):
    before = snapshot(store)
    assert actions.post("/api/estado/parte", json=dict(project="demo", notas="Business")).status_code == 503
    assert snapshot(store) == before


def test_part_uses_one_project_configuration_and_preserves_complete_unicode(store, actions, target, monkeypatch):
    resolve = actions.app.state.registry.project
    calls = []
    def selected_once(name):
        calls.append(name)
        selected = resolve(name)
        (store.home / "factory.psd1").write_text("@{ProjectName='demo';BaseBranch='changed-after-resolve'}")
        return selected
    monkeypatch.setattr(actions.app.state.registry, "project", selected_once)
    notes = "a" * 7998 + "😀" + "excluded"
    response = actions.post("/api/estado/parte", json=dict(project="demo", notas=notes, horas=200))
    assert response.status_code == 201, response.text
    assert calls == ["demo"]
    text = (store.home / response.json()["creado"]).read_text(encoding="utf-8")
    assert "horas_anotadas: 200\n" in text and "a" * 7998 + "😀" in text and "excluded" not in text
