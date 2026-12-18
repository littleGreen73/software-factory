"""Hueco 1: lint determinista de la spec que escribe la propia factory."""

import json

import pytest

from factory_core.selection import SPECS
from factory_core.spec_lint import feedback, lint_spec, load_rules, summary
from factory_core.storage import read_json
from factory_p0.inventory import CONTRACTS, ROOT

from huecos_fixture import BAD_SPEC, GOOD_SPEC, make_pipeline

RULES = load_rules(ROOT / "engine")
CASES = json.loads((CONTRACTS / "spec-lint-cases.json").read_text(encoding="utf-8"))["casos"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["nombre"])
def test_shared_parity_cases(case):
    result = lint_spec(case["spec"], RULES)
    assert result["ok"] == case["esperado"]["ok"]
    assert [f"{f['regla']}:{f['linea']}:{f['ref']}" for f in result["findings"]] == case["esperado"]["hallazgos"]


def test_every_rule_has_a_case_and_valid_metadata():
    seen = {item.split(":")[0] for case in CASES for item in case["esperado"]["hallazgos"]}
    assert seen == set(RULES["reglas"]), "Cada regla necesita al menos un caso de paridad"
    assert all(meta["severidad"] in ("blocker", "should-fix", "nit") for meta in RULES["reglas"].values())


def test_feedback_uses_reviewer_format_and_puts_blockers_first():
    case = next(case for case in CASES if case["nombre"] == "fr-duplicado-sin-titulo-sin-debe")
    result = lint_spec(case["spec"], RULES)
    lines = feedback(result, "specs/S.md").splitlines()
    assert lines[0].startswith("HALLAZGO: blocker | 100 | specs/S.md:16 | SL05 ")
    assert lines[-1].startswith("HALLAZGO: should-fix") and "SL04" in lines[-1]
    assert summary(result, 1) == dict(ok=False, blockers=2, avisos=1, reglas=["SL03", "SL04", "SL05"], ronda=1)


def _writer(texts):
    """spec_writer falso: escribe en orden cada texto en SPEC-002 y declara la ruta."""
    calls = []

    def respond(tools, prompt, invocation):
        assert invocation.role == "spec_writer"
        calls.append(prompt)
        text = texts[min(len(calls), len(texts)) - 1]
        path = tools.root / SPECS / "SPEC-002-saludo.md"
        path.write_text(text, encoding="utf-8")
        return f"DUDAS: ninguna\nSPEC: {SPECS}SPEC-002-saludo.md"
    return respond, calls


def test_lint_off_by_default_keeps_previous_behaviour(tmp_path):
    respond, calls = _writer([BAD_SPEC])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nSaludar\n", approved_spec=False)
    core.next()
    result = core.step()
    assert result == {"blocked": False, "spec": f"{SPECS}SPEC-002-saludo.md"}
    assert "specLint" not in core.status() and len(calls) == 1


def test_blocking_lint_retries_once_with_findings_then_passes(tmp_path):
    respond, calls = _writer([BAD_SPEC, GOOD_SPEC])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nSaludar\n", approved_spec=False,
                         SpecLint="bloquear", SpecLintRetries=1)
    core.next()
    result = core.step()
    assert result["blocked"] is False and result["specLint"] == "ok"
    assert len(calls) == 2
    assert "FALLOS DE LA SPEC" in calls[1] and "SL11" in calls[1] and "SPEC-002-saludo.md" in calls[1]
    state = core.status()
    assert state["nextStage"] == "build" and state["specLint"]["ok"] is True and state["specLint"]["ronda"] == 1
    assert read_json(core.logs / "T-1-spec-lint.json")["ok"] is True


def test_blocking_lint_blocks_after_retries_without_reaching_builder(tmp_path):
    respond, calls = _writer([BAD_SPEC])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nSaludar\n", approved_spec=False,
                         SpecLint="bloquear", SpecLintRetries=1)
    core.next()
    assert core.step() == {"blocked": True, "specLint": "bloqueada"}
    assert len(calls) == 2
    state = core.status()
    assert state["nextStage"] == "block" and "SL11" in state["blockReason"]
    core.step()
    assert core.status() == {"none": True}
    note = next((core.vault / "revisar").glob("*-T-1-bloqueada.md")).read_text(encoding="utf-8")
    assert "lint del motor" in note


def test_warn_mode_records_but_does_not_block(tmp_path):
    respond, calls = _writer([BAD_SPEC])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nSaludar\n", approved_spec=False, SpecLint="avisar")
    core.next()
    result = core.step()
    assert result["blocked"] is False and result["specLint"] == "avisos" and len(calls) == 1
    assert core.status()["specLint"]["blockers"] >= 1


def test_design_specs_skip_the_spec_stage_and_the_lint(tmp_path):
    respond, calls = _writer([BAD_SPEC])
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", SpecLint="bloquear")
    core.next()
    assert core.status()["nextStage"] == "build" and not calls
