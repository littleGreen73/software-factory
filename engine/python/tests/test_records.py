import json
import re
import subprocess

import pytest

from factory_api.document_index import DocumentIndex
from factory_api.markdown import MarkdownStore
from factory_api.records import (fr_detail, metadata, norm_phase, record_kind, rf_definitions,
                                 spec_metadata, task_metadata, tec_records)
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


def oracle(script):
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    result = subprocess.run(["node", "--input-type=module", "-e",
                             f"const legacy = await import({json.dumps(module)});\n" + script],
                            check=True, capture_output=True, timeout=30)
    return json.loads(result.stdout)


def test_task_and_spec_presentation_metadata_match_node_for_all_queue_states():
    cases = [
        ("T-001-change.md",
         'titulo: "Change title"\nriesgo: alto\norigen: "TEC-01 · F2a · Delivery"\n'
         'proyecto: "demo"\nen_espera: sí\nen_espera_motivo: "waiting"\n'
         "spec: SPEC-001\nprioridad: urgente\nDepende de: T-001, T-002, T-002, T-003\n"),
        ("T-002.md", "tipo: hotfix\nstub: true\nmotivo: duplicate\ndescartada: 2026-11-03\n"),
        ("T-003-empty.md", ""),
    ]
    for state in ("pending", "done", "blocked", "discarded", "waiting"):
        expected = oracle(f"""
            const cases = {json.dumps(cases)};
            console.log(JSON.stringify(cases.map(([name,text]) => legacy.taskMetadata(name,text,{json.dumps(state)}))));
        """)
        assert [task_metadata(name, text, state) for name, text in cases] == expected
    specs = [
        ("SPEC-001-login.md", "# SPEC-001 · Log in\n**Fase**: Fase 2a · Delivery\n**Estado**: Aprobada\n"
         "**Requisito**: RF-01 RF-02 RF-01\n- **FR-001**: Login\n- **FR-001**: repeated\n- **FR-002**\n"),
        ("SPEC-002-generated.md", "# SPEC-002 · Generated\n**Origen**: [[T-002]]\n**Estado**: Implementada\n"),
        ("SPEC-003.md", ""),
    ]
    expected = oracle(f"""
        const cases = {json.dumps(specs)};
        console.log(JSON.stringify(cases.map(([name,text]) => legacy.specMetadata(name,text))));
    """)
    assert [spec_metadata(name, text) for name, text in specs] == expected


@pytest.mark.parametrize("value,expected", [
    ("F1 · MVP", "F1"), ("Fase 2 a · Delivery", "F2a"), ("F12B", "F12b"),
    ("without phase", None), ("Fase 0", "F0"),
])
def test_phase_normalization_keeps_legacy_codes(value, expected):
    assert norm_phase(value) == expected


def test_status_phase_normalization_matches_node():
    values = ["Fase 1: MVP", "F1 · MVP", "Fase 5a: Extra", "Proyecto completo"]
    expected = oracle(f"""
        const values = {json.dumps(values)};
        console.log(JSON.stringify(values.map(legacy.normPhase)));
    """)
    assert [norm_phase(value) for value in values] == expected == ["F1", "F1", "F5a", None]


def test_fr_rf_titles_and_line_destinations_match_node():
    text = ("# Requirement\r\n## RF-01: **Readable title**\r\n"
            "| RF-02 | [[source|Another title]] | State |\r\n"
            "- **FR-001**: `Operation` — extended details\r\n"
            "- **FR-002**\r\n- **FR-001**: Duplicate\r\n"
            "RF-03: " + "x" * 100 + "\r\n")
    expected = oracle(f"""
        const text = {json.dumps(text)};
        console.log(JSON.stringify({{fr: legacy.frDetalle(text), rf: legacy.rfDefsDeTexto(text)}}));
    """)
    assert dict(fr=fr_detail(text), rf=rf_definitions(text)) == expected
    assert fr_detail(text)[0]["linea"] == 4
    assert len(rf_definitions(text)[-1]["titulo"]) == 90


def test_requirement_templates_and_review_prompt_require_short_titles():
    spec = (ROOT / "template" / "vault" / "02_Requisitos_y_Consultoria"
            / "SPEC-01_PLANTILLA_ESPECIFICACIONES.md").read_text(encoding="utf-8-sig")
    requirement = (ROOT / "template" / "vault" / "02_Requisitos_y_Consultoria"
                   / "REQ-F1-01_PLANTILLA_REQUISITOS.md").read_text(encoding="utf-8-sig")
    prompt = (ROOT / "template" / "vault" / "prompts" / "spec_revision.md").read_text(encoding="utf-8-sig")
    assert re.search(r"^- \*\*FR-001\*\*: \[Título corto\] — ", spec, re.M)
    assert re.search(r"^- \*\*RF-NN\*\*: \[Título corto\]", requirement, re.M)
    assert "título corto" in prompt.lower()


def test_tec_task_columns_phase_and_dependencies_match_node():
    text = ("### F1 · MVP (12h)\n"
            "| T-001 | First | core | 2h | — | SPEC-001/FR-001 RF-01 | Windows | no |\n"
            "| T-002 | Next | app | 3h | T-001 | SPEC-002/FR-002 | manual | yes |\n"
            "### F2a · Delivery\n"
            "| T-003 | Deploy | release | 4h | T-002 | SPEC-003 | Mac | no |\n"
            "| T-004 | malformed |\n")
    expected = oracle(f"""
        const source = {{ ls: () => ['TEC-01.md'], readAll: () => {json.dumps(text)} }};
        console.log(JSON.stringify(legacy.parseTec('synthetic-vault', source)));
    """)
    assert tec_records({"03_Arquitectura_y_Codigo/TEC-01.md": text}) == expected


def test_records_only_come_from_direct_known_directories_and_ignore_body_id():
    assert record_kind("03_Arquitectura_y_Codigo/tasks/pending/T-001-extra.md") == "task"
    assert record_kind("02_Requisitos_y_Consultoria/specs/SPEC-001-extra.md") == "spec"
    for path in ("other/T-001.md", "03_Arquitectura_y_Codigo/tasks/pending/nested/T-001.md",
                 "02_Requisitos_y_Consultoria/specs/nested/SPEC-001.md"):
        assert metadata(path, "") is None
    assert task_metadata("not-a-task.md", "id: T-001", "pending") is None
    assert task_metadata("T-001.md", "id: T-999\ntitulo: Correct", "pending")["id"] == "T-001"


def test_index_rebuilds_missing_records_without_reloading_unchanged_files(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    store = MarkdownStore(Project("demo", tmp_path, vault, tmp_path / "target", Configuration()))
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-001.md"
    store.new(task, "\ufefftitulo: Before\nproyecto: demo\n")
    with DocumentIndex(store) as index:
        index.sync()
        row = index.db.execute("SELECT kind,project,metadata FROM document_records").fetchone()
        assert row["kind"] == "task" and row["project"] == "demo"
        assert json.loads(row["metadata"])["titulo"] == "Before"
        index.db.execute("DELETE FROM document_records")
        index.db.commit()
        def must_not_read(relative):
            pytest.fail("unchanged document must be read from SQLite, not disk")
        monkeypatch.setattr(store, "read", must_not_read)
        assert index.sync()["updated"] == 0
        assert index.db.execute("SELECT id FROM document_records").fetchone()[0] == "T-001"
