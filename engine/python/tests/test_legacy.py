import json
import os
import subprocess
from pathlib import Path

import pytest

from factory_p0.inventory import CONTRACTS, ROOT

SUITES = json.loads((CONTRACTS / "legacy-suites.json").read_text(encoding="utf-8"))["suites"]


@pytest.mark.legacy
@pytest.mark.parametrize("suite", SUITES, ids=lambda suite: suite["path"].split("/")[-1])
def test_legacy_baseline(suite, request, tmp_path):
    if suite["kind"] == "powershell" and os.name != "nt":
        pytest.skip("Production PS suites require Windows")
    command = [part.replace("{repo}", str(ROOT)) for part in suite["command"]]
    env = dict(os.environ)
    # Never inherit a real custom-provider file or registry from a developer shell.
    for name in list(env):
        if name.upper().startswith("FACTORY_"):
            del env[name]
    # Node fixtures select their own store; a global override changes their contract.
    if suite["kind"] == "powershell":
        windows_modules = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"
        env["PSMODULEPATH"] = str(windows_modules) + os.pathsep + os.environ.get("PSModulePath", "")
        providers = tmp_path / "providers.json"
        providers.write_text("{}", encoding="utf-8")
        env["FACTORY_PROVIDERS"] = str(providers)
    output_path = tmp_path / "stdout.log"
    error_path = tmp_path / "stderr.log"
    timed_out = False
    print(f"\nRunning {suite['path']}", flush=True)
    with output_path.open("wb") as output, error_path.open("wb") as errors:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output, stderr=errors)
        try:
            process.wait(timeout=request.config.getoption("--legacy-timeout"))
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == "nt":
                stopped = subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    check=False, capture_output=True, timeout=30,
                )
                if stopped.returncode and process.poll() is None:
                    process.kill()
                    process.wait(timeout=30)
                    pytest.fail(
                        f"Could not terminate the test process tree for {suite['path']}: "
                        f"{stopped.stderr.decode(errors='replace')}"
                    )
            else:
                process.kill()
            process.wait(timeout=30)
    detail = (output_path.read_text(encoding="utf-8", errors="replace")[-16000:]
              + error_path.read_text(encoding="utf-8", errors="replace")[-16000:])
    if timed_out:
        pytest.fail(f"{suite['path']} exceeded the legacy timeout; baseline is incomplete\n{detail}")
    assert process.returncode == 0, detail
