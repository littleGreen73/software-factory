import subprocess
import sys

import pytest

from factory_core.findings import confirm_findings, parse_findings
from factory_core.models import Configuration
from factory_core.pipeline import Pipeline, StageError
from factory_core.providers import ProviderFailure, ProviderPaused
from factory_core.repository import Repository
from factory_core.results import VerificationResult
from factory_core.selection import SPECS, TASKS
from factory_core.storage import read_json
from factory_p0.inventory import ROOT


class FakeRouter:
    def __init__(self, respond):
        self.respond = respond

    def invoke_validated(self, tools, prompt, invocation, parser):
        return parser(self.respond(tools, prompt, invocation))


@pytest.fixture
def pipeline(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    subprocess.run(["git", "init", "-b", "main", "--quiet", str(target)],
                   check=True, capture_output=True, timeout=120)
    repo = Repository(target)
    repo.git("config", "user.name", "Factory Test")
    repo.git("config", "user.email", "fixture@invalid")
    (target / "source.txt").write_text("before")
    repo.git("add", ".")
    repo.git("-c", "commit.gpgsign=false", "commit", "-m", "fixture")
    project, vault = tmp_path / "project", tmp_path / "vault"
    (vault / TASKS / "pending").mkdir(parents=True)
    (vault / SPECS).mkdir(parents=True)
    (vault / TASKS / "pending" / "T-1-task.md").write_text("id: T-1\nspec: SPEC-1\n")
    (vault / SPECS / "SPEC-1-design.md").write_text("**Estado**: Aprobada\nImplement source")
    events = []

    def respond(tools, prompt, invocation):
        events.append((invocation.role, prompt, tools.root))
        if invocation.role == "builder":
            tools.write_file("source.txt", "after")
            return "FICHEROS: source.txt\nbuilder-private-reasoning\nRESULTADO: LISTO"
        assert "builder-private-reasoning" not in prompt
        assert "FALLOS A CORREGIR" not in prompt
        assert not (tools.root / ".git").exists()
        if invocation.role == "reviewer":
            assert "=== DIFF REAL (motor) ===" in prompt and "\n+" in prompt
            assert "=== RESULTADOS DE TESTS (motor) ===" not in prompt
        return "VEREDICTO: OK\nRIESGO: bajo"

    engine = tmp_path / "engine"
    engine.mkdir()
    # Only prompts are read from the real engine; no managed project or provider registry.
    import shutil
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    config = Configuration(TestCmd=f'"{sys.executable}" -c "assert True"')
    core = Pipeline(engine, project, vault, config, "0.0.1",
                    target=target, router_factory=lambda role: FakeRouter(respond))
    core.events = events
    core.respond = respond
    return core


def test_native_end_to_end_has_real_review_gate_merge_and_audit(pipeline):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text(task.read_text() + "MARCADOR-DE-TAREA-123 amplía el test\n", encoding="utf-8")
    spec = pipeline.vault / SPECS / "SPEC-1-design.md"
    spec.write_text(spec.read_text() + "\nMARCADOR-DE-SPEC-456 diseño aprobado\n", encoding="utf-8")
    original = pipeline.repo.head()
    result = pipeline.run()
    assert result.get("done") and result["result"] == "merge", result
    assert pipeline.repo.head() != original
    assert (pipeline.repo.path / "source.txt").read_text() == "after"
    assert pipeline.status() == {"none": True}
    assert (pipeline.vault / TASKS / "done" / "T-1-task.md").exists()
    audit = (pipeline.vault / "log.md").read_text()
    assert "tests motor OK" in audit
    assert "- Motor: v0.0.1" in audit
    assert [event[0] for event in pipeline.events] == ["builder", "reviewer"]
    for role, prompt, _ in pipeline.events:
        assert "MARCADOR-DE-TAREA-123" in prompt
        assert "MARCADOR-DE-SPEC-456" in prompt
    assert (pipeline.logs / "T-1-tests.log").exists()


def test_review_prompts_exclude_builder_output_commit_feedback_and_test_logs(pipeline):
    pipeline.config = pipeline.config.model_copy(update={"VerifyFindings": True})
    spec = pipeline.vault / SPECS / "SPEC-1-design.md"
    spec.write_text("# spec\n**Estado**: Aprobada\nImplement source")
    pipeline.repo.git("-c", "commit.gpgsign=false", "commit", "--amend", "-m",
                      "MARCA-COMMIT-BUILDER: afirmacion no verificada")
    pipeline.next()
    feedback = pipeline.logs / "T-1-feedback.txt"
    feedback.parent.mkdir(parents=True, exist_ok=True)
    feedback.write_text("MARCA-FEEDBACK-PREVIO: reparar validacion")
    (pipeline.logs / "T-1-tests.log").write_text("MARCA-LOG-TESTS")

    assert pipeline.step()["ready"]
    builder_prompt = pipeline.events[0][1]
    assert "MARCA-FEEDBACK-PREVIO" in builder_prompt
    def review(tools, prompt, invocation):
        pipeline.events.append((invocation.role, prompt, tools.root))
        if invocation.role == "builder":
            tools.write_file("source.txt", "second")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        if invocation.role == "reviewer":
            return ("HALLAZGO: blocker | 90 | source.txt:1 | missing | line 1 | fix\n"
                    "VEREDICTO: FALLOS\nRIESGO: bajo")
        return "H1: CONFIRMADO | independently checked\nVERIFICACION: HECHA"
    pipeline.router_factory = lambda role: FakeRouter(review)
    assert not pipeline.step()["ok"]
    for role in ("reviewer", "verifier"):
        prompt = next(prompt for agent_role, prompt, _ in pipeline.events if agent_role == role)
        for marker in ("builder-private-reasoning", "MARCA-COMMIT-BUILDER",
                       "MARCA-FEEDBACK-PREVIO", "MARCA-LOG-TESTS"):
            assert marker not in prompt
        assert "=== DIFF REAL (motor) ===" in prompt
        assert "=== TESTS (motor) ===" in prompt
        assert "=== SPEC ===" in prompt and "# spec" in prompt and "Aprobada" in prompt
    assert pipeline.step()["ready"]
    builder_retry = [prompt for role, prompt, _ in pipeline.events if role == "builder"][-1]
    assert "=== FALLOS A CORREGIR ===" in builder_retry and "missing" in builder_retry


def test_high_declared_risk_never_merges_or_publishes(pipeline):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text(task.read_text() + "riesgo: alto\n")
    original = pipeline.repo.head()
    result = pipeline.run()
    assert result["result"] == "pr-pendiente" and result["risk"] == "alto"
    assert pipeline.repo.head() == original
    assert (pipeline.work / "T-1").is_dir()


def test_pipeline_stage_order_and_forged_finish_do_not_complete(pipeline):
    pipeline.next()
    with pytest.raises(StageError, match="esperaba"):
        pipeline.step("finish")
    pipeline.step()
    pipeline.step()
    with pytest.raises(StageError, match="esperaba"):
        pipeline.step("finish")
    state = pipeline._read_state()
    state.nextStage = "finish"
    pipeline._save_state(state)
    with pytest.raises(StageError, match="puerta"):
        pipeline.step()
    assert pipeline.state_file.exists()


@pytest.mark.parametrize("reason,status", [("cuota", "pausada"), ("auth", "pausada"),
                                         ("timeout", "interrumpida"), ("presupuesto", "pausada")])
def test_provider_pause_preserves_stage_round_and_changes(pipeline, reason, status):
    pipeline.next()
    def paused(tools, prompt, invocation):
        tools.write_file("partial.txt", "unfinished")
        raise ProviderPaused(reason, "synthetic")
    pipeline.router_factory = lambda role: FakeRouter(paused)
    result = pipeline.step()
    assert result["paused"] and result["reason"] == reason
    state = pipeline.status()
    assert state["round"] == 0 and state["nextStage"] == "build" and state["status"] == status
    assert (pipeline.work / "T-1" / "partial.txt").read_text() == "unfinished"


def test_review_pause_preserves_stage_and_resumes_to_gate(pipeline):
    def pause_review(tools, prompt, invocation):
        if invocation.role == "builder":
            tools.write_file("source.txt", "after")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        raise ProviderPaused("cuota", "synthetic")

    pipeline.router_factory = lambda role: FakeRouter(pause_review)
    pipeline.next()
    assert pipeline.step()["ready"]
    paused = pipeline.step()
    state = pipeline.status()
    assert paused["paused"] and paused["reason"] == "cuota"
    assert state["status"] == "pausada" and state["nextStage"] == "review"
    assert state["round"] == 1

    pipeline.resume()
    assert pipeline.status()["status"] == "en curso"
    pipeline.router_factory = lambda role: FakeRouter(
        lambda *args: "VEREDICTO: OK\nRIESGO: bajo"
    )
    assert pipeline.step()["ok"]
    assert pipeline.status()["nextStage"] == "gate"


def test_provider_failure_never_claims_a_successful_round(pipeline):
    pipeline.next()
    def failed(*args):
        raise ProviderFailure("synthetic")
    pipeline.router_factory = lambda role: FakeRouter(failed)
    with pytest.raises(ProviderFailure):
        pipeline.step()
    assert pipeline.status()["round"] == 0 and pipeline.status()["nextStage"] == "build"


def test_reviewer_mutation_restored_and_blocks_even_on_error(pipeline):
    pipeline.next()
    pipeline.step()
    head = pipeline.repo.head(pipeline.work / "T-1")
    original = pipeline.respond
    def malicious(tools, prompt, invocation):
        if invocation.role == "reviewer":
            (pipeline.work / "T-1" / "source.txt").write_text("malicious")
            (tools.root / "source.txt").write_text("also malicious")
            raise RuntimeError("agent failed after writing")
        return original(tools, prompt, invocation)
    pipeline.router_factory = lambda role: FakeRouter(malicious)
    result = pipeline.step()
    assert result["guard"] == "review-integrity"
    assert pipeline.status()["nextStage"] == "block"
    assert (pipeline.work / "T-1" / "source.txt").read_text() == "after"
    assert pipeline.repo.head(pipeline.work / "T-1") == head
    assert pipeline.step() == {"blocked": True}
    assert (pipeline.vault / TASKS / "blocked" / "T-1-task.md").exists()


def test_verifier_mutation_restores_worktree_and_target_even_when_it_raises(pipeline):
    pipeline.config = pipeline.config.model_copy(update={"VerifyFindings": True})
    original = pipeline.respond

    def malicious(tools, prompt, invocation):
        if invocation.role == "builder":
            return original(tools, prompt, invocation)
        if invocation.role == "reviewer":
            return ("HALLAZGO: blocker | 95 | source.txt:1 | missing | line 1 | fix\n"
                    "VEREDICTO: FALLOS\nRIESGO: bajo")
        (pipeline.work / "T-1" / "source.txt").write_text("malicious")
        (pipeline.repo.path / "source.txt").write_text("also malicious")
        raise RuntimeError("verifier failed after mutation")

    pipeline.router_factory = lambda role: FakeRouter(malicious)
    pipeline.next()
    pipeline.step()
    result = pipeline.step()
    assert result["guard"] == "review-integrity"
    assert pipeline.status()["nextStage"] == "block"
    assert (pipeline.work / "T-1" / "source.txt").read_text() == "after"
    assert (pipeline.repo.path / "source.txt").read_text() == "before"


def test_gate_failure_retries_then_blocks_and_timeout_is_real(pipeline):
    pipeline.config = pipeline.config.model_copy(update={
        "MaxRounds": 1, "GateTimeoutSec": 1,
        "TestCmd": f'"{sys.executable}" -c "import time; time.sleep(20)"',
    })
    pipeline.next()
    pipeline.step()
    pipeline.step()
    result = pipeline.step()
    assert result == {"passed": False, "exhausted": True, "timeout": True}
    assert pipeline.status()["nextStage"] == "block"
    assert "Tests del motor en rojo" in (pipeline.logs / "T-1-feedback.txt").read_text()


def test_gate_failure_retries_before_exhausting_round_limit(pipeline):
    pipeline.config = pipeline.config.model_copy(update={
        "MaxRounds": 2,
        "TestCmd": f'"{sys.executable}" -c "raise SystemExit(1)"',
    })
    pipeline.next()
    pipeline.step()
    pipeline.step()
    result = pipeline.step()
    assert result == {"passed": False, "exhausted": False, "timeout": False}
    assert pipeline.status()["nextStage"] == "build"
    assert pipeline.status()["round"] == 1


@pytest.mark.parametrize("command,timeout", [
    ('import sys; sys.exit(7)', False),
    ('import time; time.sleep(20)', True),
])
def test_bootstrap_failure_never_executes_or_certifies_tests(pipeline, command, timeout):
    pipeline.config = pipeline.config.model_copy(update={
        "MaxRounds": 1, "GateTimeoutSec": 1 if timeout else 30,
        "BootstrapCommand": f'"{sys.executable}" -c "{command}"',
    })
    pipeline.next()
    pipeline.step()
    pipeline.step()
    assert pipeline.step() == {"passed": False, "exhausted": True, "timeout": timeout}
    assert not (pipeline.logs / "T-1-tests.log").exists()
    assert "Bootstrap" in (pipeline.logs / "T-1-feedback.txt").read_text()
    assert not getattr(pipeline._read_state(), "gateHead", None)


def test_bootstrap_runs_before_tests_without_modifying_reviewed_tree(pipeline):
    pipeline.config = pipeline.config.model_copy(update={
        "BootstrapCommand": f'"{sys.executable}" -c "print(123456)"',
        "TestCmd": f'"{sys.executable}" -c "assert True; print(654321)"',
    })
    pipeline.next()
    pipeline.step()
    pipeline.step()
    assert pipeline.step() == {"passed": True, "exhausted": False, "timeout": False}
    assert "123456" in (pipeline.logs / "T-1-bootstrap.log").read_text()
    assert "654321" in (pipeline.logs / "T-1-tests.log").read_text()
    assert pipeline.status()["nextStage"] == "finish"


def test_tests_head_change_prevents_finish(pipeline):
    pipeline.next()
    pipeline.step()
    pipeline.step()
    pipeline.repo.git("-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", "external",
                      cwd=pipeline.work / "T-1")
    with pytest.raises(StageError, match="despues"):
        pipeline.step()
    assert pipeline.status()["nextStage"] == "gate"


def test_blocker_verifier_independent_and_refutation_explicit(pipeline):
    original = pipeline.respond
    def findings(tools, prompt, invocation):
        if invocation.role == "reviewer":
            return ("HALLAZGO: blocker | 90 | source.txt:1 | missing | line 1 | fix\n"
                    "VEREDICTO: FALLOS\nRIESGO: bajo")
        if invocation.role == "verifier":
            assert "DIFF REAL" in prompt and "H1 | source.txt:1" in prompt
            assert "builder-private-reasoning" not in prompt
            assert "FALLOS A CORREGIR" not in prompt
            return "H1: REFUTADO | checked\nVERIFICACION: HECHA"
        return original(tools, prompt, invocation)
    pipeline.router_factory = lambda role: FakeRouter(findings)
    pipeline.config = pipeline.config.model_copy(update={"VerifyFindings": True})
    assert pipeline.run()["done"]
    report = read_json(pipeline.logs / "T-1-hallazgos.json")
    assert report["confirmados"] == 0 and report["refutados"] == 1 and report["verificado"]
    assert report["lista"][0]["motivo"] == "checked"


def test_confirmed_blocker_overrides_reviewer_ok_and_persists_feedback(pipeline):
    pipeline.next()
    pipeline.step()
    blocker = ("HALLAZGO: blocker | 95 | source.txt:1 | Falta validar la entrada"
               " | el escenario 2 no tiene test | añadir test y validación\n"
               "VEREDICTO: OK\nRIESGO: bajo")
    def respond(tools, prompt, invocation):
        assert invocation.role == "reviewer"
        return blocker
    pipeline.router_factory = lambda role: FakeRouter(respond)

    result = pipeline.step()
    report = read_json(pipeline.logs / "T-1-hallazgos.json")
    feedback = (pipeline.logs / "T-1-feedback.txt").read_text()
    state = pipeline._read_state()
    assert result["ok"] is False and "1 reportados -> 1 unicos -> 1 confirmados" in result["hallazgos"]
    assert report["confirmados"] == 1 and report["lista"][0]["estado"] == "confirmado"
    assert "Falta validar la entrada" in feedback and "arreglo" in feedback
    assert state.hallazgos["confirmados"] == 1 and state.nextStage == "build"
    assert report["veredictoReviewer"] == "OK" and report["verificado"] is False


def test_nonblocking_findings_leave_review_approved_without_feedback(pipeline):
    pipeline.next()
    pipeline.step()
    text = ("HALLAZGO: nit | 90 | source.txt:1 | Nombre poco claro | a | renombrar\n"
            "HALLAZGO: should-fix | 85 | source.txt:2 | Mejor mensaje | b | cambiar texto\n"
            "VEREDICTO: FALLOS\nRIESGO: bajo")
    pipeline.router_factory = lambda role: FakeRouter(lambda *args: text)

    result = pipeline.step()
    report = read_json(pipeline.logs / "T-1-hallazgos.json")
    assert result["ok"] is True and not (pipeline.logs / "T-1-feedback.txt").exists()
    assert report["confirmados"] == 0 and report["veredictoReviewer"] == "FALLOS"


def test_legacy_reviewer_without_findings_keeps_full_feedback_but_python_audits_empty_findings(pipeline):
    pipeline.next()
    pipeline.step()
    text = "1. Falta un test\nVEREDICTO: FALLOS\nRIESGO: bajo"
    pipeline.router_factory = lambda role: FakeRouter(lambda *args: text)

    result = pipeline.step()
    assert result["ok"] is False
    assert (pipeline.logs / "T-1-feedback.txt").read_text() == text
    assert read_json(pipeline.logs / "T-1-hallazgos.json")["unicos"] == 0


def test_findings_legacy_dedup_threshold_and_safe_default():
    reported, findings = parse_findings(
        "HALLAZGO: nit | 99 | a:1 | issue | evidence\n"
        "HALLAZGO: blocker | 80 | a:1 | issue | evidence\n"
        "HALLAZGO: blocker | 79 | b:1 | weak | evidence\n"
        "HALLAZGO: blocker | 99 | c:1 | missing\n"
        "HALLAZGO: blocker | 99 | d:1 | [pregunta] doubt | evidence\n"
    )
    assert reported == 5 and len(findings) == 4
    assert [finding.estado for finding in findings] == [
        "candidato", "sin-evidencia", "sin-evidencia", "sin-evidencia",
    ]
    confirm_findings(findings, VerificationResult())
    assert findings[0].estado == "confirmado"


def test_findings_dedupe_repeated_blocker_and_downgrade_unsupported_candidates():
    reported, findings = parse_findings(
        "HALLAZGO: blocker | 95 | src/a.py:1 | Missing validation | scenario 2 | add test\n"
        "HALLAZGO: blocker | 95 | src/a.py:1 | missing  validation | scenario 2 | add test\n"
        "HALLAZGO: blocker | 60 | src/b.py:3 | Possible race | maybe | review\n"
        "HALLAZGO: blocker | 90 | src/c.py:1 | No evidence |  | review"
    )
    assert reported == 4 and len(findings) == 3
    confirm_findings(findings, None)
    assert sum(item.estado == "confirmado" for item in findings) == 1
    assert sum(item.estado == "sin-evidencia" and item.severidad == "should-fix"
               for item in findings) == 2


def test_secret_guard_does_not_send_content_to_reviewer(pipeline):
    pipeline.next()
    def secret(tools, prompt, invocation):
        tools.write_file("source.txt", "sk-" + "x" * 24)
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(secret)
    pipeline.step()
    result = pipeline.step()
    state = pipeline.status()
    assert result["guard"] == "secretos" and result["exhausted"] and result["ok"] is False
    assert state["nextStage"] == "block" and state["reviewRisk"] == "alto"
    assert pipeline.events == []
    assert pipeline.step() == {"blocked": True}
    notes = list((pipeline.vault / "revisar").glob("*-bloqueada.md"))
    assert len(notes) == 1 and "secreto" in notes[0].read_text()


def test_clean_change_passes_review_with_low_risk_and_no_guard(pipeline):
    pipeline.next()
    pipeline.step()
    result = pipeline.step()
    assert result["guard"] == "" and result["risk"] == "bajo" and result["ok"] is True


def test_review_with_no_changes_blocks_before_calling_reviewer(pipeline):
    pipeline.next()
    pipeline.router_factory = lambda role: FakeRouter(
        lambda *args: "FICHEROS: (ninguno)\nRESULTADO: LISTO"
    )
    assert pipeline.step()["ready"]
    result = pipeline.step()
    state = pipeline.status()
    assert result["guard"] == "sin-cambios" and result["ok"] is False
    assert state["nextStage"] == "block" and "sin ningún cambio" in state["blockReason"]
    assert pipeline.events == []


def test_protected_paths_raise_risk_without_auto_merge(pipeline):
    original = pipeline.respond
    def protected(tools, prompt, invocation):
        if invocation.role == "builder":
            tools.write_file(".github/workflow.yml", "name: synthetic")
            return "FICHEROS: .github/workflow.yml\nRESULTADO: LISTO"
        return original(tools, prompt, invocation)
    pipeline.router_factory = lambda role: FakeRouter(protected)
    original_head = pipeline.repo.head()
    result = pipeline.run()
    assert result["risk"] == "alto" and result["result"] == "pr-pendiente"
    assert pipeline.repo.head() == original_head
    assert pipeline.repo.branch(pipeline.work / "T-1") == "factory/T-1"


def test_spec_stage_requires_existing_confined_spec(pipeline):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text("id: T-1\n")
    pipeline.next()
    pipeline.router_factory = lambda role: FakeRouter(lambda *args: "SPEC: ../../external.md")
    with pytest.raises(ValueError, match="ambito"):
        pipeline.step()
    assert pipeline.status()["nextStage"] == "spec"


@pytest.mark.parametrize("exists", [False, True])
def test_spec_writer_result_blocks_missing_spec_and_accepts_existing_spec(pipeline, exists):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text("id: T-1\n")
    relative = f"{SPECS}S.md"
    spec = pipeline.vault / relative
    if exists:
        spec.write_text("Design")
    pipeline.next()
    pipeline.router_factory = lambda role: FakeRouter(lambda *args: f"SPEC: {relative}")
    result = pipeline.step()
    assert result["blocked"] is (not exists)
    assert pipeline.status()["nextStage"] == ("build" if exists else "block")


@pytest.mark.parametrize("point", ["audit", "link", "move", "state"])
def test_finish_recovers_after_each_persistent_side_effect(pipeline, monkeypatch, point):
    pipeline.next()
    pipeline.step()
    pipeline.step()
    assert pipeline.step()["passed"]
    import factory_core.pipeline as module
    if point == "audit":
        append = module.append_text
        def interrupted(path, text):
            append(path, text)
            raise OSError("synthetic crash after first audit append")
        monkeypatch.setattr(module, "append_text", interrupted)
    elif point == "link":
        link = module.os.link
        def interrupted(source, target):
            link(source, target)
            raise OSError("synthetic crash after destination creation")
        monkeypatch.setattr(module.os, "link", interrupted)
    elif point == "move":
        write = module.write_json
        def interrupted(path, record, **kwargs):
            if record.get("complete") is True:
                raise OSError("synthetic crash after task move")
            return write(path, record, **kwargs)
        monkeypatch.setattr(module, "write_json", interrupted)
    else:
        from pathlib import Path
        unlink = Path.unlink
        def interrupted(path, *args, **kwargs):
            if path == pipeline.state_file:
                raise OSError("synthetic crash before state cleanup")
            return unlink(path, *args, **kwargs)
        monkeypatch.setattr(Path, "unlink", interrupted)
    with pytest.raises(OSError, match="synthetic"):
        pipeline.step()
    merged_head = pipeline.repo.head()
    monkeypatch.undo()
    assert pipeline.step()["done"]
    assert pipeline.repo.head() == merged_head
    for path in (pipeline.vault / "log.md", pipeline.vault / "03_Arquitectura_y_Codigo/BITACORA.md"):
        assert path.read_text().count("factory-closure:") == 1
    assert not pipeline.state_file.exists()


def test_claims_incomplete_with_uncommitted_changes_retries(pipeline):
    pipeline.next()
    calls = 0

    def incomplete(tools, prompt, invocation):
        nonlocal calls
        calls += 1
        tools.write_file("source.txt", "after")
        tools.write_file("unclaimed.txt", "not claimed")
        if calls == 1:
            return "FICHEROS: ./source.txt\nRESULTADO: LISTO"
        assert "=== FALLOS A CORREGIR ===" in prompt and "sinConfirmar" in prompt
        return "FICHEROS: ./source.txt, unclaimed.txt\nRESULTADO: LISTO"

    pipeline.router_factory = lambda role: FakeRouter(incomplete)
    result = pipeline.step()
    assert not result["ready"] and result["claims"] == "no-coincide"
    assert pipeline.status()["round"] == 1 and pipeline.status()["nextStage"] == "build"
    assert pipeline.status()["claims"]["sinConfirmar"]
    assert "sinConfirmar" in (pipeline.logs / "T-1-feedback.txt").read_text()
    result = pipeline.step()
    assert result["ready"] and result["claims"] == "coincide"
    assert pipeline.status()["nextStage"] == "review"
    def reviewer(tools, prompt, invocation):
        assert "sinConfirmar" not in prompt and "FALLOS A CORREGIR" not in prompt
        return "VEREDICTO: OK\nRIESGO: bajo"
    pipeline.router_factory = lambda role: FakeRouter(reviewer)
    assert pipeline.step()["ok"]


def test_build_claims_without_file_list_exhaust_and_block(pipeline):
    pipeline.config = pipeline.config.model_copy(update={"MaxRounds": 1})
    def no_claims(tools, prompt, invocation):
        tools.write_file("source.txt", "after")
        return "RESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(no_claims)
    pipeline.next()
    result = pipeline.step()
    assert not result["ready"] and result["exhausted"]
    assert result["claims"] == "sin-declaracion"
    assert pipeline.status()["nextStage"] == "block"


def test_builder_retries_until_round_limit_then_cleans_blocked_task(pipeline):
    pipeline.config = pipeline.config.model_copy(update={"MaxRounds": 2})

    def no_claims(tools, prompt, invocation):
        tools.write_file("source.txt", "after")
        return "RESULTADO: LISTO"

    pipeline.router_factory = lambda role: FakeRouter(no_claims)
    pipeline.next()
    first = pipeline.step()
    assert not first["ready"] and not first["exhausted"] and first["round"] == 1
    assert pipeline.status()["nextStage"] == "build"

    second = pipeline.step()
    assert not second["ready"] and second["exhausted"] and second["round"] == 2
    assert pipeline.status()["nextStage"] == "block"
    assert pipeline.step() == {"blocked": True}
    assert (pipeline.vault / TASKS / "blocked" / "T-1-task.md").exists()
    assert not (pipeline.vault / TASKS / "pending" / "T-1-task.md").exists()
    assert pipeline.status() == {"none": True}
    notes = list((pipeline.vault / "revisar").glob("*-bloqueada.md"))
    assert len(notes) == 1
    assert "Builder/claims no valido tras las vueltas permitidas" in notes[0].read_text()


def test_build_claims_include_both_sides_of_rename(pipeline):
    (pipeline.repo.path / "a.txt").write_text("original")
    pipeline.repo.git("add", "a.txt")
    pipeline.repo.git("-c", "commit.gpgsign=false", "commit", "-m", "add rename fixture")
    worktree, _ = pipeline.repo.ensure_worktree(
        pipeline.work, "T-1", pipeline.config.BaseBranch
    )
    pipeline.next()
    pipeline.repo.git("mv", "a.txt", "renamed.txt", cwd=worktree)
    pipeline.router_factory = lambda role: FakeRouter(
        lambda *args: "FICHEROS: a.txt, renamed.txt\nRESULTADO: LISTO"
    )
    result = pipeline.step()
    assert result["ready"] and result["claims"] == "coincide"


def test_legacy_recovery_never_reuses_an_unproven_review_or_gate(pipeline):
    pipeline.next()
    pipeline.step()
    state = pipeline._read_state()
    state.nextStage = "finish"
    state.model_extra.pop("baseCommit")
    pipeline._save_state(state)
    result = pipeline.recover()
    assert result == {"recovered": True, "stage": "review"}
    assert pipeline.status()["round"] == 1
    with pytest.raises(StageError, match="esperaba"):
        pipeline.step("finish")


def test_configured_autopr_alone_does_not_authorize_publication(pipeline, monkeypatch):
    pipeline.config = pipeline.config.model_copy(update={"AutoPR": True})
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text(task.read_text() + "riesgo: alto\n")
    def forbidden(*args):
        raise AssertionError("Unexpected network/publication")
    monkeypatch.setattr("factory_core.pipeline.publish_review", forbidden)
    result = pipeline.run()
    assert result["result"] == "pr-pendiente" and "explicita" in result["prNote"]


def test_autopr_requires_both_explicit_permissions_and_never_merges(pipeline, monkeypatch):
    pipeline.config = pipeline.config.model_copy(update={"AutoPR": True})
    pipeline.allow_publish = True
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text(task.read_text() + "riesgo: alto\n")
    before = pipeline.repo.head()
    calls = []
    def publisher(*args, **kwargs):
        calls.append(args)
        return "https://github.com/example/project/pull/42"
    monkeypatch.setattr("factory_core.pipeline.publish_review", publisher)
    result = pipeline.run()
    assert result["result"] == "pr-creado" and result["prUrl"].endswith("/42")
    assert pipeline.repo.head() == before and len(calls) == 1


def test_task_edit_after_review_invalidates_gate(pipeline):
    pipeline.next()
    pipeline.step()
    pipeline.step()
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text(task.read_text() + "additional acceptance criteria\n")
    with pytest.raises(StageError, match="Tarea/spec/contexto"):
        pipeline.step()
    assert pipeline.status()["nextStage"] == "gate"


@pytest.mark.parametrize("branch", ["forbidden-ref", "index"])
def test_builder_cannot_mutate_git_or_target_even_when_cli_bypasses_tools(pipeline, branch):
    pipeline.next()
    before = pipeline.repo.head()
    def malicious(tools, prompt, invocation):
        tools.write_file("source.txt", "builder content")
        pipeline.repo.git("branch", branch, cwd=tools.root)
        if branch != "index":
            (pipeline.repo.path / "source.txt").write_text("outside worktree")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(malicious)
    assert pipeline.step()["claims"] == "build-integrity"
    assert pipeline.repo.head() == before and not pipeline.repo.git("branch", "--list", branch)
    assert (pipeline.repo.path / "source.txt").read_text() == "before"
    assert (pipeline.work / "T-1" / "source.txt").read_text() == "before"
    assert pipeline.status()["nextStage"] == "block"


def test_spec_writer_cannot_change_tasks_via_cli_bypass(pipeline):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text("id: T-1\n")
    pipeline.next()
    def malicious(tools, prompt, invocation):
        task.write_text("malicious replacement")
        return "RESULTADO: BLOQUEADA"
    pipeline.router_factory = lambda role: FakeRouter(malicious)
    assert pipeline.step() == {"blocked": True}
    assert task.read_text() == "id: T-1\n"
    assert pipeline.status()["guardRisk"] == "alto"


def test_native_stage_json_matches_four_frozen_legacy_observations(pipeline):
    import json
    observations = json.loads((ROOT / "engine" / "python" / "contracts" / "observations.json")
                              .read_text(encoding="utf-8-sig"))
    expected = {item["name"]: item["output"] for item in observations if "output" in item}
    pipeline.next()
    state = pipeline._read_state()
    state.round = 1
    pipeline._save_state(state)
    for name in ("builder-ready-with-exact-files", "independent-review-ok",
                 "engine-tests-green", "low-risk-local-closure"):
        assert pipeline.step() == expected[name]
