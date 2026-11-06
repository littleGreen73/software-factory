import pytest

from factory_api.design_routes import design_data, priority_order
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MAX_MD, MarkdownStore
from test_details import oracle
from test_objects import store, client


@pytest.mark.parametrize("shared", [False, True])
def test_complete_native_design_http_matches_node_phases_pages_quality_and_scopes(store, client, shared):
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; SharedVault = " + ("$true" if shared else "$false") + " }")
    notes = {
        "01_Comercial_y_Propuestas/PROP-01.md": "---\ntitulo: Offer\n---\n# Heading\n",
        "01_Comercial_y_Propuestas/PROP-02.md": "Missing heading",
        "01_Comercial_y_Propuestas/_private.md": "Ignored",
        "01_Comercial_y_Propuestas/PLANTILLA.md": "Ignored",
        "01_Comercial_y_Propuestas/nested/not-a-proposal.md": "Ignored",
        "02_Requisitos_y_Consultoria/REQ-F0-01.md": "# Base\nRF-10 Base",
        "02_Requisitos_y_Consultoria/REQ-F1-02.md": "No heading\n- **RF-31**:\n- **RF-32**: Export\n",
        "02_Requisitos_y_Consultoria/specs/SPEC-031.md":
            "# SPEC-031 · Export\n**Fase**: F1\n- **FR-001**:\n- **FR-002**: Button\n"
            "- **SC-001**: Successful\nNECESITA ACLARACION\n",
        "02_Requisitos_y_Consultoria/specs/SPEC-032.md":
            "# SPEC-032 · Factory\n**Fase**: F4\n**Origen**: [[T-032]]\n",
        "03_Arquitectura_y_Codigo/TEC-02.md":
            "# Future\n### F10 · Future\nNo tasks yet\n### F3 · Next\nNo tasks yet",
        "03_Arquitectura_y_Codigo/TEC-03.md":
            "# Unphased\n| T-031 | No phase | front | 1 | — | — | manual | yes |\n",
        "revisar/tax.md": "---\norigen: Meeting\n---\n# Tax?\n\nA synthetic question.\n",
        "revisar/T-001-bloqueada.md": "# Not a question\n",
        "revisar/_private.md": "# Ignored\n",
        "wiki/temas/topic.md": "# Topic\n",
        "wiki/temas/_ignore.md": "# Ignored\n",
        "wiki/contexto/context.md": "# Context\n",
        "wiki/lecciones/nested/skip.md": "# Ignored\n",
    }
    for relative, text in notes.items():
        store.new(relative, text)
    directory = store.vault / "02_Requisitos_y_Consultoria" / "inputs_cliente"
    directory.mkdir()
    for index in range(7):
        (directory / f"material-{index:02d}.txt").write_text(f"Synthetic {index}")
    (directory / ".private.txt").write_text("Ignored")
    (directory / "README_ASSETS.md").write_text("Ignored")
    queries = [{}, dict(fase="auto"), dict(fase="F1"), dict(fase="F2"), dict(fase="F10"),
               dict(fase="SIN-FASE"), dict(limite="2", p_inputs="2", p_specs="2", p_avisos="99"),
               dict(limite="1", all="1"), dict(fase="todas", p_handoff="2", limite="1")]
    responses = [client.get("/api/design", params=dict(project="demo", **query)) for query in queries]
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    actual = [response.json() for response in responses]
    assert actual == oracle(store, queries, "/api/design")
    assert [phase["codigo"] for phase in actual[0]["fases"]] == [
        "F0", "F1", "F2", "F3", "F10", "SIN-FASE"]
    assert actual[2]["docs"]["propuestas"] == actual[3]["docs"]["propuestas"]
    assert actual[4]["stages"]["arquitectura"]["estado"] == "wip"
    assert actual[6]["paginacion"]["inputs"]["total"] == 7
    assert len(actual[6]["docs"]["inputs"]) == 2 and actual[6]["paginacion"]["inputs"]["page"] == 2
    assert any(item["tipo"] == "fr" and "FR-001" in item["texto"] for item in actual[0]["avisos"])
    assert any(item["tipo"] == "rf" and "RF-31" in item["texto"] for item in actual[0]["avisos"])
    assert not (store.home / "target").exists()
    assert not (store.home / ".factory" / "state.json").exists()


@pytest.mark.parametrize("query", [
    dict(fase="F999"), dict(limite="101"), dict(limite="0"), dict(limite="bad"),
    dict(p_inputs="0"), dict(p_handoff="no"), dict(p_specs="9007199254740992"),
])
def test_design_invalid_phase_or_pagination_is_explicit(store, client, query):
    response = client.get("/api/design", params=dict(project="demo", **query))
    assert response.status_code == 400
    assert "error" in response.json()


def test_empty_design_stages_placeholder_and_auto_match_node_without_git(store, client):
    for path in store.vault.rglob("*.md"):
        path.unlink()
    store.new("00_STATUS_CLIENTE.md", "# <Proyecto>\n")
    response = client.get("/api/design", params=dict(project="demo", fase="auto"))
    assert response.status_code == 200
    actual = response.json()
    assert actual == oracle(store, [dict(fase="auto")], "/api/design")[0]
    assert actual["fase"] == "todas" and actual["siguiente"] == "propuesta"
    assert all(stage["estado"] == "empty" for stage in actual["stages"].values())
    store.new("01_Comercial_y_Propuestas/PROP-01.md", "# Synthetic offer")
    response = client.get("/api/design", params=dict(project="demo")).json()
    assert response["stages"]["propuesta"]["estado"] == "wip"
    assert "STATUS sin rellenar" in response["stages"]["propuesta"]["resumen"]


@pytest.mark.parametrize("project", ["missing", "../../outside"])
def test_unknown_or_traversal_project_is_not_found(client, project):
    response = client.get("/api/design", params={"project": project})
    assert response.status_code == 404


def test_design_does_not_read_state_or_usage_or_reopen_cached_markdown(store, client, monkeypatch):
    (store.home / ".factory" / "state.json").write_text("{")
    (store.home / ".factory" / "usage.jsonl").write_text("{\n")
    assert client.get("/api/design", params=dict(project="demo")).status_code == 200
    with DocumentIndex(store) as index:
        index.sync()
        monkeypatch.setattr(MarkdownStore, "read", lambda *args: pytest.fail("Unexpected file read"))
        with index.snapshot():
            data = design_data(index, shared=False, project="demo")
            assert index.db.in_transaction and len(data["specs"]) == 2


def test_shared_design_requires_owner_and_excludes_foreign_queue_and_backlog(store, client):
    config = store.home / "factory.psd1"
    config.write_text("@{ SharedVault = $true; ProjectName = 'demo' }")
    result = client.get("/api/design", params=dict(project="demo")).json()
    assert result["cola"]["bloqueadas"] == 0
    assert "T-007" not in [task["id"] for task in result["handoff"]]
    config.write_text("@{ SharedVault = $true }")
    assert client.get("/api/design", params=dict(project="demo")).status_code == 409


def test_oversized_design_notes_do_not_silently_complete_stages(store, client):
    relative = "01_Comercial_y_Propuestas/PROP-01.md"
    file = store.vault / relative
    file.parent.mkdir()
    file.write_text("x" * (MAX_MD + 1))
    response = client.get("/api/design", params=dict(project="demo"))
    assert response.status_code == 503
    assert file.stat().st_size == MAX_MD + 1


def test_priority_handles_cycles_self_references_cross_phase_and_numeric_ids():
    def task(identifier, phase, depends):
        return dict(id=identifier, fase=phase, depende=depends)
    result = priority_order([
        task("T-010", "F1", "T-002, T-002"), task("T-002", "F1", "T-010"),
        task("T-001", "F2", "T-010"), task("T-003", "F1", "T-003, T-999"),
    ])
    assert [item["id"] for item in result] == ["T-003", "T-002", "T-010", "T-001"]
    assert [item["prioridad"] for item in result] == [1, 2, 3, 4]
    assert result[0]["dependeDe"] == [] and result[-1]["dependeDe"] == ["T-010"]
