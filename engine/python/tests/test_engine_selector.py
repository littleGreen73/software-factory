"""Selector de motor por proyecto: Engine = 'ps' (por defecto) o 'py' en factory.psd1."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from factory_cli.cli import main
from factory_core.configuration import ConfigurationError, load_configuration
from factory_p0.inventory import ROOT

ENGINE = ROOT / "engine"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


def make_project(tmp_path, engine_line=""):
    home = tmp_path / "proyecto"
    (home / "vault").mkdir(parents=True)
    (home / "target").mkdir()
    for args in (("init", "-q", "-b", "main"), ("-c", "user.name=t", "-c", "user.email=t@example.com",
                                                 "commit", "-q", "--allow-empty", "-m", "base")):
        subprocess.run(["git", *args], cwd=home / "target", check=True, capture_output=True)
    (home / "factory.psd1").write_text("@{\n  ProjectName = 'proyecto'\n%s}\n" % engine_line, encoding="utf-8")
    registry = tmp_path / "projects.json"
    registry.write_text(json.dumps({"proyecto": str(home)}), encoding="utf-8")
    return home, registry


def test_engine_defaults_to_powershell_and_accepts_only_ps_or_py(tmp_path):
    home, _ = make_project(tmp_path)
    assert load_configuration(home / "factory.psd1").Engine == "ps"
    for value, expected in (("ps", "ps"), ("py", "py")):
        (home / "factory.psd1").write_text("@{ Engine = '%s' }" % value, encoding="utf-8")
        assert load_configuration(home / "factory.psd1").Engine == expected
    for value in ("PY", "node", ""):
        (home / "factory.psd1").write_text("@{ Engine = '%s' }" % value, encoding="utf-8")
        with pytest.raises(ConfigurationError):
            load_configuration(home / "factory.psd1")


def test_python_run_command_delegated_by_run_ps1_reports_an_empty_queue(tmp_path, capsys):
    _, registry = make_project(tmp_path, "  Engine = 'py'\n")
    assert main(["--engine", str(ENGINE), "--registry", str(registry), "run", "--project", "proyecto"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"exitCode": 0}


def test_run_script_delegates_py_projects_and_keeps_ps_as_the_default():
    text = (ENGINE / "scripts" / "run.ps1").read_text(encoding="utf-8-sig")
    assert text.index("Engine -eq 'py'") < text.index("Enter-FactoryEngineQueue")
    assert "factory_cli" in text and "exit $LASTEXITCODE" in text
    factory = (ENGINE / "scripts" / "factory.ps1").read_text(encoding="utf-8-sig")
    assert "$P.Engine -eq 'py'" in factory


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell no disponible")
def test_without_engine_key_registered_projects_use_python_when_present(tmp_path):
    home, registry = make_project(tmp_path)
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
    env.update(FACTORY_REGISTRY=str(registry), FACTORY_PYTHON=sys.executable)
    command = f". '{ENGINE / 'scripts' / 'project.ps1'}'; (Resolve-Project '{{}}').Engine"

    def engine_of(name):
        done = subprocess.run([POWERSHELL, "-NoProfile", "-Command", command.format(name)],
                              capture_output=True, text=True, env=env, timeout=120)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()
    assert engine_of("proyecto") == "py"
    assert engine_of(home) == "ps"  # por ruta: el motor Python necesita el nombre registrado
    (home / "factory.psd1").write_text("@{ Engine = 'ps' }", encoding="utf-8")
    assert engine_of("proyecto") == "ps"


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell no disponible")
def test_powershell_scripts_follow_the_selector(tmp_path):
    home, registry = make_project(tmp_path, "  Engine = 'py'\n")
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}  # lo hereda de pwsh 7
    env.update(FACTORY_REGISTRY=str(registry), FACTORY_PYTHON=sys.executable)

    def script(name, *args):
        return subprocess.run([POWERSHELL, "-NoProfile", "-File", str(ENGINE / "scripts" / name), *args],
                              capture_output=True, text=True, env=env, timeout=120)
    delegated = script("run.ps1", "-Project", "proyecto")
    assert delegated.returncode == 0, delegated.stderr
    assert '"exitCode": 0' in delegated.stdout
    refused = script("factory.ps1", "-Project", "proyecto", "-Stage", "next")
    assert refused.returncode != 0 and "Engine='py'" in refused.stderr + refused.stdout
    (home / "factory.psd1").write_text("@{ Engine = 'otro' }", encoding="utf-8")
    invalid = script("run.ps1", "-Project", "proyecto")
    assert invalid.returncode != 0 and "'otro'" in invalid.stderr + invalid.stdout
