import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from factory_core.budget import BudgetExceeded, BudgetLedger
from factory_core.models import Configuration
from factory_core.storage import file_lock
from factory_p0.inventory import ROOT
from core_process import run_local


def test_budget_replays_legacy_caps_retries_unknown_and_chat(tmp_path):
    ledger = BudgetLedger(tmp_path)
    config = Configuration(MaxCallsPerTask=2, MaxCallsPerProject=3)
    ledger.complete(ledger.reserve(config, "T-1"), 0.1)
    ledger.complete(ledger.reserve(config, "T-1"), None)
    with pytest.raises(BudgetExceeded, match="llamadas"):
        ledger.reserve(config, "T-1")
    ledger.complete(ledger.reserve(config), None)
    with pytest.raises(BudgetExceeded, match="llamadas"):
        ledger.reserve(config, "T-2")
    with pytest.raises(BudgetExceeded, match="desconocido"):
        ledger.reserve(Configuration(MaxCostUSDPerProject=10))
    result = ledger.read()
    assert result.total.model_dump() == {"calls": 3, "costUSD": 0.1, "unknown": 2}
    assert result.tasks["T-1"].calls == 2 and result.pending == {}


def test_crash_reservation_remains_unknown_after_restart(tmp_path):
    ledger = BudgetLedger(tmp_path)
    config = Configuration(MaxCostUSDPerProject=5)
    reservation = ledger.reserve(config, "T-3")
    restarted = BudgetLedger(tmp_path)
    with pytest.raises(BudgetExceeded, match="desconocido"):
        restarted.reserve(config, "T-3")
    assert restarted.read().pending == {reservation: "T-3"}
    assert restarted.read().total.unknown == 1
    assert (tmp_path / "budget.json").read_bytes().startswith(b"{")


def test_task_cost_limit_does_not_block_other_task(tmp_path):
    ledger = BudgetLedger(tmp_path)
    config = Configuration(MaxCostUSDPerTask=0.1)
    ledger.complete(ledger.reserve(config, "T-1"), 0.1)
    with pytest.raises(BudgetExceeded):
        ledger.reserve(config, "T-1")
    reservation = ledger.reserve(config, "T-2")
    ledger.complete(reservation, 0)
    assert ledger.read().total.calls == 2


def test_invalid_budget_configuration_is_rejected_without_state(tmp_path):
    with pytest.raises(ValidationError, match="Limite no valido"):
        BudgetLedger(tmp_path).reserve(Configuration(MaxCallsPerTask=-1), "T-2")
    assert not (tmp_path / "budget.json").exists()


@pytest.mark.parametrize("cost", [-1, float("nan"), float("inf"), True, "0", []])
def test_invalid_measurement_never_clears_reservation(tmp_path, cost):
    ledger = BudgetLedger(tmp_path)
    reservation = ledger.reserve(Configuration(), "T-1")
    before = (tmp_path / "budget.json").read_bytes()
    with pytest.raises(ValueError):
        ledger.complete(reservation, cost)
    assert (tmp_path / "budget.json").read_bytes() == before


def test_duplicate_or_missing_completion_rejected(tmp_path):
    ledger = BudgetLedger(tmp_path)
    reservation = ledger.reserve(Configuration(), "T-1")
    ledger.complete(reservation, 0)
    for value in (reservation, "missing"):
        with pytest.raises(ValueError, match="Reserva"):
            ledger.complete(value, 0)
    assert ledger.read().total.unknown == 0


@pytest.mark.parametrize("content", [
    "{bad", "{}", "[]",
    '{"version":1,"total":{},"tasks":{},"pending":{}}',
    '{"version":1,"total":{"calls":-1,"costUSD":0,"unknown":0},"tasks":{},"pending":{}}',
    '{"version":1,"total":{"calls":1,"costUSD":NaN,"unknown":0},"tasks":{},"pending":{}}',
    '{"version":1,"total":{"calls":1,"costUSD":0,"unknown":0},"tasks":{},"pending":{"x":"T-1"}}',
    '{"version":1,"total":{"calls":true,"costUSD":0,"unknown":0},"tasks":{},"pending":{}}',
    '{"version":1,"total":{"calls":1.5,"costUSD":0,"unknown":0},"tasks":{},"pending":{}}',
    '{"version":true,"total":{"calls":0,"costUSD":0,"unknown":0},"tasks":{},"pending":{}}',
])
def test_corrupt_budget_fails_closed_without_reset(tmp_path, content):
    path = tmp_path / "budget.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises((ValueError, ValidationError)):
        BudgetLedger(tmp_path).reserve(Configuration(), "T-1")
    assert path.read_text(encoding="utf-8") == content


def test_lock_timeout_cannot_authorize_call(tmp_path):
    with file_lock(tmp_path / "budget.lock"):
        with pytest.raises(TimeoutError):
            BudgetLedger(tmp_path, timeout=0.05).reserve(Configuration())
    assert not (tmp_path / "budget.json").exists()


def test_concurrent_reservations_never_exceed_one_call(tmp_path):
    config = Configuration(MaxCallsPerProject=1)
    def reserve(index):
        try:
            BudgetLedger(tmp_path).reserve(config, f"T-{index}")
            return "allowed"
        except BudgetExceeded:
            return "denied"
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(reserve, range(4)))
    assert results.count("allowed") == 1 and results.count("denied") == 3
    assert BudgetLedger(tmp_path).read().total.calls == 1


def test_separate_python_processes_share_budget(tmp_path):
    script = (
        "import sys; from pathlib import Path; "
        "from factory_core.budget import BudgetLedger, BudgetExceeded; "
        "from factory_core.models import Configuration"
        "\ntry:\n BudgetLedger(Path(sys.argv[1])).reserve(Configuration(MaxCallsPerProject=1)); print('allowed')"
        "\nexcept BudgetExceeded: print('denied')"
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT / "engine" / "python" / "src"))
    processes = [subprocess.Popen([sys.executable, "-c", script, str(tmp_path)],
                                 env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
    try:
        outputs = [process.communicate(timeout=30) for process in processes]
        assert all(process.returncode == 0 for process in processes), outputs
        assert sorted(out.strip() for out, _ in outputs) == [b"allowed", b"denied"]
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
    assert BudgetLedger(tmp_path).read().total.calls == 1


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="PS/Python shared ledger")
def test_ps_and_python_can_complete_each_others_reservations(tmp_path):
    ledger = BudgetLedger(tmp_path)
    reservation = ledger.reserve(Configuration(MaxCallsPerProject=2), "T-1")
    script = tmp_path / "interop.ps1"
    script.write_text(
        "param($budgetScript,$ledger,$reservation)\n$ErrorActionPreference='Stop'\n"
        ". $budgetScript\nComplete-AgentBudget $ledger $reservation 0.25\n"
        "$id=Reserve-AgentBudget $ledger @{MaxCallsPerProject=2} 'T-2'\n"
        "Write-Output $id\n", encoding="utf-8",
    )
    result = run_local(["powershell", "-NoProfile", "-NonInteractive", "-File",
                        str(script), str(ROOT / "engine" / "scripts" / "budget.ps1"),
                        str(tmp_path), reservation], tmp_path, timeout=90)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    pending = result.stdout.decode().strip()
    ledger.complete(pending, 0.5)
    value = ledger.read()
    assert value.total.calls == 2 and value.total.costUSD == 0.75
    assert value.total.unknown == 0 and not value.pending
    assert (tmp_path / "budget.json.previous").is_file()
    with pytest.raises(BudgetExceeded):
        ledger.reserve(Configuration(MaxCallsPerProject=2))
