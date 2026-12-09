import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_api.document_views import doc_title, doubt_info, page, truncate, wiki_group
from factory_api.markdown import MarkdownError, MarkdownStore
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


@pytest.fixture
def store(tmp_path):
    (tmp_path / "vault").mkdir()
    (tmp_path / "factory.psd1").write_text("@{}")
    return MarkdownStore(Project("demo", tmp_path, tmp_path / "vault",
                                 tmp_path / "target", Configuration()))


@pytest.fixture
def client(store):
    registry = store.home / "projects.json"
    registry.write_text(json.dumps({"demo": str(store.home)}))
    token = "abcdef01" * 8
    with TestClient(create_app(ROOT / "engine", registry, token=token),
                    base_url="http://127.0.0.1:5680",
                    headers={"x-factory-token": token}) as session:
        yield session


def test_native_wiki_groups_keep_frontmatter_separate_and_direct_notes_only(store, client):
    store.new("wiki/temas/note.md", "\ufeff---\ntitulo: \"Named title\"\ntipo: tema\n---\n# Heading\nBody")
    store.new("wiki/temas/sub/nested.md", "not a direct note")
    store.new("wiki/temas/_hidden.md", "not published")
    result = client.get("/api/wiki", params={"project": "demo", "grupo": "temas"})
    assert result.status_code == 200
    data = result.json()
    assert data["total"] == 1 and data["titulo"] == "Temas (1)"
    assert data["carpeta"] == "wiki/temas"
    note = data["paginas"][0]
    assert note == dict(rel="wiki/temas/note.md", nombre="note", titulo="Named title",
                        fm=[["titulo", '"Named title"'], ["tipo", "tema"]],
                        markdown="# Heading\nBody")
    assert "### Heading" in data["markdown"]
    empty = client.get("/api/wiki", params={"project": "demo", "grupo": "reuniones"}).json()
    assert empty == dict(titulo="Reuniones (0)", total=0, markdown="",
                         carpeta="wiki/reuniones", paginas=[])


def test_native_doubts_exclude_blocked_and_resolved_notes_and_resolve_from_view(store, client):
    store.new("revisar/question.md", '---\nfuente: "[[REQ-01|Requirement]]"\n---\n# Question\n**Explain** `this`.')
    store.new("revisar/T-001-bloqueada.md", "blocked task")
    store.new("revisar/resueltas/old.md", "already resolved")
    data = client.get("/api/wiki", params={"project": "demo", "grupo": "dudas"}).json()
    assert data["total"] == 1
    doubt = data["paginas"][0]
    assert doubt["titulo"] == "Question"
    assert doubt["descripcion"] == "Explain this."
    assert doubt["origen"] == "REQ-01|Requirement"
    assert client.post("/api/wiki/resolver-duda", json={
        "project": "demo", "ruta": doubt["rel"], "confirmar": True}).status_code == 200
    assert client.get("/api/wiki", params={"project": "demo", "grupo": "dudas"}).json()["total"] == 0


def test_design_alerts_and_wiki_doubt_resolution_share_http_contract(store, client):
    store.new("02_Requisitos_y_Consultoria/REQ-F1-31.md",
              "# Missing title\n- **RF-31**:\n")
    store.new("02_Requisitos_y_Consultoria/specs/SPEC-031.md",
              "# SPEC-031\n**Fase**: F1\n- **FR-001**:\n")
    store.new("revisar/tax.md",
              '---\norigen: Meeting\n---\n# Tax question\n\nNeeds clarification.')
    store.new("revisar/T-001-bloqueada.md", "# Blocked task\n")

    design = client.get("/api/design", params={"project": "demo"}).json()
    alerts = [item["texto"] for item in design["avisos"]]
    assert any("FR-001" in text for text in alerts)
    assert any("RF-31" in text for text in alerts)

    doubts = client.get("/api/wiki", params={
        "project": "demo", "grupo": "dudas"}).json()
    assert doubts["total"] == 1
    doubt = doubts["paginas"][0]
    assert doubt["rel"] == "revisar/tax.md" and doubt["origen"] == "Meeting"
    assert client.post("/api/wiki/resolver-duda", json={
        "project": "demo", "ruta": doubt["rel"], "confirmar": True}).status_code == 200
    assert client.get("/api/wiki", params={
        "project": "demo", "grupo": "dudas"}).json()["total"] == 0


def test_fixed_documents_and_guides_use_allowlists_and_report_missing_files(store, client):
    store.new("index.md", "# Index\n[[wiki/temas/note]]")
    store.new("03_Arquitectura_y_Codigo/BITACORA.md", "\ufeff# Log")
    store.new("log.md", "# Build log")
    store.new("00_STATUS_CLIENTE.md", "# Project status")
    index = client.get("/api/wiki", params={"project": "demo", "grupo": "indice"}).json()
    assert index["titulo"] == "Índice" and index["total"] == 1
    assert index["paginas"][0]["rel"] == "index.md"
    assert client.get("/api/doc", params={"project": "demo", "doc": "bitacora"}).json() == {
        "titulo": "Bitácora", "markdown": "# Log"}
    assert client.get("/api/doc", params={"project": "demo", "doc": "log"}).json() == {
        "titulo": "Registro de compilaciones del wiki", "markdown": "# Build log"}
    assert client.get("/api/doc", params={"project": "demo", "doc": "status"}).json() == {
        "titulo": "Panel de estado (STATUS)", "markdown": "# Project status"}
    assert client.get("/api/doc", params={"project": "demo", "doc": "unknown"}).status_code == 404
    for route, key in [("/api/wiki", "grupo"), ("/api/doc", "doc"), ("/api/guide", "doc")]:
        assert client.get(route, params={"project": "demo", key: "../../outside"}).status_code == 404
    guide = client.get("/api/guide", params={"doc": "uso"})
    assert guide.status_code == 200
    assert guide.json()["titulo"] == "Guía de uso"
    assert "Qué hace y qué no hace" in guide.json()["markdown"]
    assert client.get("/api/guide", params={"doc": "configuracion"}).status_code == 200


@pytest.mark.parametrize("text", [
    '\ufeff---\ntitulo: "Named title"\nfuentes: ["REQ-01", "REQ-02"]\n---\n# Ignored\n**Explain** `this`.',
    "# Heading ##\n[[source|Label]] [site](https://example.invalid)",
    "---\ntipo: duda\n---\n# Question\n---\nAnother explanation.",
])
def test_title_and_doubt_metadata_match_existing_node_library(text):
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{docTitle, dudaInfo}} = await import({json.dumps(module)});
        const text = {json.dumps(text)};
        console.log(JSON.stringify({{title: docTitle(text, 'fallback.md'), doubt: dudaInfo(text, 'fallback.md')}}));
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script],
                            capture_output=True, check=True, timeout=30)
    native = dict(title=doc_title(text, "fallback.md"), doubt=doubt_info(text, "fallback.md"))
    assert native == json.loads(result.stdout)


def test_wiki_page_limit_and_utf16_bounds_do_not_produce_unpaired_surrogates(store):
    text = "\U0001f600" * 100
    assert truncate(text, 3) == "\U0001f600"
    assert len(page("# Title\n" + text * 2000, "note.md")["markdown"].encode("utf-16-le")) <= 400_000
    folder = store.vault / "wiki" / "temas"
    folder.mkdir(parents=True)
    for number in range(201):
        (folder / f"{number:03}.md").write_text("# Topic")
    data = wiki_group(store, "temas")
    assert data["total"] == 201 and len(data["paginas"]) == 200
    assert "200" in data["markdown"]


def test_oversized_wiki_note_is_an_explicit_failure_not_a_successful_empty_note(store):
    (store.vault / "index.md").write_text("x" * 400_001)
    with pytest.raises(MarkdownError) as caught:
        wiki_group(store, "indice")
    assert caught.value.status == 413
