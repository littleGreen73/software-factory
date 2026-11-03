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
    original = pipeline.repo.head()
    result = pipeline.run()
    assert result.get("done") and result["result"] == "merge", result
    assert pipeline.repo.head() != original
    assert (pipeline.repo.path / "source.txt").read_text() == "after"
    assert pipeline.status() == {"none": True}
    assert (pipeline.vault / TASKS / "done" / "T-1-task.md").exists()
    assert "tests motor OK" in (pipeline.vault / "log.md").read_text()
    assert [event[0] for event in pipeline.events] == ["builder", "reviewer"]
    assert (pipeline.logs / "T-1-tests.log").exists()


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
            return "H1: REFUTADO | checked\nVERIFICACION: HECHA"
        return original(tools, prompt, invocation)
    pipeline.router_factory = lambda role: FakeRouter(findings)
    pipeline.config = pipeline.config.model_copy(update={"VerifyFindings": True})
    assert pipeline.run()["done"]
    report = read_json(pipeline.logs / "T-1-hallazgos.json")
    assert report["confirmados"] == 0 and report["refutados"] == 1 and report["verificado"]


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


def test_secret_guard_does_not_send_content_to_reviewer(pipeline):
    pipeline.next()
    def secret(tools, prompt, invocation):
        tools.write_file("source.txt", "sk-" + "x" * 24)
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(secret)
    pipeline.step()
    assert pipeline.step()["guard"] == "secretos"
    assert pipeline.status()["nextStage"] == "block"
    assert pipeline.events == []


def test_protected_paths_raise_risk_without_auto_merge(pipeline):
    original = pipeline.respond
    def protected(tools, prompt, invocation):
        if invocation.role == "builder":
            tools.write_file(".github/workflow.yml", "name: synthetic")
            return "FICHEROS: .github/workflow.yml\nRESULTADO: LISTO"
        return original(tools, prompt, invocation)
    pipeline.router_factory = lambda role: FakeRouter(protected)
    assert pipeline.run()["risk"] == "alto"


def test_spec_stage_requires_existing_confined_spec(pipeline):
    task = pipeline.vault / TASKS / "pending" / "T-1-task.md"
    task.write_text("id: T-1\n")
    pipeline.next()
    pipeline.router_factory = lambda role: FakeRouter(lambda *args: "SPEC: ../../external.md")
    with pytest.raises(ValueError, match="ambito"):
        pipeline.step()
    assert pipeline.status()["nextStage"] == "spec"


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
    def incomplete(tools, prompt, invocation):
        tools.write_file("source.txt", "after")
        tools.write_file("unclaimed.txt", "not claimed")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(incomplete)
    result = pipeline.step()
    assert not result["ready"] and result["claims"] == "no-coincide"
    assert pipeline.status()["round"] == 1 and pipeline.status()["nextStage"] == "build"
    assert pipeline.status()["claims"]["sinConfirmar"]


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
    def publisher(*args):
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
