import os
import subprocess
import sys
import time

from factory_core.budget import BudgetLedger
from factory_core.core import Core
from factory_core.models import Configuration
from factory_core.storage import file_lock
from factory_p0.inventory import ROOT


def test_process_death_releases_global_lock_without_refunding_reservation(tmp_path):
    engine, project, vault = (tmp_path / name for name in ("engine", "project", "vault"))
    pending = vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending"
    pending.mkdir(parents=True)
    (pending / "T-1.md").write_text("id: T-1", encoding="utf-8")
    ready = tmp_path / "ready"
    script = (
        "import sys,time; from pathlib import Path; from factory_core.core import Core; "
        "from factory_core.models import Configuration"
        "\ne,p,v,r=map(Path,sys.argv[1:]); c=Core(e,p,v,Configuration(MaxCallsPerTask=1),'test')"
        "\nc.next(); c.reserve_call()"
        "\nwith c.operation():\n r.write_text('ready'); time.sleep(60)"
    )
    env = dict(os.environ, PYTHONPATH=str(ROOT / "engine" / "python" / "src"))
    with (tmp_path / "child.stdout").open("wb") as stdout, (tmp_path / "child.stderr").open("wb") as stderr:
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(engine), str(project), str(vault), str(ready)],
            env=env, stdout=stdout, stderr=stderr,
        )
        try:
            deadline = time.monotonic() + 30
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert ready.exists(), (tmp_path / "child.stderr").read_text()
            try:
                with file_lock(engine / ".factory" / "global-run.lock", timeout=0.1):
                    raise AssertionError("Second process entered occupied global queue")
            except TimeoutError:
                pass
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
    with file_lock(engine / ".factory" / "global-run.lock", timeout=0):
        pass
    recovered = Core(engine, project, vault, Configuration(MaxCallsPerTask=1), "test")
    recovered.pause("timeout", "Proceso sintetico detenido")
    state = recovered.resume()
    assert state["nextStage"] == "spec" and state["round"] == 0
    budget = BudgetLedger(project / ".factory").read()
    assert budget.total.calls == 1 and budget.total.unknown == 1 and len(budget.pending) == 1
