import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from factory_core.core import ActiveTaskError, Core
from factory_core.budget import BudgetExceeded, BudgetLedger
from factory_core.models import Configuration, Usage
from factory_core.selection import TASKS
from factory_core.storage import atomic_write, confined, file_lock, read_json, write_json
from factory_p0.inventory import ROOT
from core_process import run_local


@pytest.fixture
def core(tmp_path):
    engine, project, vault = (tmp_path / name for name in ("engine", "project", "vault"))
    task = vault / TASKS / "pending" / "T-1-x.md"
    task.parent.mkdir(parents=True)
    task.write_text("id: T-1\nriesgo: alto", encoding="utf-8")
    return Core(engine, project, vault, Configuration(), "test")


def test_persistent_selection_pause_and_resume_do_not_erase_work(core):
    assert core.status() == {"none": True}
    assert core.next() == {"empty": False, "id": "T-1", "risk": "alto", "spec": None}
    before = core.state_file.read_bytes()
    with pytest.raises(ActiveTaskError):
        core.next()
    assert core.state_file.read_bytes() == before
    result = core.pause("quota", "limite")
    assert result == dict(paused=True, reason="quota", detail="limite", stage="spec", status="pausada")
    restarted = Core(core.engine, core.project, core.vault, core.config, "new")
    assert restarted.status()["pauseReason"] == "quota"
    resumed = restarted.resume()
    assert resumed["round"] == 0 and resumed["nextStage"] == "spec"
    assert resumed["status"] == "en curso" and resumed["declaredRisk"] == "alto"
    assert resumed["engineVersion"] == "test"
    assert Path(str(core.state_file) + ".previous").is_file()


def test_same_core_operation_reuses_its_lock_but_other_core_cannot(core):
    with core.operation():
        core.next()
        assert core.status()["id"] == "T-1"
        core.pause("quota")
        assert core.resume()["status"] == "en curso"
        with pytest.raises(TimeoutError):
            with file_lock(core.engine / ".factory/global-run.lock", timeout=0.05):
                pytest.fail("External owner entered")
    assert core.status()["id"] == "T-1"


def test_global_queue_waits_then_continues_after_other_owner_releases(core):
    with ThreadPoolExecutor(max_workers=1) as pool:
        with file_lock(core.engine / ".factory" / "global-run.lock"):
            future = pool.submit(core.next)
            time.sleep(0.15)
            assert not future.done()
        assert future.result(timeout=10)["id"] == "T-1"


def test_timeout_keeps_stage_and_round(core):
    core.next()
    assert core.pause("timeout")["status"] == "interrumpida"
    assert core.status()["round"] == 0


def test_quota_pause_persists_and_resume_never_refunds_calls(core):
    core.config = Configuration(MaxCallsPerTask=1)
    core.next()
    reservation = core.reserve_call()
    ledger = BudgetLedger(core.project / ".factory")
    ledger.complete(reservation, None)
    with pytest.raises(BudgetExceeded):
        core.reserve_call()
    assert core.status()["status"] == "pausada"
    assert core.status()["pauseReason"] == "presupuesto"
    with pytest.raises(ActiveTaskError):
        core.reserve_call()
    core.resume()
    with pytest.raises(BudgetExceeded):
        core.reserve_call()
    assert ledger.read().total.calls == 1
    assert core.status()["round"] == 0


def test_no_active_task_cannot_be_resumed_or_paused(core):
    for method in (core.resume, lambda: core.pause("quota")):
        with pytest.raises(ActiveTaskError):
            method()
    assert not core.state_file.exists()


@pytest.mark.parametrize("content", ['{bad', '{}', '{"id":"T-1"}', '{"round":NaN}'])
def test_corrupt_state_is_never_reset(core, content):
    core.state_file.parent.mkdir(parents=True)
    core.state_file.write_text(content, encoding="utf-8")
    with pytest.raises((ValueError, ValidationError)):
        core.next()
    assert core.state_file.read_text(encoding="utf-8") == content


def test_legacy_state_bom_and_metadata_survive_resume(core):
    core.next()
    raw = read_json(core.state_file)
    raw.update(agents={"builder": {"promptHash": "hash"}}, round=2, status="interrumpida")
    core.state_file.write_text(json.dumps(raw), encoding="utf-8-sig")
    assert core.resume()["agents"] == raw["agents"]
    assert core.status()["round"] == 2


def test_empty_queue_never_creates_state(core):
    (core.vault / TASKS / "pending" / "T-1-x.md").unlink()
    assert core.next()["empty"] is True
    assert not core.state_file.exists()


def test_usage_and_audit_append_without_completing_task(core):
    core.next()
    before = core.state_file.read_bytes()
    usage = Usage(ts="now", engineVersion="test", agent="builder", provider="fake",
                  model="fake", promptVersion="1", promptHash="a" * 64, wallMs=0)
    core.record_usage(usage)
    core.record_usage(usage)
    records = (core.project / ".factory" / "usage.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(records) == 2 and json.loads(records[0])["costUSD"] is None
    core.record_event("T-1", "Pausa sintetica, sin certificar cierre.")
    for relative in ("log.md", "03_Arquitectura_y_Codigo/BITACORA.md"):
        assert "Pausa sintetica" in (core.vault / relative).read_text(encoding="utf-8")
    assert core.state_file.read_bytes() == before


@pytest.mark.parametrize("relative", ["../escape", "C:\\outside", "nested/../../escape"])
def test_paths_cannot_escape(tmp_path, relative):
    with pytest.raises(ValueError):
        confined(tmp_path, relative)


def test_state_cannot_point_outside_vault(core, tmp_path):
    core.next()
    raw = read_json(core.state_file)
    raw["task"] = str(tmp_path / "outside.md")
    write_json(core.state_file, raw)
    with pytest.raises(ValueError, match="fuera de pending"):
        core.resume()


def test_symlink_escape_rejected(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        (root / "link").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Symlink no disponible para este usuario: {error}")
    with pytest.raises(ValueError):
        confined(root, "link/secret")


def test_atomic_replace_failure_keeps_previous_and_cleans_temp(tmp_path, monkeypatch):
    file = tmp_path / "state.json"
    file.write_bytes(b"old")
    def fail(*args):
        raise PermissionError("synthetic replace failure")
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PermissionError):
        atomic_write(file, b"new")
    assert file.read_bytes() == b"old"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["state.json"]


def test_duplicate_json_keys_fail_closed(tmp_path):
    file = tmp_path / "state.json"
    file.write_text('{"calls": 100, "calls": 0}')
    with pytest.raises(ValueError, match="duplicada"):
        read_json(file)


def test_same_process_exclusion_and_release(tmp_path):
    path = tmp_path / "lock"
    with file_lock(path):
        with pytest.raises(TimeoutError):
            with file_lock(path, timeout=0.05):
                pytest.fail("lock entered twice")
    with file_lock(path, timeout=0):
        pass


def test_separate_python_processes_serialize_engine_operations(tmp_path):
    events = tmp_path / "events.txt"
    script = (
        "import sys, time; from pathlib import Path; "
        "from factory_core.storage import file_lock; "
        "lock, events, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]; "
        "\nwith file_lock(lock, timeout=10):"
        "\n with events.open('a', encoding='utf-8') as stream: stream.write(name + ':start\\n')"
        "\n time.sleep(.2)"
        "\n with events.open('a', encoding='utf-8') as stream: stream.write(name + ':end\\n')"
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT / "engine" / "python" / "src"))
    lock = tmp_path / "global-run.lock"
    first = subprocess.Popen([sys.executable, "-c", script, str(lock), str(events), "first"],
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    second = None
    try:
        deadline = time.monotonic() + 10
        while (not events.exists() or "first:start" not in events.read_text()) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert events.exists() and "first:start" in events.read_text()
        second = subprocess.Popen([sys.executable, "-c", script, str(lock), str(events), "second"],
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        first_output = first.communicate(timeout=20)
        second_output = second.communicate(timeout=20)
        assert first.returncode == second.returncode == 0, (first_output, second_output)
        assert events.read_text().splitlines() == [
            "first:start", "first:end", "second:start", "second:end",
        ]
    finally:
        for process in (first, second):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=10)
    with file_lock(lock, timeout=0):
        pass


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="PS FileShare.None interoperability")
def test_python_lock_excludes_ps_and_ps_release_allows_python(tmp_path):
    lock = tmp_path / "budget.lock"
    ps_open = tmp_path / "open.ps1"
    ps_open.write_text(
        "param($lock)\n$ErrorActionPreference='Stop'\n"
        "$f=[IO.File]::Open($lock,'OpenOrCreate','ReadWrite','None')\n$f.Dispose()",
        encoding="utf-8",
    )
    args = ["powershell", "-NoProfile", "-NonInteractive", "-File", str(ps_open), str(lock)]
    assert run_local(args, tmp_path).returncode == 0
    with file_lock(lock):
        result = run_local(args, tmp_path)
        assert result.returncode != 0
    assert run_local(args, tmp_path).returncode == 0
    # PS holds the same lock; Python must time out, not use a different locking mechanism.
    probe = (
        "import sys; from pathlib import Path; from factory_core.storage import file_lock; "
        "\ntry:\n with file_lock(Path(sys.argv[1]),timeout=.1): sys.exit(4)"
        "\nexcept TimeoutError: sys.exit(0)"
    )
    probe_file = tmp_path / "probe.py"
    probe_file.write_text(probe, encoding="utf-8")
    ps = tmp_path / "probe.ps1"
    ps.write_text(
        "param($lock,$python,$probe)\n$ErrorActionPreference='Stop'\n"
        "$f=[IO.File]::Open($lock,'OpenOrCreate','ReadWrite','None')\n"
        "try { & $python $probe $lock; $code=$LASTEXITCODE } finally {$f.Dispose()}\nexit $code",
        encoding="utf-8",
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT / "engine" / "python" / "src"))
    result = run_local(["powershell", "-NoProfile", "-NonInteractive", "-File",
                       str(ps), str(lock), sys.executable, str(probe_file)], tmp_path, env=env)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    with file_lock(lock, timeout=0):
        pass
