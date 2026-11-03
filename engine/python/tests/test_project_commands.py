import json
import subprocess
import sys
import time

import pytest

from factory_api.console_worker import execute
from factory_api.project_commands import ProjectCommandError
from test_objects import store, client
from test_task_actions import actions
from test_console_jobs import console, wait_job

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def command(store, console):
    (store.home / "target").mkdir()
    return dict(project="demo", action="tests", args={})


def configure(store, code, timeout=30):
    args = subprocess.list2cmdline([sys.executable, "-c", code])
    (store.home / "factory.psd1").write_text(
        "@{ProjectName='demo';TestCmd='" + args.replace("'", "''")
        + f"';GateTimeoutSec={timeout}" + "}")


def reviewed(console, command):
    preview = console.post("/api/console/preview", json=command)
    assert preview.status_code == 200, preview.text
    return command | dict(reviewedVersion=preview.json()["version"], confirmar=True)


def test_preview_never_runs_command_and_requires_real_confirmation(store, console, command):
    configure(store, 'open("sentinel.txt","w").write("created")')
    review = reviewed(console, command)
    assert not (store.home / "target" / "sentinel.txt").exists()
    for changed in [dict(confirmar=False), dict(confirmar=1), dict(reviewedVersion=None)]:
        assert console.post("/api/console/start", json=review | changed).status_code in (400, 409)
    assert not console.app.state.console.jobs
    preview = console.post("/api/console/preview", json=command).json()
    assert preview["providers"] == {} and "puede modificar" in preview["effects"]
    assert preview["config"]["testCommand"]


@pytest.mark.parametrize("exit_code", [0, 7])
def test_real_worker_runs_exact_configured_command_in_target_and_preserves_state(
    store, console, command, exit_code,
):
    configure(store, f'import os,sys; print(os.getcwd()); print("native-test"); sys.exit({exit_code})')
    state = store.home / ".factory" / "state.json"
    before = state.read_bytes() if state.exists() else None
    response = console.post("/api/console/start", json=reviewed(console, command))
    assert response.status_code == 202, response.text
    result = wait_job(console, response.json()["id"])
    text = "\n".join(result["lineas"])
    assert "native-test" in text and str(store.home / "target") in text
    assert result["status"] == ("ok" if exit_code == 0 else "error")
    assert (state.read_bytes() if state.exists() else None) == before
    assert not (store.home / ".factory" / "budget.json").exists()
    assert "no se avanza" in text if exit_code else "sin cambios" in text


def test_changed_command_is_not_executed(store, console, command):
    configure(store, 'print("old")')
    review = reviewed(console, command)
    configure(store, 'print("new")')
    assert console.post("/api/console/start", json=review).status_code == 409
    assert not console.app.state.console.jobs


def test_missing_command_or_target_is_an_explicit_error(store, console, command):
    assert console.post("/api/console/preview", json=command).status_code == 409
    configure(store, 'print("configured")')
    (store.home / "target").rmdir()
    assert console.post("/api/console/preview", json=command).status_code == 409


def test_worker_rechecks_confirmation_before_any_command(store, console, command):
    configure(store, 'print("must not execute")')
    body = reviewed(console, command)
    with pytest.raises(ProjectCommandError, match="confirmacion"):
        execute(dict(home=str(store.home), engine=str(console.app.state.engine), vault=str(store.vault),
                     version="test", action="tests", args={}, reviewedVersion=body["reviewedVersion"]))


def test_tests_timeout_reaps_owned_command_without_success(store, console, command):
    configure(store, "import time; time.sleep(60)", timeout=1)
    response = console.post("/api/console/start", json=reviewed(console, command))
    result = wait_job(console, response.json()["id"])
    assert result["status"] == "error" and "GateTimeoutSec" in "\n".join(result["lineas"])
    assert console.app.state.console.jobs[response.json()["id"]].process.poll() is not None


def test_cancellation_reaps_test_process_tree(store, console, command):
    configure(store, 'import time; print("waiting",flush=True); time.sleep(60)')
    response = console.post("/api/console/start", json=reviewed(console, command))
    identifier = response.json()["id"]
    service = console.app.state.console
    deadline = time.monotonic() + 30
    while "waiting" not in "\n".join(service.poll(identifier)["lineas"]) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "waiting" in "\n".join(service.poll(identifier)["lineas"])
    assert console.post("/api/console/stop", json={}).json()["parado"]
    assert wait_job(console, identifier)["status"] == "parado"
    assert not (store.home / ".factory" / "state.json").exists()


def test_arbitrary_client_command_is_rejected(store, console, command):
    configure(store, 'print("safe")')
    response = console.post("/api/console/preview",
                            json=command | dict(args=dict(command="echo arbitrary")))
    assert response.status_code == 400
    assert not console.app.state.console.jobs
