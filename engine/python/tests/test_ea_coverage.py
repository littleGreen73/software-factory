"""Hueco 3: cobertura de escenarios EA comprobada por el motor antes del reviewer."""

import json

import pytest

from factory_core.ea_coverage import ea_coverage, feedback
from factory_p0.inventory import CONTRACTS

from huecos_fixture import make_pipeline

CASES = json.loads((CONTRACTS / "ea-coverage-cases.json").read_text(encoding="utf-8"))["casos"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["nombre"])
def test_shared_parity_cases(case):
    assert ea_coverage(case["spec"], case["tarea"], case["specPropia"],
                       case["anadido"], case["arbol"]) == case["esperado"]


def test_feedback_names_missing_scenarios():
    case = next(case for case in CASES if case["nombre"] == "propia-falta-una")
    assert "EA-002" in feedback(ea_coverage(case["spec"], case["tarea"], True, case["anadido"], ""))


def _builder(contents):
    calls = []

    def respond(tools, prompt, invocation):
        if invocation.role == "builder":
            calls.append(prompt)
            tools.write_file("source.test.txt", contents[min(len(calls), len(contents)) - 1])
            return "DUDAS: no sé si el saludo va en inglés\nFICHEROS: source.test.txt\nRESULTADO: LISTO"
        return "VEREDICTO: OK\nRIESGO: bajo"
    return respond, calls


def test_blocking_mode_sends_builder_back_until_the_scenario_has_a_test(tmp_path):
    respond, calls = _builder(["test sin id", "test('EA-001 saluda a desconocido')"])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\nCubre EA-001\n", EaCoverage="bloquear")
    core.next()
    first = core.step()
    assert first["ready"] is False and first["ea"] == "incompleta" and first["round"] == 1
    assert "EA-001" in (core.logs / "T-1-feedback.txt").read_text(encoding="utf-8")
    second = core.step()
    assert second["ready"] is True and second["ea"] == "completa"
    state = core.status()
    assert state["nextStage"] == "review" and state["eaCoverage"]["nuevos"] == ["EA-001"]
    assert state["dudas"]["builder"] == "no sé si el saludo va en inglés"
    assert "EA-001" in calls[1] and "FALLOS A CORREGIR" in calls[1]


def test_warn_mode_records_without_sending_back(tmp_path):
    respond, _ = _builder(["test sin id"])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\nCubre EA-001\n", EaCoverage="avisar")
    core.next()
    result = core.step()
    assert result["ready"] is True and result["ea"] == "incompleta"
    assert core.status()["eaCoverage"]["faltan"] == ["EA-001"]


def test_design_spec_without_ids_in_the_task_is_not_checked(tmp_path):
    respond, _ = _builder(["test sin id"])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", EaCoverage="bloquear")
    core.next()
    result = core.step()
    assert result["ready"] is True and result["ea"] == "sin-alcance"


def test_exhausted_rounds_block_with_a_clear_reason(tmp_path):
    respond, _ = _builder(["test sin id"])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\nCubre EA-001\n",
                         EaCoverage="bloquear", MaxRounds=1)
    core.next()
    result = core.step()
    assert result["exhausted"] is True
    assert core.status()["blockReason"].startswith("Faltan tests para escenarios EA")


def test_off_by_default_output_is_unchanged(tmp_path):
    respond, _ = _builder(["test sin id"])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\nCubre EA-001\n")
    core.next()
    assert core.step() == dict(ready=True, round=1, exhausted=False, claims="coincide")
