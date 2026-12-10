"""Paridad de motorcfg.test.js, quitar-proyecto.test.js y las rutas de ficha: configuracion del motor, quitar y estado/campos."""
import json

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_p0.inventory import ROOT

TOKEN = "abcdef01" * 8
HEADERS = {"x-factory-token": TOKEN}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


@pytest.fixture
def world(tmp_path):
    repo = tmp_path / "repo"
    engine = repo / "engine"
    write(engine / "VERSION", (ROOT / "engine" / "VERSION").read_text(encoding="utf-8"))
    write(engine / "package.json", (ROOT / "engine" / "package.json").read_text(encoding="utf-8"))
    (engine / "dashboard").mkdir()
    write(engine / "dashboard" / "index.html", "<html>__TOKEN__</html>")
    write(engine / "prompts" / "builder.md", "v1")
    write(repo / "template" / "vault" / "AGENTS.md", "plantilla v1")
    write(repo / "template" / "vault" / "CLAUDE.md", "claude v1")
    home, other = tmp_path / "p1", tmp_path / "p2"
    for folder in (home, other):
        (folder / "vault").mkdir(parents=True)
        write(folder / "factory.psd1", "@{ }")
    write(home / "vault" / "CLAUDE.md", "personalizado")
    registry = tmp_path / "projects.json"
    registry.write_text(json.dumps({"p1": str(home), "p2": str(other)}), encoding="utf-8")
    client = TestClient(create_app(engine, registry, token=TOKEN), base_url="http://127.0.0.1:5680", headers=HEADERS)
    with client:
        yield client, repo, home, other, registry


def post(client, path, body, headers=None):
    return client.post(path, json=body, headers=headers)


def test_engine_files_reject_paths_outside_the_engine_and_save_with_backup(world):
    client, repo, *_ = world
    assert "no valida" in client.get("/api/motor/leer", params=dict(tipo="prompt", rel="../x.md")).json()["error"].lower()
    assert "Tipo" in client.get("/api/motor/leer", params=dict(tipo="otro", rel="a.md")).json()["error"]
    read = client.get("/api/motor/leer", params=dict(tipo="prompt", rel="builder.md")).json()
    assert post(client, "/api/motor/guardar", dict(tipo="prompt", rel="builder.md", markdown="v2",
                                                   version=read["version"])).status_code == 200
    assert (repo / "engine" / "prompts" / "builder.md").read_text() == "v2"
    assert len(list((repo / ".factory" / "engine-backups").iterdir())) == 1
    stale = post(client, "/api/motor/guardar", dict(tipo="prompt", rel="builder.md", markdown="v3",
                                                    version=read["version"]))
    assert stale.status_code == 409 and "cambi" in stale.json()["error"]
    listing = client.get("/api/motor/lista").json()
    assert listing["prompts"] == ["builder.md"] and listing["plantilla"] == ["AGENTS.md", "CLAUDE.md"]


def test_replica_copies_new_keeps_customised_without_permission_and_then_updates(world):
    client, repo, home, *_ = world

    def states():
        data = {item["proyecto"]: item["ficheros"] for item in client.get("/api/motor/replica").json()}
        return {entry["rel"]: entry["estado"] for entry in data["p1"]}
    assert states() == {"AGENTS.md": "nuevo", "CLAUDE.md": "personalizado"}
    assert post(client, "/api/motor/replicar", dict(project="p1", ficheros=["AGENTS.md"])).status_code == 400
    result = post(client, "/api/motor/replicar", dict(project="p1", ficheros=["AGENTS.md", "CLAUDE.md"], confirmar=True))
    assert result.json() == dict(replicados=["AGENTS.md"], omitidos=["CLAUDE.md"])
    assert (home / "vault" / "CLAUDE.md").read_text() == "personalizado"
    write(repo / "template" / "vault" / "AGENTS.md", "plantilla v2")
    assert states()["AGENTS.md"] == "actualizable"
    again = post(client, "/api/motor/replicar", dict(project="p1", ficheros=["CLAUDE.md"],
                                                     sobrescribirPersonalizados=True, confirmar=True))
    assert again.json()["replicados"] == ["CLAUDE.md"]
    assert any("replica-CLAUDE" in item.name for item in (home / ".factory" / "md-backups").iterdir())


def test_remove_project_requires_token_confirmation_and_a_registered_project(world):
    client, _, _, _, registry = world
    assert client.post("/api/projects/quitar", json=dict(name="p1", confirmar=True), headers={"x-factory-token": ""}).status_code == 403
    assert post(client, "/api/projects/quitar", dict(name="p1")).status_code == 400
    assert post(client, "/api/projects/quitar", dict(name="zzz", confirmar=True)).status_code == 404
    assert list(json.loads(registry.read_text())) == ["p1", "p2"]


def test_project_with_the_engine_running_is_not_removed(world):
    client, _, _, other, registry = world
    write(other / ".factory" / "state.json", json.dumps(dict(id="T-001", status="en curso")))
    assert post(client, "/api/projects/quitar", dict(name="p2", confirmar=True)).status_code == 409
    assert "p2" in json.loads(registry.read_text())


def test_remove_leaves_the_registry_without_the_project_with_a_copy_and_keeps_the_files(world):
    client, _, home, _, registry = world
    write(home / "vault" / "nota.md", "# nota\n")
    result = post(client, "/api/projects/quitar", dict(name="p1", confirmar=True))
    assert result.status_code == 200, result.text
    assert list(json.loads(registry.read_text())) == ["p2"]
    assert json.loads(open(result.json()["copiaRegistro"], encoding="utf-8").read()).keys() == {"p1", "p2"}
    assert (home / "vault" / "nota.md").exists()


def test_spec_state_and_task_fields_need_confirmation_and_valid_values(world):
    client, _, home, *_ = world
    vault = home / "vault"
    write(vault / "02_Requisitos_y_Consultoria" / "specs" / "SPEC-002-a.md", "# S\n\n**Estado**: Borrador\n")
    write(vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending" / "T-002-a.md", "---\ntitulo: x\nprioridad: normal\n---\n# T\n")
    spec = "02_Requisitos_y_Consultoria/specs/SPEC-002-a.md"
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-002-a.md"
    assert post(client, "/api/specs/estado", dict(project="p1", ruta=spec, estado="Aprobada")).status_code == 400
    assert post(client, "/api/specs/estado", dict(project="p1", ruta="x/SPEC-002-a.md", estado="Aprobada")).status_code >= 400
    approved = post(client, "/api/specs/estado", dict(project="p1", ruta=spec, estado="Aprobada", confirmar=True))
    assert approved.status_code == 200 and "**Estado**: Aprobada (" in (vault / spec).read_text()
    assert post(client, "/api/specs/estado", dict(project="p1", ruta=spec, estado="Aprobada",
                                                  confirmar=True)).json()["sinCambios"] is True
    assert post(client, "/api/tareas/campo", dict(project="p1", ruta=task, campo="prioridad", valor="otra",
                                                  confirmar=True)).status_code == 400
    assert post(client, "/api/tareas/campo", dict(project="p1", ruta=task, campo="prioridad", valor="urgente",
                                                  confirmar=True)).status_code == 200
    assert (vault / task).read_text() == "---\ntitulo: x\nprioridad: urgente\n---\n# T\n"
    assert post(client, "/api/tareas/campo", dict(project="p1", ruta=task, campo="prioridad", valor="",
                                                  confirmar=True)).status_code == 200
    assert "prioridad" not in (vault / task).read_text()
    assert post(client, "/api/tareas/campo", dict(project="p1", ruta="03_Arquitectura_y_Codigo/tasks/done/T-001-a.md",
                                                  campo="tipo", valor="hotfix", confirmar=True)).status_code in (403, 404)
