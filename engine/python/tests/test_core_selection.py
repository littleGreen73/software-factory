import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from factory_core.models import Configuration, State, Usage
from factory_core.selection import SPECS, TASKS, parse_task, select_next
from factory_p0.inventory import CONTRACTS

OBSERVATIONS = json.loads((CONTRACTS / "observations.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", [c for c in OBSERVATIONS if c["stage"] == "next"],
                         ids=lambda c: c["name"])
def test_native_next_replays_exact_output_and_state(case, tmp_path):
    config = Configuration.model_validate(case["input"]["configuration"])
    expected_state = case["state"]
    version = expected_state["engineVersion"] if expected_state else "0.2.0-beta.1"
    result, state = select_next(case["input"]["documents"], config, version, str(tmp_path))
    assert result.model_dump() == case["output"]
    if expected_state is None:
        assert state is None
    else:
        actual = state.model_dump(exclude_none=True)
        relative = next(path for path in case["input"]["documents"]
                        if expected_state["task"].endswith(path.replace("/", "\\")))
        expected = dict(expected_state, task=str(tmp_path.joinpath(*relative.split("/"))))
        assert actual == expected


def test_queue_orders_tasks_ignores_template_and_preserves_risk():
    documents = {
        TASKS + "pending/_plantilla.md": "id: PLANTILLA",
        TASKS + "pending/T-2-b.md": "id: T-2\nriesgo: alto",
        TASKS + "pending/T-1-a.md": "id: T-1",
    }
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.id == "T-1" and state.nextStage == "spec"
    documents.pop(TASKS + "pending/T-1-a.md")
    result, _ = select_next(documents, Configuration(), "test", "vault")
    assert result.id == "T-2" and result.risk == "alto"
    documents.pop(TASKS + "pending/T-2-b.md")
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and state is None


@pytest.mark.parametrize("case", [c for c in OBSERVATIONS if c["input"].get("state")],
                         ids=lambda c: c["name"])
def test_accepts_legacy_state_without_dropping_metadata(case):
    value = case["input"]["state"]
    state = State.model_validate(value)
    assert state.model_dump(exclude_none=True) == value


@pytest.mark.parametrize("field,value", [
    ("en_espera", "sí"), ("entorno", "🍎 Mac"), ("entorno", "iOS"),
    ("entorno", "manual"), ("proyecto", "otro"),
])
def test_urgent_does_not_bypass_human_or_ownership_gates(field, value):
    documents = {TASKS + "pending/T-1-x.md": f"id: T-1\nprioridad: urgente\n{field}: {value}"}
    result, state = select_next(documents, Configuration(ProjectName="demo"), "test", "vault")
    assert result.empty and state is None
    assert result.enEspera or result.manuales or result.ajenas


def test_shared_vault_requires_owner_even_hotfix():
    result, state = select_next({TASKS + "pending/T-1-x.md": "tipo: hotfix"},
                                Configuration(SharedVault=True), "test", "vault")
    assert result.sinProyecto == ["T-1-x"]
    assert state is None


def test_manual_and_waiting_keep_earlier_phase_open():
    documents = {
        TASKS + "pending/T-1-x.md": "id: T-1\norigen: F1\nentorno: manual",
        TASKS + "waiting/T-2-x.md": "id: T-2\norigen: F2\nen_espera: true",
        TASKS + "pending/T-3-x.md": "id: T-3\norigen: F3",
    }
    result, _ = select_next(documents, Configuration(), "test", "vault")
    assert result.esperaFase == {"T-3": "fase F1 sin terminar"}


def test_shared_vault_selects_only_owned_tasks_and_reports_skipped_rows():
    documents = {
        TASKS + "pending/T-1-ajena.md": "id: T-1\nproyecto: cribaengine",
        TASKS + "pending/T-2-sin.md": "id: T-2",
        TASKS + "pending/T-3-mia.md": "id: T-3\nproyecto: criba",
    }
    result, state = select_next(documents, Configuration(ProjectName="criba", SharedVault=True),
                                "test", "vault")
    assert result.id == "T-3" and state.id == "T-3"
    documents.pop(TASKS + "pending/T-3-mia.md")
    result, state = select_next(documents, Configuration(ProjectName="criba", SharedVault=True),
                                "test", "vault")
    assert result.empty and result.ajenas == 1 and result.sinProyecto == ["T-2"]
    assert state is None


def test_private_and_legacy_project_queues_keep_owner_compatibility():
    documents = {
        TASKS + "pending/T-1-ajena.md": "id: T-1\nproyecto: otro",
        TASKS + "pending/T-2-sin.md": "id: T-2",
    }
    result, state = select_next(documents, Configuration(ProjectName="criba"), "test", "vault")
    assert result.id == "T-2" and state.id == "T-2"
    result, state = select_next(
        {TASKS + "pending/T-1-x.md": "id: T-1\nproyecto: cualquiera"},
        Configuration(), "test", "vault",
    )
    assert result.id == "T-1" and state.id == "T-1"


def test_waiting_and_manual_tasks_are_reported_but_never_selected():
    pending = TASKS + "pending/"
    documents = {
        pending + "T-1-pausada.md": "id: T-1\nen_espera: true",
        pending + "T-2-libre.md": "id: T-2",
    }
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.id == "T-2" and state.id == "T-2"
    documents.pop(pending + "T-2-libre.md")
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and result.enEspera == ["T-1"] and state is None

    documents = {
        pending + "T-1-mac.md": "id: T-1\nentorno: 🍎",
        pending + "T-2-win.md": "id: T-2\nentorno: 🪟",
    }
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.id == "T-2" and state.id == "T-2"
    documents.pop(pending + "T-2-win.md")
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and result.manuales == ["T-1"] and state is None


def test_phase_gate_counts_open_waiting_and_blocked_tasks_and_releases_closed_phases():
    pending = TASKS + "pending/"
    blocked = TASKS + "blocked/"
    done = TASKS + "done/"
    discarded = TASKS + "discarded/"
    phase1 = "origen: TEC-01 · F1 · X"
    phase2 = "origen: TEC-01 · F2 · X"
    documents = {
        pending + "T-1-a.md": f"id: T-1\n{phase1}",
        pending + "T-2-b.md": f"id: T-2\n{phase2}",
    }
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-1"

    documents[pending + "T-1-a.md"] += "\nen_espera: true"
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and result.esperaFase == {"T-2": "fase F1 sin terminar"} and state is None
    documents.pop(pending + "T-1-a.md")
    documents[blocked + "T-1-a.md"] = f"id: T-1\n{phase1}"
    assert select_next(documents, Configuration(), "test", "vault")[0].esperaFase == {
        "T-2": "fase F1 sin terminar"
    }

    documents.pop(blocked + "T-1-a.md")
    documents[done + "T-1-a.md"] = f"id: T-1\n{phase1}"
    documents[discarded + "T-0-a.md"] = f"id: T-0\n{phase1}"
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-2"


@pytest.mark.parametrize("flag", ["prioridad: urgente", "tipo: hotfix"])
def test_fast_task_bypasses_phase_gate_but_phase_less_task_is_not_blocked(flag):
    pending = TASKS + "pending/"
    blocked = TASKS + "blocked/"
    phase1 = "origen: TEC-01 · F1 · X"
    phase2 = "origen: TEC-01 · F2 · X"
    result, _ = select_next({
        blocked + "T-1-a.md": f"id: T-1\n{phase1}",
        pending + "T-2-b.md": f"id: T-2\n{phase2}\n{flag}",
    }, Configuration(), "test", "vault")
    assert result.id == "T-2"
    result, _ = select_next({
        blocked + "T-1-a.md": f"id: T-1\n{phase1}",
        pending + "T-3-sinfase.md": "id: T-3",
    }, Configuration(), "test", "vault")
    assert result.id == "T-3"


def test_priority_self_done_and_discarded_dependencies():
    documents = {
        TASKS + "pending/T-1-x.md": "id: T-1",
        TASKS + "pending/T-9-x.md": "id: T-9\ntipo: hotfix\norigen: F9\nDepende de: T-888",
    }
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-9"
    documents.pop(TASKS + "pending/T-9-x.md")
    documents[TASKS + "pending/T-1-x.md"] += "\nDepende de: T-1 T-2 T-2 T-3"
    documents[TASKS + "done/T-2-x.md"] = "id: different"
    documents[TASKS + "discarded/T-3-x.md"] = ""
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-1"


def test_dependency_gate_skips_ready_predecessor_and_releases_only_resolved_dependencies():
    pending = TASKS + "pending/"
    documents = {
        pending + "T-4-dep.md": "id: T-4\n(Depende de: T-5, T-6 · RF: —)",
        pending + "T-5-x.md": "id: T-5\norigen: TEC-01 · F1 · X",
    }
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-5"
    documents.pop(pending + "T-5-x.md")
    documents[TASKS + "done/T-5-x.md"] = "id: T-5"
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and state is None
    assert result.esperaDepende == {"T-4": "depende de T-6"}
    documents[TASKS + "discarded/T-6-x.md"] = ""
    assert select_next(documents, Configuration(), "test", "vault")[0].id == "T-4"


def test_parser_matches_powershell_case_insensitive_keys():
    task = parse_task(TASKS + "pending/T-1.md",
                      'ID: T-1\nORIGEN: TEC f2\nRIESGO: ALTO\nPROYECTO: "DEMO"')
    assert (task.id, task.phase, task.risk, task.owner) == ("T-1", 2, "alto", "DEMO")


def test_implemented_spec_accepted_missing_spec_waits():
    documents = {TASKS + "pending/T-1.md": "spec: SPEC-001"}
    assert select_next(documents, Configuration(), "test", "vault")[0].waiting
    documents[SPECS + "SPEC-001-x.md"] = "**Estado**: Implementada"
    assert select_next(documents, Configuration(), "test", "vault")[1].nextStage == "build"


@pytest.mark.parametrize("status", ["Aprobada", "Implementada"])
def test_linked_approved_spec_starts_at_build_with_design_origin(status):
    task_path = TASKS + "pending/T-1-a.md"
    spec_path = SPECS + "SPEC-007-prueba.md"
    result, state = select_next({
        task_path: "id: T-1\nspec: SPEC-007",
        spec_path: f"**Estado**: {status}",
    }, Configuration(), "test", "vault")
    assert result.id == "T-1" and result.spec == spec_path
    assert state.nextStage == "build" and state.spec == spec_path
    assert state.specSource == "diseño"


def test_draft_spec_waits_without_blocking_next_task_or_disappearing():
    first = TASKS + "pending/T-1-a.md"
    second = TASKS + "pending/T-2-b.md"
    documents = {
        first: "id: T-1\nspec: SPEC-009",
        second: "id: T-2",
        SPECS + "SPEC-009-prueba.md": "**Estado**: Borrador",
    }
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.id == "T-2" and state.nextStage == "spec"
    assert first in documents
    documents.pop(second)
    result, state = select_next(documents, Configuration(), "test", "vault")
    assert result.empty and result.waiting == ["T-1"] and state is None


@pytest.mark.parametrize("flag", ["prioridad: urgente", "tipo: hotfix"])
def test_fast_task_does_not_bypass_spec_approval(flag):
    result, state = select_next({
        TASKS + "pending/T-1-a.md": f"id: T-1\nspec: SPEC-009\n{flag}",
        SPECS + "SPEC-009-prueba.md": "**Estado**: Borrador",
    }, Configuration(), "test", "vault")
    assert result.empty and result.waiting == ["T-1"] and state is None


@pytest.mark.parametrize("value", [-1, "NaN", "Infinity", True, "1,5", [], "1.5"])
def test_invalid_call_limits_fail_closed(value):
    with pytest.raises(ValidationError):
        Configuration(MaxCallsPerTask=value)


def test_numeric_limit_strings_and_publication_settings_preserved():
    config = Configuration.model_validate({
        "MaxCallsPerTask": "2.0", "MaxCostUSDPerProject": "1e1",
        "AutoPR": False, "PrRemote": "untouched",
    })
    assert config.MaxCallsPerTask == 2 and config.MaxCostUSDPerProject == 10
    assert config.model_dump()["PrRemote"] == "untouched"
    assert config.model_dump()["AutoPR"] is False
    assert Configuration(MaxCallsPerTask="9007199254740993").MaxCallsPerTask == 9007199254740993
    with pytest.raises(ValidationError):
        Configuration(MaxCostUSDPerTask="1e-999")


def test_unsafe_task_id_fails_explicitly():
    with pytest.raises(ValidationError):
        parse_task(TASKS + "pending/T-1.md", "id: ../../outside")


def test_high_risk_aggregates_each_source_and_invalid_risk_fails():
    state = State(task="task", id="T-1", nextStage="spec", engineVersion="test")
    assert state.risk == "bajo"
    for field in ("declaredRisk", "reviewRisk", "guardRisk"):
        high = state.model_copy(update={field: "alto"})
        assert high.risk == "alto"
    with pytest.raises(ValidationError):
        State(task="task", id="T-1", nextStage="spec", engineVersion="test", declaredRisk="unknown")


def test_usage_never_reports_unknown_usd_as_zero():
    record = dict(ts="now", engineVersion="test", agent="builder", provider="fake",
                  model="fake", promptVersion="1", promptHash="a" * 64, wallMs=0)
    assert Usage(**record).costUSD is None
    with pytest.raises(ValidationError):
        Usage(**record, costUSD=0)
    assert Usage(**record, usdKnown=True, costUSD=0).costUSD == 0
