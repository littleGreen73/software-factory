import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_api.declared_status import parse_status
from factory_api.document_index import DocumentIndex
from factory_api.history_index import HistoryIndex
from factory_api.markdown import MarkdownStore
from factory_api.object_models import objects
from factory_api.traceability import traceability
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


@pytest.fixture
def store(tmp_path):
    (tmp_path / "vault").mkdir()
    (tmp_path / "factory.psd1").write_text("@{ ProjectName = 'demo' }")
    store = MarkdownStore(Project("demo", tmp_path, tmp_path / "vault", tmp_path / "target", Configuration()))
    notes = {
        "00_STATUS_CLIENTE.md": "# Project\n| Fase | Progreso |\n| --- | --- |\n| F1 | (0%) |\n| F2 | (0%) |\n",
        "02_Requisitos_y_Consultoria/REQ-01.md": "# RF-01: Log in",
        "02_Requisitos_y_Consultoria/specs/SPEC-001.md":
            "# SPEC-001 · Log in\n**Fase**: F1\n**Estado**: Aprobada\n**Requisito**: RF-01\n- **FR-001**: Enter\n",
        "02_Requisitos_y_Consultoria/specs/SPEC-002.md":
            "# SPEC-002 · Next\n**Fase**: F2\n**Estado**: Borrador\n- **FR-001**: Next\n",
        "03_Arquitectura_y_Codigo/TEC-01.md": "### F1 · Base\n"
            "| T-001 | In queue | app | 2 | — | SPEC-001/FR-001 | Windows | yes |\n"
            "| T-003 | Waiting | app | 1 | — | SPEC-001 | Windows | yes |\n"
            "| T-004 | Done | app | 1 | — | SPEC-001 | Windows | yes |\n"
            "| T-007 | Foreign | app | 1 | — | SPEC-001 | Windows | yes |\n"
            "### F2 · Next\n"
            "| T-002 | Manual next | app | 3 | T-001 | SPEC-002 | Mac | yes |\n"
            "| T-005 | Discarded | app | 1 | — | SPEC-002 | Windows | yes |\n"
            "| T-006 | Not sent | app | 1 | — | SPEC-002 | Windows | yes |\n",
        "03_Arquitectura_y_Codigo/tasks/pending/T-001.md": "titulo: Queue\norigen: TEC · F1\nproyecto: demo\nspec: SPEC-001\nriesgo: alto\n",
        "03_Arquitectura_y_Codigo/tasks/pending/T-002.md": "titulo: Next\norigen: TEC · F2\nspec: SPEC-002\nDepende de: T-001",
        "03_Arquitectura_y_Codigo/tasks/waiting/T-003.md": "titulo: Waiting\nen_espera_motivo: Later\norigen: TEC · F1\n",
        "03_Arquitectura_y_Codigo/tasks/done/T-004.md": "titulo: Done\nspec: SPEC-001\n",
        "03_Arquitectura_y_Codigo/tasks/discarded/T-005.md": "titulo: Discarded\nstub: true\norigen: TEC · F2\nmotivo: Duplicate\n",
        "03_Arquitectura_y_Codigo/tasks/blocked/T-007.md": "titulo: Foreign\nproyecto: other\norigen: TEC · F1\n",
        "03_Arquitectura_y_Codigo/tasks/pending/T-008.md": "titulo: Hotfix\ntipo: hotfix\norigen: TEC · F3\nspec: SPEC-002\nDepende de: T-999",
    }
    for path, text in notes.items():
        store.new(path, text)
    rows = [dict(task="T-001", agent="builder", model="m", provider="claude", costUSD=0.1),
            dict(task="T-001", agent="builder", model="m", provider="codex", usdKnown=False,
                 costUSD=None, retry=True), dict(task="T-004", agent="builder", model="m", costUSD=0.03)]
    (store.home / ".factory" / "usage.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    return store


@pytest.fixture
def client(store):
    registry = store.home / "projects.json"
    registry.write_text(json.dumps({"demo": str(store.home)}))
    token = "abcdef01" * 8
    with TestClient(create_app(ROOT / "engine", registry, token=token),
                    base_url="http://127.0.0.1:5680",
                    headers={"x-factory-token": token}) as session:
        yield session


@pytest.mark.parametrize("shared", [False, True])
def test_native_object_stages_costs_pauses_and_gates_match_complete_node_models(store, shared):
    states = [None, *[dict(id="T-001", nextStage=stage, round=2, status="en curso")
                      for stage in ("spec", "build", "review", "gate", "finish", "block")],
              dict(id="T-001", nextStage="review", round=1, status="pausada"),
              dict(id="T-001", nextStage="build", round=0, status="interrumpida")]
    with DocumentIndex(store) as index:
        index.sync()
        usage = HistoryIndex(index.db, store.home).usage()
        source = index.project_source(shared=shared, project="demo")
        status = parse_status(source.documents["00_STATUS_CLIENTE.md"])
        trace = traceability(source, status)
        actual = [objects(source, trace, usage, state) for state in states]
    legacy = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    document_module = (ROOT / "engine" / "dashboard" / "document-index.js").as_uri()
    history_module = (ROOT / "engine" / "dashboard" / "history-index.js").as_uri()
    script = f"""
        const {{traceability,objetos}} = await import({json.dumps(legacy)});
        const {{DocumentIndex}} = await import({json.dumps(document_module)});
        const {{HistoryIndex}} = await import({json.dumps(history_module)});
        const home = {json.dumps(str(store.home))}, index = new DocumentIndex(home);
        index.sync();
        const source = index.projectSource({{shared:{json.dumps(shared)},project:'demo'}});
        const trace = traceability(home,{json.dumps(status)},source), usage = new HistoryIndex(index.db,home).usage();
        console.log(JSON.stringify({json.dumps(states)}.map(state=>objetos(home,trace,usage,state,source))));
        index.close();
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert actual == json.loads(completed.stdout)
    tasks = {task["id"]: task for task in actual[0]["tareas"]}
    assert tasks["T-002"]["esperaFase"] == "Espera a que termine la fase F1"
    assert tasks["T-002"]["esperaDepende"] == "Depende de T-001"
    assert tasks["T-002"]["manual"]
    assert tasks["T-003"]["enEspera"] and tasks["T-003"]["motivoEspera"] == "Later"
    assert tasks["T-008"]["urgente"] and not tasks["T-008"]["esperaFase"]
    assert not tasks["T-008"]["esperaDepende"] and tasks["T-008"]["espera"]
    assert tasks["T-001"]["sinCosteUSD"] == 1


def test_authenticated_object_http_pages_filters_and_legacy_full_shape_match_node_server(store, client):
    queries = [{}, dict(kind="tareas", limite="2", pagina="2"), dict(kind="specs", limite="1"),
               dict(kind="tareas", filtro="En cola"), dict(kind="tareas", filtro="En espera"),
               dict(kind="tareas", filtro="Descartada"), dict(kind="tareas", fase="F2", agrupar="1"),
               dict(kind="tareas", q="T-00", agrupar="1", pagina="99", limite="3"),
               dict(kind="specs", fase="F1", all="1"), dict(kind="tareas", all="1"),
               dict(kind="tareas", filtro="Sin enviar"),
               dict(kind=""), dict(kind="tareas", filtro="", pagina="", limite="")]
    native = [client.get("/api/objetos", params=dict(project="demo", **query)) for query in queries]
    assert all(result.status_code == 200 for result in native)
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    registry = store.home / "projects.json"
    script = f"""
        const {{createServer}} = await import({json.dumps(module)});
        const app = createServer({{registryFile:{json.dumps(str(registry))},
            providersFile:{json.dumps(str(store.home / 'providers.json'))},token:'synthetic'}});
        const port = await app.listen(0), results = [];
        try {{
            for (const query of {json.dumps(queries)}) {{
                const url = new URL('/api/objetos',`http://127.0.0.1:${{port}}`);
                url.search = new URLSearchParams({{project:'demo',...query}});
                const response = await fetch(url);
                if (!response.ok) throw new Error('HTTP '+response.status+': '+await response.text());
                results.push(await response.json());
            }}
            console.log(JSON.stringify(results));
        }} finally {{ await app.close(); }}
    """
    wrapped = "(async () => {" + script + "})().catch(error => { console.error(error); process.exitCode = 1; });"
    completed = subprocess.run(["node", "-e", wrapped],
                               capture_output=True, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    assert [result.json() for result in native] == json.loads(completed.stdout)


@pytest.mark.parametrize("query", [
    dict(kind="other"), dict(kind="tareas", filtro="other"), dict(kind="tareas", limite="101"),
    dict(kind="tareas", pagina="0"), dict(kind="tareas", q="x" * 201),
    dict(kind="specs", limite="bad"),
])
def test_invalid_object_queries_fail_explicitly_without_mutations(store, client, query):
    assert client.get("/api/objetos", params=dict(project="demo", **query)).status_code == 400
    assert not (store.home / ".factory" / "state.json").exists()
    assert store.read("03_Arquitectura_y_Codigo/tasks/pending/T-001.md")["markdown"].startswith("titulo: Queue")


def test_unknown_object_project_is_not_found(client):
    response = client.get("/api/objetos", params={"project": "missing"})
    assert response.status_code == 404


@pytest.mark.parametrize("text", ["{", "[]", "true", '{"id":"T-001","nextStage":"build","round":-1}',
                                 '{"id":"T-001","nextStage":"build","round":true}'])
def test_corrupt_state_blocks_objects_instead_of_showing_an_idle_engine(store, client, text):
    state = store.home / ".factory" / "state.json"
    state.write_text(text)
    response = client.get("/api/objetos", params={"project": "demo"})
    assert response.status_code == 503
    assert state.read_text() == text


def test_shared_object_http_filters_foreign_records_and_requires_explicit_owner(store, client):
    config = store.home / "factory.psd1"
    config.write_text("@{ ProjectName = 'demo'; SharedVault = $true }")
    response = client.get("/api/objetos", params={"project": "demo"}).json()
    assert response["compartida"]
    assert "T-007" not in [task["id"] for task in response["tareas"]]
    config.write_text("@{ SharedVault = $true }")
    assert client.get("/api/objetos", params={"project": "demo"}).status_code == 409


def test_http_reads_legacy_display_state_without_executing_or_changing_it(store, client):
    state = store.home / ".factory" / "state.json"
    text = json.dumps(dict(id="T-001", nextStage="review", round=2, status="pausada"))
    state.write_text(text)
    result = client.get("/api/objetos", params={"project": "demo", "kind": "tareas"}).json()
    task = next(item for item in result["tareas"] if item["id"] == "T-001")
    assert task["etapa"] == "Review" and task["pausada"] and task["vuelta"] == 2
    assert state.read_text() == text
