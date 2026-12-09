import json
import subprocess

import pytest

from factory_api.declared_status import parse_status
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MarkdownError, MarkdownStore
from factory_api.traceability import traceability
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


@pytest.fixture
def store(tmp_path):
    (tmp_path / "vault").mkdir()
    return MarkdownStore(Project("demo", tmp_path, tmp_path / "vault",
                                 tmp_path / "target", Configuration()))


def populate(store):
    documents = {
        "00_STATUS_CLIENTE.md": "# Project\n| Fase | Progreso |\n| --- | --- |\n| F0 · Preparation | (100%) |\n",
        "02_Requisitos_y_Consultoria/REQ-01.md": "# Requirements\n## RF-01: Log in\n## RF-02: Missing spec\nMentions RF-03.",
        "02_Requisitos_y_Consultoria/REQ-PLANTILLA.md": "# RF-99: Ignore template",
        "02_Requisitos_y_Consultoria/specs/SPEC-001-login.md":
            "# SPEC-001 · Log in\n**Fase**: F1 · Foundation\n**Estado**: Aprobada\n"
            "**Requisito**: RF-01 RF-404\n- **FR-001**: Enter\n- **FR-002**: Leave\n- **FR-003**: Uncovered\n",
        "02_Requisitos_y_Consultoria/specs/SPEC-002-orphan.md":
            "# SPEC-002 · Orphan\n**Estado**: Aprobada\n",
        "02_Requisitos_y_Consultoria/specs/SPEC-003-generated.md":
            "# SPEC-003 · Generated\n**Estado**: Implementada\n**Origen**: [[T-010]]\n",
        "03_Arquitectura_y_Codigo/TEC-01.md":
            "### F2 · Delivery\n"
            "| T-001 | Log in | app | 2h | — | SPEC-001/FR-001 | Windows | yes |\n"
            "| T-002 | Extra | app | 1h | T-001 | SPEC-001/FR-404 | manual | yes |\n"
            "| T-003 | Missing spec | app | 1h | — | SPEC-404/FR-001 | Mac | yes |\n"
            "| T-004 | Requirement only | app | 1h | — | RF-01 | Windows | yes |\n"
            "| T-005 | Unlinked | app | 1h | — | — | Windows | yes |\n"
            "| T-006 | Discarded | app | 1h | — | SPEC-001/FR-002 | Windows | yes |\n"
            "| T-007 | Foreign | app | 1h | — | SPEC-001/FR-002 | Windows | yes |\n",
        "03_Arquitectura_y_Codigo/tasks/done/T-001.md": "titulo: Done\nspec: SPEC-001\n",
        "03_Arquitectura_y_Codigo/tasks/discarded/T-006.md": "titulo: Discarded\nstub: true\n",
        "03_Arquitectura_y_Codigo/tasks/pending/T-007.md": "titulo: Foreign\nproyecto: other\nspec: SPEC-001\n",
        "03_Arquitectura_y_Codigo/tasks/pending/T-008.md": "titulo: Queue only\nspec: SPEC-001\nproyecto: demo\n",
        "03_Arquitectura_y_Codigo/tasks/blocked/T-009.md": "titulo: Blocked standalone\n",
        "03_Arquitectura_y_Codigo/tasks/waiting/T-010.md": "titulo: Waiting standalone\n",
    }
    for path, text in documents.items():
        store.new(path, text)
    return documents


@pytest.mark.parametrize("shared", [False, True])
def test_native_traceability_matches_node_with_gaps_phases_discarded_and_foreign_tasks(store, shared):
    documents = populate(store)
    status_text = documents["00_STATUS_CLIENTE.md"]
    with DocumentIndex(store) as index:
        index.sync()
        source = index.project_source(shared=shared, project="demo")
        result = traceability(source, parse_status(status_text))
    legacy = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    module = (ROOT / "engine" / "dashboard" / "document-index.js").as_uri()
    script = f"""
        const {{traceability,parseStatus}} = await import({json.dumps(legacy)});
        const {{DocumentIndex}} = await import({json.dumps(module)});
        const index = new DocumentIndex({json.dumps(str(store.home))});
        index.sync();
        const source = index.projectSource({{shared:{json.dumps(shared)},project:'demo'}});
        const result = traceability({json.dumps(str(store.home))},parseStatus({json.dumps(status_text)}),source);
        console.log(JSON.stringify(result));
        index.close();
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert result == json.loads(completed.stdout)
    assert "T-006" not in [task["id"] for task in result["tareas"]]
    assert ("T-007" not in [task["id"] for task in result["tareas"]]) == shared
    assert result["autogeneradas"] == 1
    assert result["fases"][0]["codigo"] == "F0"
    assert result["huecos"][0]["nivel"] == "bad"
    assert {gap["tipo"] for gap in result["huecos"]} >= {
        "rf-sin-spec", "spec-sin-rf", "rf-inexistente", "spec-sin-fase", "spec-sin-tareas",
        "fr-sin-tarea", "tarea-fase-distinta", "tarea-sin-rf", "tarea-sin-spec",
        "spec-inexistente", "fr-inexistente"}


def test_covered_requirement_and_approved_spec_without_tasks(store):
    populate(store)
    store.new("02_Requisitos_y_Consultoria/specs/SPEC-006-covered.md",
              "# SPEC-006 · Covered\n**Fase**: F1 · Delivery\n**Estado**: Aprobada\n"
              "**Requisito**: RF-03\n")
    with DocumentIndex(store) as index:
        index.sync()
        result = traceability(index.project_source())
    gaps = {(gap["tipo"], gap["ref"]) for gap in result["huecos"]}
    assert ("spec-sin-tareas", "SPEC-006") in gaps
    assert ("rf-sin-spec", "RF-03") not in gaps


def test_project_source_uses_sqlite_snapshot_without_reading_notes_again(store, monkeypatch):
    populate(store)
    with DocumentIndex(store) as index:
        index.sync()
        def must_not_read(relative):
            pytest.fail("project model must use the indexed snapshot")
        monkeypatch.setattr(store, "read", must_not_read)
        source = index.project_source(shared=True, project="demo")
        assert source.excluded_task_ids == frozenset({"T-007"})
        assert not index.db.in_transaction
        assert traceability(source)["resumen"]["tareas"] > 0


@pytest.mark.parametrize("path", [
    "02_Requisitos_y_Consultoria/REQ-01.md",
    "02_Requisitos_y_Consultoria/specs/SPEC-001.md",
    "03_Arquitectura_y_Codigo/TEC-01.md",
    "03_Arquitectura_y_Codigo/tasks/pending/T-001.md",
])
def test_oversized_structured_note_never_becomes_a_successful_empty_model(store, path):
    file, _ = store.path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("x" * 400_001)
    with DocumentIndex(store) as index:
        assert index.sync()["excluded"] == 1
        with pytest.raises(MarkdownError) as caught:
            index.project_source()
        assert caught.value.status == 503


def test_invalid_cached_metadata_is_reported_without_resetting_database(store):
    populate(store)
    with DocumentIndex(store) as index:
        index.sync()
        index.db.execute("UPDATE document_records SET metadata='[]'")
        index.db.commit()
        with pytest.raises(MarkdownError) as caught:
            index.project_source()
        assert caught.value.status == 503
        assert index.db.execute("SELECT metadata FROM document_records LIMIT 1").fetchone()[0] == "[]"


def test_empty_project_is_legitimately_empty_not_a_read_failure(store):
    with DocumentIndex(store) as index:
        index.sync()
        result = traceability(index.project_source())
    assert result["resumen"] == dict(rf=0, specs=0, specsAprobadas=0, tareas=0, tareasHechas=0, huecos=0)
