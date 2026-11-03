import json
import os
import subprocess
from pathlib import Path

import pytest

from factory_p0.contracts import validate_observation
from factory_p0.inventory import CONTRACTS

CONTRACT = json.loads((CONTRACTS / "pipeline.json").read_text(encoding="utf-8"))
FIXTURE = CONTRACTS / "observations.json"
OBSERVATIONS = json.loads(FIXTURE.read_text(encoding="utf-8")) if FIXTURE.exists() else []


@pytest.mark.parametrize("observation", OBSERVATIONS, ids=lambda observation: observation["name"])
def test_recorded_stage_contract(observation):
    validate_observation(observation, CONTRACT)


def test_observations_cover_pipeline_and_quota_exit():
    assert {"status", "next", "spec", "build", "review", "gate", "finish", "block", "run"} <= {
        observation["stage"] for observation in OBSERVATIONS
    }


def test_observations_contain_no_local_user_paths():
    text = FIXTURE.read_text(encoding="utf-8")
    assert "\\\\users\\\\" not in text.lower()
    assert "<fixture>" in text


def test_stage_inputs_include_source_documents_configuration_and_prior_state():
    for observation in OBSERVATIONS:
        if observation["stage"] == "run":
            continue
        assert isinstance(observation["input"]["documents"], dict)
        assert all(isinstance(text, str) for text in observation["input"]["documents"].values())
        assert isinstance(observation["input"]["configuration"], dict)
        assert "state" in observation["input"]
        assert observation["input"]["configuration"]["AutoPR"] is False

@pytest.mark.legacy
@pytest.mark.skipif(os.name != "nt", reason="Windows oracle")
def test_replay_real_powershell_oracle(tmp_path):
    result = tmp_path / "observations.json"
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("FACTORY_"):
            del env[name]
    providers = tmp_path / "providers.json"
    providers.write_text("{}", encoding="utf-8")
    env["FACTORY_PROVIDERS"] = str(providers)
    windows_modules = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"
    env["PSMODULEPATH"] = str(windows_modules) + os.pathsep + os.environ.get("PSModulePath", "")
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-File",
         str(CONTRACTS / "capture-legacy.ps1"), "-TempRoot", str(tmp_path.resolve()),
         "-OutputFile", str(result)],
        env=env, timeout=600, check=False, capture_output=True,
    )
    assert completed.returncode == 0, (
        completed.stdout.decode("utf-8", errors="replace")
        + completed.stderr.decode("utf-8", errors="replace")
    )
    current = json.loads(result.read_text(encoding="utf-8"))
    assert [item["name"] for item in current] == [item["name"] for item in OBSERVATIONS]
    for item in current:
        validate_observation(item, CONTRACT)
