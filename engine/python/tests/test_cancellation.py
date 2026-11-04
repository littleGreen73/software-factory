import asyncio
import json
import threading
import sys

import pytest
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

from factory_core.budget import BudgetLedger
from factory_core.core import Core
from factory_core.models import Configuration
from factory_core.prompts import Prompt
from factory_core.providers import Invocation, ProviderConfig, ProviderPaused, invoke_api, invoke_cli
from factory_core.selection import TASKS
from factory_core.storage import file_lock
from factory_core.tools import WorkspaceTools
from test_pipeline import pipeline, FakeRouter

pytestmark = pytest.mark.usefixtures("no_external_network")


def invocation(tmp_path, cancelled):
    return Invocation(BudgetLedger(tmp_path), Configuration(), "T-1", "reviewer",
                      Prompt("Read only", "1.0.0", "a" * 64), "test",
                      tmp_path / "usage.jsonl", cancelled=cancelled)


def test_cancel_before_reserve_never_calls_model_or_spends(tmp_path):
    call = invocation(tmp_path, lambda: True)
    with pytest.raises(ProviderPaused) as stopped:
        call.reserve()
    assert stopped.value.reason == "cancelado"
    assert not (tmp_path / "budget.json").exists()
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                               WorkspaceTools(tmp_path, "reviewer"), "data", call,
                               model=FunctionModel(lambda *args: pytest.fail("No model call"))))
    assert caught.value.reason == "cancelado"


def test_cancel_inflight_api_reaps_await_and_preserves_unknown_usage(tmp_path):
    cancelled = threading.Event()
    finished = []
    async def fake(messages, info):
        cancelled.set()
        try:
            await asyncio.sleep(60)
        finally:
            finished.append(True)
        return ModelResponse(parts=[TextPart("must not be accepted")])
    call = invocation(tmp_path, cancelled.is_set)
    with pytest.raises(ProviderPaused) as caught:
        asyncio.run(invoke_api(ProviderConfig(kind="openai-api", model="fake", timeout=30),
                               WorkspaceTools(tmp_path, "reviewer"), "data", call, model=FunctionModel(fake)))
    assert caught.value.reason == "cancelado" and finished == [True]
    budget = call.ledger.read()
    assert budget.total.calls == budget.total.unknown == 1 and not budget.pending
    usage = json.loads(call.usage_file.read_text())
    assert usage["costUSD"] is None and not usage["timedOut"]


def test_cancelled_api_has_no_background_watcher_on_normal_success(tmp_path):
    async def check():
        call = invocation(tmp_path, lambda: False)
        result = await invoke_api(ProviderConfig(kind="openai-api", model="fake"),
                                  WorkspaceTools(tmp_path, "reviewer"), "data", call,
                                  model=FunctionModel(lambda *args: ModelResponse(parts=[TextPart("ok")])))
        assert result == "ok"
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task() and not task.done()]
    asyncio.run(check())


def test_cancel_inflight_cli_reaps_own_process_and_accounts_attempt(tmp_path, monkeypatch):
    marker = tmp_path / "started"
    monkeypatch.setattr("factory_core.providers.cli_arguments", lambda *args: [
        sys.executable, "-c",
        f"from pathlib import Path; import time; Path({str(marker)!r}).write_text('started'); time.sleep(60)",
    ])
    call = invocation(tmp_path, marker.exists)
    with pytest.raises(ProviderPaused) as caught:
        invoke_cli(ProviderConfig(kind="claude", model="fake", timeout=30),
                   WorkspaceTools(tmp_path, "reviewer"), "data", call)
    assert caught.value.reason == "cancelado"
    budget = call.ledger.read()
    assert budget.total.calls == budget.total.unknown == 1 and not budget.pending
    assert not json.loads(call.usage_file.read_text())["timedOut"]


def test_cancel_at_stage_boundary_preserves_task_and_does_not_invoke_provider(pipeline):
    pipeline.next()
    pipeline.cancelled = lambda: True
    result = pipeline.step()
    assert result["paused"] and result["reason"] == "cancelado"
    assert pipeline.status()["nextStage"] == "build"
    assert pipeline.status()["status"] == "pausada"
    assert not pipeline.events
    assert (pipeline.vault / TASKS / "pending" / "T-1-task.md").exists()


def test_cancellation_inside_builder_unwinds_snapshot_before_pausing(pipeline):
    cancelled = threading.Event()
    pipeline.cancelled = cancelled.is_set
    original = pipeline.repo.head()
    def respond(tools, text, call):
        assert call.cancelled is not None and not call.cancelled()
        (pipeline.repo.path / "source.txt").write_text("forbidden target edit")
        cancelled.set()
        call.check_cancelled()
    pipeline.router_factory = lambda role: FakeRouter(respond)
    pipeline.next()
    result = pipeline.step()
    assert result["claims"] == "build-integrity" and result["exhausted"]
    assert (pipeline.repo.path / "source.txt").read_text() == "before"
    assert pipeline.repo.head() == original
    assert pipeline.status()["nextStage"] == "block"
    assert pipeline.status()["guardRisk"] == "alto"


def test_cancelled_builder_does_not_commit_or_advance_allowed_edits(pipeline):
    cancelled = threading.Event()
    pipeline.cancelled = cancelled.is_set
    def respond(tools, text, call):
        tools.write_file("source.txt", "unfinished work")
        cancelled.set()
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    pipeline.router_factory = lambda role: FakeRouter(respond)
    pipeline.next()
    result = pipeline.step()
    assert result["paused"] and result["reason"] == "cancelado"
    state = pipeline.status()
    assert state["nextStage"] == "build" and state["round"] == 0
    assert pipeline.repo.head(pipeline.work / "T-1") == pipeline.repo.head()
    assert (pipeline.work / "T-1" / "source.txt").read_text() == "unfinished work"


def test_cancel_before_selection_does_not_create_state_or_worktree(pipeline):
    pipeline.cancelled = lambda: True
    with pytest.raises(ProviderPaused) as caught:
        pipeline.run()
    assert caught.value.reason == "cancelado"
    assert not pipeline.state_file.exists() and not pipeline.work.exists()


def test_cancel_during_tests_keeps_review_but_never_certifies_gate(pipeline):
    import subprocess
    marker = pipeline.project / "tests-started"
    command = subprocess.list2cmdline([
        sys.executable, "-c",
        f"from pathlib import Path; import time; Path({str(marker)!r}).write_text('started'); time.sleep(60)",
    ])
    pipeline.config.TestCmd = command
    pipeline.next()
    pipeline.step()
    pipeline.step()
    assert pipeline.status()["nextStage"] == "gate"
    pipeline.cancelled = marker.exists
    result = pipeline.step()
    assert result["paused"] and result["reason"] == "cancelado"
    state = pipeline.status()
    assert state["nextStage"] == "gate" and state["status"] == "pausada"
    assert state.get("gateHead") is None


@pytest.mark.parametrize("lock_name", ["global-run.lock", "state.lock"])
def test_cancel_while_waiting_for_lock_never_acquires_or_mutates(tmp_path, lock_name):
    cancelled = threading.Event()
    def check():
        if cancelled.is_set():
            raise ProviderPaused("cancelado", "Synthetic stop")
    core = Core(tmp_path / "engine", tmp_path / "project", tmp_path / "vault",
                Configuration(), "test", operation_check=check)
    owner = core.engine if lock_name == "global-run.lock" else core.project
    with file_lock(owner / ".factory" / lock_name):
        timer = threading.Timer(0.15, cancelled.set)
        timer.start()
        try:
            with pytest.raises(ProviderPaused) as caught, core.operation():
                pytest.fail("Must not enter locked operation")
            assert caught.value.reason == "cancelado"
        finally:
            timer.cancel()
            timer.join()
    assert not core.state_file.exists()
    cancelled.clear()
    with core.operation():
        assert core.status() == {"none": True}


def test_body_timeout_is_not_retried_as_lock_contention(tmp_path):
    checks, entries = [], []
    core = Core(tmp_path / "engine", tmp_path / "project", tmp_path / "vault",
                Configuration(), "test", operation_check=lambda: checks.append(True))
    with pytest.raises(TimeoutError, match="body"), core.operation():
        entries.append(True)
        raise TimeoutError("body")
    assert entries == [True] and len(checks) == 4
    with core.operation():
        assert core.status() == {"none": True}
