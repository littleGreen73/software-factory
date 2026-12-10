import json
import tomllib
from pathlib import Path

import pytest

from factory_cli.cli import main
from factory_core.prompts import Prompt
from factory_core.models import State
from factory_core.providers import ProviderPaused
from factory_core.storage import write_json
from factory_core.mutations import MARKER
from factory_core.configuration import ProjectRegistry
from test_objects import store


def test_factory_console_script_is_registered_to_the_cli_entrypoint():
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    with project.open("rb") as stream:
        metadata = tomllib.load(stream)
    assert metadata["project"]["scripts"]["factory"] == "factory_cli.cli:main"


@pytest.fixture
def cli_paths(store):
    engine = store.home / "engine"
    engine.mkdir()
    (engine / "VERSION").write_text("0.1.0", encoding="utf-8")
    (engine / "package.json").write_text(json.dumps({"version": "0.1.0"}), encoding="utf-8")
    registry = store.home / "projects.json"
    registry.write_text(json.dumps({"demo": str(store.home)}), encoding="utf-8")
    return engine, registry


def invoke(cli_paths, *args):
    engine, registry = cli_paths
    return main(["--engine", str(engine), "--registry", str(registry), *args])


def test_status_pause_and_resume_use_the_persistent_native_state(store, cli_paths, capsys):
    assert invoke(cli_paths, "status", "--project", "demo") == 0
    assert json.loads(capsys.readouterr().out) == {"none": True}

    engine, registry = cli_paths
    selected = ProjectRegistry(registry).project("demo")
    state = State(task=str(selected.vault / "03_Arquitectura_y_Codigo/tasks/pending/T-001.md"),
                  id="T-001", nextStage="build", engineVersion="0.1.0")
    write_json(selected.home / ".factory/state.json", state.model_dump())

    assert invoke(cli_paths, "pause", "--project", "demo", "--reason", "usuario",
                  "--detail", "Pausa manual") == 0
    paused = json.loads(capsys.readouterr().out)
    assert paused["paused"] and paused["status"] == "pausada"
    assert invoke(cli_paths, "status", "--project", "demo") == 0
    assert json.loads(capsys.readouterr().out)["status"] == "pausada"

    assert invoke(cli_paths, "resume", "--project", "demo") == 0
    assert json.loads(capsys.readouterr().out)["status"] == "en curso"
    assert not (engine / MARKER).exists()


def test_submit_adds_a_pending_task_without_running_the_pipeline(store, cli_paths, capsys):
    result = invoke(cli_paths, "submit", "--project", "demo", "--title", "CLI task",
                    "--description", "A locally submitted task", "--criterion", "One check",
                    "--risk", "alto", "--spec", "SPEC-002")
    assert result == 0
    response = json.loads(capsys.readouterr().out)
    assert response["submitted"] is True
    path = response["path"].removeprefix("vault/")
    task = (store.vault / path).read_text(encoding="utf-8")
    assert 'titulo: "CLI task"' in task
    assert "riesgo: alto" in task
    assert "spec: SPEC-002" in task
    assert "A locally submitted task" in task and "One check" in task
    assert not (cli_paths[0] / MARKER).exists()
    assert not (store.home / ".factory" / "state.json").exists()


def test_approve_requires_exact_confirmation_and_refuses_factory_specs(store, cli_paths, capsys):
    original = store.read("02_Requisitos_y_Consultoria/specs/SPEC-002.md")
    assert invoke(cli_paths, "approve", "--project", "demo", "SPEC-002",
                  "--confirm", "SPEC-001") == 1
    assert "error" in json.loads(capsys.readouterr().err)
    assert store.read("02_Requisitos_y_Consultoria/specs/SPEC-002.md") == original

    assert invoke(cli_paths, "approve", "--project", "demo", "SPEC-002",
                  "--confirm", "SPEC-002") == 0
    assert json.loads(capsys.readouterr().out)["approved"] is True
    approved = store.read("02_Requisitos_y_Consultoria/specs/SPEC-002.md")
    assert "**Estado**: Aprobada" in approved["markdown"]
    assert approved["version"] != original["version"]
    backups = list((store.home / ".factory" / "md-backups").glob("*.md"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == original["markdown"]

    generated = store.read("02_Requisitos_y_Consultoria/specs/SPEC-001.md")
    store.save(generated["ruta"], generated["markdown"] + "\n**Origen**: [[T-001]]\n",
               generated["version"])
    assert invoke(cli_paths, "approve", "--project", "demo", "SPEC-001",
                  "--confirm", "SPEC-001") == 1
    assert "autogeneradas" in json.loads(capsys.readouterr().err)["error"]


def test_notification_requires_explicit_confirmation_before_external_send(
        store, cli_paths, capsys, monkeypatch):
    sent = []
    monkeypatch.setattr("factory_cli.cli.send_notification",
                        lambda *args: sent.append(args) or {"sent": True})
    assert invoke(cli_paths, "notify", "--project", "demo", "--channel", "webhook",
                  "--event", "task-paused", "--confirm", "no") == 1
    assert sent == []
    capsys.readouterr()
    assert invoke(cli_paths, "notify", "--project", "demo", "--channel", "webhook",
                  "--event", "task-paused", "--confirm", "SEND NOTIFICATION") == 0
    assert sent == [("webhook", "task-paused", "demo")]


def test_advisor_requires_cost_confirmation_and_validates_its_read_only_result(
        store, cli_paths, capsys, monkeypatch):
    invoked = []

    class Router:
        def invoke_validated(self, tools, prompt, invocation, parser):
            invoked.append((tools.role, prompt, invocation.role))
            return parser(json.dumps(dict(tier=1, motivo="Cambio reversible",
                                          evidencias=["Solicitud"], dudas=[])))

    monkeypatch.setattr("factory_core.prompts.load_prompt",
                        lambda *args: Prompt("prompt", "1.0.0", "hash"))
    monkeypatch.setattr("factory_core.provider_registry.load_router",
                        lambda *args, **kwargs: Router())
    args = ("advise", "--project", "demo", "--agent", "triaje",
            "--evidence", "Solicitud sintetica", "--confirm-use", "no")
    assert invoke(cli_paths, *args) == 1
    assert invoked == []
    capsys.readouterr()
    assert invoke(cli_paths, *args[:-1], "USAR CUOTA") == 1
    assert "desactivado" in json.loads(capsys.readouterr().err)["error"]
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; OptionalAgents = @('triaje') }", encoding="utf-8")
    assert invoke(cli_paths, *args[:-1], "USAR CUOTA") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["agent"] == "triaje" and not result["applied"]
    assert result["proposal"]["tier"] == 1
    assert result["metadata"] == {"version": "1.0.0", "hash": "hash"}
    assert invoked[0][0] == invoked[0][2] == "triaje"
    assert "Solicitud sintetica" in invoked[0][1]


def test_ci_status_is_an_explicit_read_only_command(capsys, monkeypatch):
    monkeypatch.setattr("factory_cli.cli.read_ci_status",
                        lambda repo, pr: {"repository": repo, "pullRequest": pr, "status": "correcto"})
    assert main(["ci-status", "--repo", "org/repo", "--pr", "42"]) == 0
    assert json.loads(capsys.readouterr().out)["pullRequest"] == 42


def test_provider_pause_uses_legacy_exit_code_two(store, cli_paths, capsys, monkeypatch):
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; OptionalAgents = @('triaje') }", encoding="utf-8")
    monkeypatch.setattr("factory_core.prompts.load_prompt",
                        lambda *args: Prompt("prompt", "1.0.0", "hash"))

    class Router:
        def invoke_validated(self, *args):
            raise ProviderPaused("cuota", "Presupuesto alcanzado")

    monkeypatch.setattr("factory_core.provider_registry.load_router",
                        lambda *args, **kwargs: Router())
    assert invoke(cli_paths, "advise", "--project", "demo", "--agent", "triaje",
                  "--evidence", "Solicitud", "--confirm-use", "USAR CUOTA") == 2
    assert json.loads(capsys.readouterr().err)["error"] == "Presupuesto alcanzado"
