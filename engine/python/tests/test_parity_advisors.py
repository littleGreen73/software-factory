"""Paridad de optional-agents.tests.ps1 que faltaba: el comando advise con prompts reales del motor."""
import hashlib
import json
import shutil

import pytest

from factory_cli.advisors import validate_advice
from factory_p0.inventory import ROOT
from test_cli import cli_paths, invoke  # noqa: F401  (fixture)
from test_objects import store  # noqa: F401  (fixture)

pytestmark = pytest.mark.usefixtures("no_external_network")
GOOD = json.dumps(dict(tier=2, motivo="Contrato compartido", evidencias=["Solicitud: dos componentes"], dudas=[]))
BAD = json.dumps(dict(tier=4, motivo="No valido", evidencias=["Fuente"], dudas=[]))


def snapshot(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()}


@pytest.fixture
def advisor(store, cli_paths, monkeypatch):
    engine, _ = cli_paths
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; OptionalAgents = @('triaje') }", encoding="utf-8")
    principles = store.vault / "02_Requisitos_y_Consultoria" / "PRINCIPIOS.md"
    principles.parent.mkdir(parents=True, exist_ok=True)
    principles.write_text("# PRINCIPIOS\nNo romper contratos.\n", encoding="utf-8")
    answers, prompts = [], []

    class Router:
        def invoke_validated(self, tools, prompt, invocation, parser):
            for attempt in range(2):
                prompts.append(prompt)
                try:
                    return parser(answers.pop(0))
                except ValueError:
                    if attempt:
                        raise ValueError("Salida invalida del asesor tras un reintento") from None

    monkeypatch.setattr("factory_core.provider_registry.load_router", lambda *args, **kwargs: Router())
    args = ("advise", "--project", "demo", "--agent", "triaje", "--evidence", "Evidencias sinteticas",
            "--confirm-use", "USAR CUOTA")
    return store, answers, prompts, lambda: invoke(cli_paths, *args)


def test_advisor_contract_rejects_free_text():
    for agent in ("triaje", "documentation", "release_manager", "knowledge_curator"):
        with pytest.raises(ValueError):
            validate_advice(agent, "Hecho")


def test_advisor_metadata_includes_frontmatter_base_model(advisor, capsys):
    _, answers, _, run = advisor
    answers.append(GOOD)
    assert run() == 0
    metadata = json.loads(capsys.readouterr().out)["metadata"]
    assert metadata["version"] == "1.0.0" and metadata["model"] == "claude-sonnet-5-5"


def test_advisor_receives_request_and_vault_context(advisor, capsys):
    _, answers, prompts, run = advisor
    answers.append(GOOD)
    assert run() == 0
    assert "Evidencias sinteticas" in prompts[0] and "PRINCIPIOS" in prompts[0]


def test_advisor_leaves_pipeline_state_and_vault_untouched(advisor, capsys):
    store, answers, _, run = advisor
    state = store.home / ".factory" / "state.json"
    state_before = state.read_bytes() if state.exists() else None
    vault_before = snapshot(store.vault)
    answers.append(GOOD)
    assert run() == 0
    assert (state.read_bytes() if state.exists() else None) == state_before
    assert snapshot(store.vault) == vault_before


def test_advisor_command_rejects_wrong_contract(advisor, capsys):
    _, answers, _, run = advisor
    answers.extend([BAD, BAD])
    assert run() == 1
    assert "invalida" in json.loads(capsys.readouterr().err)["error"]


def test_advisor_command_reuses_contract_retry(advisor, capsys):
    _, answers, prompts, run = advisor
    answers.extend([BAD, GOOD])
    assert run() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["applied"] is False and result["agent"] == "triaje" and len(prompts) == 2


def test_release_version_and_type_must_match():
    candidate = dict(version="1.1.0", tipo="rc", notas=["Capacidad compatible"], bloqueos=["Falta aprobacion"])
    with pytest.raises(ValueError):
        validate_advice("release_manager", json.dumps(candidate))
