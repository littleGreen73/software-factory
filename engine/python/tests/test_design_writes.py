import base64
import json
import os
import shutil
import subprocess

import pytest

from factory_core.mutations import MARKER, MutationTransaction
from factory_core.storage import exclusive_write
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions, snapshot


@pytest.fixture
def templates(store):
    for relative in (
        "01_Comercial_y_Propuestas/PLANTILLA_PROPUESTA_COMERCIAL.md",
        "02_Requisitos_y_Consultoria/REQ-F1-01_PLANTILLA_REQUISITOS.md",
        "02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md",
    ):
        store.new(relative, (ROOT / "template" / "vault" / relative).read_text(encoding="utf-8-sig"))


def new(actions, kind, **fields):
    return actions.post("/api/design/new", json=dict(project="demo", kind=kind, fields=fields))


def legacy_document(home, body):
    registry = home / "projects.json"
    registry.write_text(json.dumps({"demo": str(home)}))
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    script = f"""
        const {{createServer}}=await import({json.dumps(module)});
        const fs=await import('node:fs'),path=await import('node:path');
        const app=createServer({{registryFile:{json.dumps(str(registry))},
            providersFile:{json.dumps(str(home / 'providers.json'))},token:'synthetic'}});
        const port=await app.listen(0);
        try {{
            const r=await fetch(`http://127.0.0.1:${{port}}/api/design/new`,{{
                method:'POST',headers:{{'content-type':'application/json','x-factory-token':'synthetic'}},
                body:JSON.stringify({json.dumps(body)})}});
            const result=await r.json(); if(!r.ok) throw new Error(JSON.stringify(result));
            console.log(JSON.stringify({{...result,markdown:fs.readFileSync(
                path.join({json.dumps(str(home))},result.creado),'utf8')}}));
        }} finally {{ await app.close(); }}
    """
    completed = subprocess.run(["node", "-e", "(async()=>{" + script + "})().catch(error=>{"
                                "console.error(error);process.exitCode=1;});"],
                               capture_output=True, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    return json.loads(completed.stdout)


@pytest.mark.parametrize("kind,fields", [
    ("propuesta", dict(titulo="Nueva compañía $&")),
    ("req", dict(titulo="Nuevo acceso", fase="F2", resultado="Menos errores $&")),
    ("spec", dict(titulo="Nuevo acceso", fase="F2", rf="RF-010", origen="Panel")),
    ("tarea", dict(titulo="Nuevo acceso", spec="SPEC-002", riesgo="alto", que="First\nSecond",
                   criterios="One\nTwo")),
])
def test_four_native_creations_match_legacy_templates(store, actions, templates, kind, fields):
    home = store.home / "legacy"
    shutil.copytree(store.vault, home / "vault")
    (home / "factory.psd1").write_text("@{ProjectName='demo'}")
    expected = legacy_document(home, dict(project="demo", kind=kind, fields=fields))
    response = new(actions, kind, **fields)
    assert response.status_code == 201, response.text
    assert response.json() == dict(creado=expected["creado"])
    text = (store.home / response.json()["creado"]).read_text(encoding="utf-8")
    if kind == "tarea":
        assert "proyecto: demo\n" in text
        text = text.replace("proyecto: demo\n", "", 1)
    assert text == expected["markdown"].replace("\r\n", "\n")
    assert not (actions.app.state.engine / MARKER).exists()


def test_numbers_include_factory_specs_waiting_tasks_and_tec(store, actions, templates):
    store.new("02_Requisitos_y_Consultoria/specs/SPEC-120-auto.md", "# Auto")
    created_spec = new(actions, "spec", titulo="More").json()["creado"]
    assert "SPEC-121-" in created_spec
    spec_text = (store.home / created_spec).read_text(encoding="utf-8")
    assert "**Estado**: Borrador" in spec_text and "Plantilla de spec" not in spec_text
    store.new("03_Arquitectura_y_Codigo/tasks/waiting/T-500-wait.md", "titulo: Waiting")
    assert "T-501-" in new(actions, "tarea", titulo="More").json()["creado"]
    store.new("03_Arquitectura_y_Codigo/TEC-99.md",
              "### F9\n| T-900 | Future | app | 1 | — | — | Windows | yes |\n")
    assert "T-901-" in new(actions, "tarea", titulo="More").json()["creado"]
    response = new(actions, "tarea", titulo="Bounded", riesgo="critical",
                   spec="SPEC-120; rm -rf", que="Do work")
    assert response.status_code == 201
    text = (store.home / response.json()["creado"]).read_text(encoding="utf-8")
    assert "riesgo: bajo" in text and "spec:" not in text


@pytest.mark.parametrize("kind,fields,status", [
    ("req", dict(titulo="X", fase="bad", resultado="Y"), 400),
    ("req", dict(titulo="X", fase="F1"), 400),
    ("spec", dict(titulo="X", fase="F1/escape"), 400),
    ("spec", dict(titulo="X"), 409),
    ("unknown", dict(titulo="X"), 400),
    ("tarea", dict(titulo="X", que={}), 400),
    ("tarea", dict(titulo=""), 400),
])
def test_invalid_document_input_and_missing_templates_do_not_write(store, actions, kind, fields, status):
    before = snapshot(store)
    assert new(actions, kind, **fields).status_code == status
    assert snapshot(store) == before


def test_upload_confines_name_preserves_binary_and_never_overwrites(store, actions):
    body = dict(project="demo", filename=r"..\..\Informe.PDF",
                contentBase64=base64.b64encode(b"\x00\xffBinary").decode())
    paths = []
    for _ in range(2):
        response = actions.post("/api/design/upload", json=body)
        assert response.status_code == 201, response.text
        relative = response.json()["creado"]
        assert relative.startswith("vault/02_Requisitos_y_Consultoria/inputs_cliente/")
        assert relative.endswith(".pdf") and (store.home / relative).read_bytes() == b"\x00\xffBinary"
        paths.append(relative)
    assert paths[0] != paths[1]
    assert not list(store.vault.rglob("_factory-*"))


def test_upload_requires_local_authorization_before_creating_files(store, actions):
    body = dict(project="demo", filename="read.md",
                contentBase64=base64.b64encode(b"new content").decode())
    before = snapshot(store)
    assert actions.post("/api/design/upload", json=body,
                        headers={"x-factory-token": ""}).status_code == 403
    unauthorized = actions.post("/api/design/upload", json=body,
                                headers={"x-factory-token": "invalid"})
    assert unauthorized.status_code == 403
    cross_origin = actions.post(
        "/api/design/upload",
        json=body,
        headers={"x-factory-token": actions.headers["x-factory-token"],
                 "origin": "http://example.invalid"},
    )
    assert cross_origin.status_code == 403
    cross_host = actions.post(
        "/api/design/upload",
        json=body,
        headers={"x-factory-token": actions.headers["x-factory-token"],
                 "host": "example.invalid"},
    )
    assert cross_host.status_code == 403
    assert snapshot(store) == before


@pytest.mark.parametrize("filename,encoded,status", [
    ("run.exe", "YQ==", 400), ("read.md", "", 400), ("read.md", "not-base64!", 400),
    ("read.md", "YQ==" * (4 * 1024 * 1024), 413),
], ids=["executable", "empty", "invalid-base64", "oversized"])
def test_upload_rejects_bad_extensions_empty_corrupt_or_excessive_data(store, actions, filename, encoded, status):
    before = snapshot(store)
    response = actions.post("/api/design/upload",
                            json=dict(project="demo", filename=filename, contentBase64=encoded))
    assert response.status_code == status
    assert snapshot(store) == before


def test_exact_ten_megabyte_boundary_and_one_byte_over(store, actions):
    for size, status in ((10 * 1024 * 1024, 201), (10 * 1024 * 1024 + 1, 413)):
        response = actions.post("/api/design/upload", json=dict(
            project="demo", filename="large.pdf", contentBase64=base64.b64encode(b"x" * size).decode()))
        assert response.status_code == status, response.text
        if status == 201:
            assert (store.home / response.json()["creado"]).stat().st_size == size


@pytest.mark.parametrize("owner", ["with spaces", "x:evil", "x#comment", "Árbol", "x" * 121])
def test_task_owner_must_be_representable_by_both_engines(store, actions, owner):
    (store.home / "factory.psd1").write_text("@{ProjectName='" + owner + "'}", encoding="utf-8-sig")
    before = snapshot(store)
    assert new(actions, "tarea", titulo="Task").status_code == 409
    assert actions.post("/api/tareas/pausar", json=dict(project="demo", ids=["T-001"])).status_code == 409
    assert snapshot(store) == before


def test_pending_mutation_blocks_creation_without_changing_original_journal(store, actions):
    transaction = MutationTransaction(actions.app.state.engine, store.home, store.vault)
    with transaction.locked():
        record = transaction.start("pausar", "a" * 64, [], {})
    assert new(actions, "tarea", titulo="Task").status_code == 503
    assert transaction.load() == record
    with transaction.locked():
        transaction.apply(record)


def test_exclusive_publication_preserves_existing_destination_and_cleans_failed_temporary(tmp_path, monkeypatch):
    target = tmp_path / "existing.bin"
    target.write_bytes(b"Original")
    with pytest.raises(FileExistsError):
        exclusive_write(target, b"Replacement")
    assert target.read_bytes() == b"Original" and list(tmp_path.iterdir()) == [target]
    def failed(*args):
        raise OSError("Synthetic publication failure")
    monkeypatch.setattr("factory_core.storage.os." + ("rename" if os.name == "nt" else "link"), failed)
    with pytest.raises(OSError, match="Synthetic"):
        exclusive_write(tmp_path / "new.bin", b"Bytes")
    assert list(tmp_path.iterdir()) == [target]
