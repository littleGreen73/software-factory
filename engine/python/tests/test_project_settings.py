from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from factory_api.project_settings import replace_settings, update_project
from factory_core.configuration import parse_psd1
from factory_core.mutations import MARKER
from test_objects import store, client
from test_provider_api import api, cipher, save, config
from test_task_actions import actions


def post(api, operation, **body):
    return api.post("/api/proveedores/" + operation, json=dict(project="demo", **body))


def test_assignment_preserves_every_unrelated_byte_and_does_not_change_publication(store, api, cipher):
    path = store.home / "factory.psd1"
    original = ("\ufeff@{\r\n# Preserve literal braces: }\r\n"
                "ProjectName = 'demo'\r\nAutoPR = $false # unchanged\r\n"
                "PrRemote = 'dont-touch'\r\nModels = @{ builder = 'original' }\r\n"
                "'Providers' = @{\r\n reviewer = 'claude' # keep outer comment only\r\n} # role comment\r\n"
                "ProviderFallback = @('claude') # fallback comment\r\n"
                "Extra = @{ Providers = 'nested'; items = @('}', ')') }\r\n}\r\n")
    path.write_bytes(original.encode())
    assert save(api).status_code == 200
    response = post(api, "asignar", porRol=dict(builder="custom", reviewer="codex"), respaldo=["claude", "custom"])
    assert response.status_code == 200 and response.json() == dict(ok=True)
    expected = original.replace("@{\r\n reviewer = 'claude' # keep outer comment only\r\n}",
                                "@{ builder = 'custom'; reviewer = 'codex' }").replace(
                                    "@('claude')", "@('claude', 'custom')")
    assert path.read_bytes() == expected.encode()
    assert path.with_name(path.name + ".previous").read_bytes() == original.encode()
    cfg = config(api).json()
    assert cfg["porRol"] == dict(builder="custom", reviewer="codex")
    assert cfg["respaldo"] == ["claude", "custom"]
    assert not (store.home / "target").exists()
    assert not (store.home / ".factory" / "budget.json").exists()
    response = post(api, "asignar", porRol={}, respaldo=[])
    assert response.status_code == 200
    assert config(api).json()["porRol"] == {} and config(api).json()["respaldo"] == []
    values = parse_psd1(path.read_bytes().decode("utf-8"))
    assert not any(key.casefold() in {"providers", "providerfallback"} for key in values)
    assert values["AutoPR"] is False and values["PrRemote"] == "dont-touch"
    assert values["Extra"]["Providers"] == "nested"


def test_vault_prompt_assignment_preserves_model_and_publication_settings(store, api):
    path = store.home / "factory.psd1"
    original = ("@{ProjectName='demo';AutoPR=$false;PrRemote='keep';"
                "Models=@{vault_prompt='explicit-model'};Providers=@{builder='claude'}}")
    path.write_text(original)
    response = post(api, "asignar", porRol=dict(builder="claude", vault_prompt="codex"), respaldo=[])
    assert response.status_code == 200, response.text
    result = config(api).json()
    assert "vault_prompt" in result["rolesAsignables"]
    assert result["porRol"] == dict(builder="claude", vault_prompt="codex")
    assert result["modelos"]["vault_prompt"] == "explicit-model"
    expected = replace_settings(original, dict(Providers=dict(builder="claude", vault_prompt="codex"),
                                               ProviderFallback=[]), ("ProviderFallback",))
    assert path.read_text() == expected


def test_removing_empty_provider_settings_preserves_comments_and_other_psd1_bytes():
    source = ("\ufeff@{\r\n# keep\r\nProviders = @{} # role\r\n"
              "ProviderFallback = @() # fallback\r\n"
              "Extra = @{ Providers = 'nested' }\r\nAutoPR=$false\r\nPrRemote='keep'\r\n}\r\n")
    updated = replace_settings(source, dict(Providers={}, ProviderFallback=[]),
                               ("Providers", "ProviderFallback"))
    values = parse_psd1(updated)
    assert not any(key.casefold() in {"providers", "providerfallback"} for key in values)
    assert values["Extra"]["Providers"] == "nested"
    assert values["AutoPR"] is False and values["PrRemote"] == "keep"
    assert updated.startswith("\ufeff") and "\r\n# keep\r\n" in updated
    assert "# role\r\n" in updated and "# fallback\r\n" in updated


@pytest.mark.parametrize("source", [
    "@{}", "@{ ProjectName='demo' }", "@{\nProjectName='demo'\n}\n",
    "<# before } #>\n@{MaxRounds=3;Nested=@{MaxRounds=7};Text='a''b'} # trailing",
    "\ufeff@{mAxRoUnDs=3 # preserve comment\n}\r\n",
])
def test_literal_spans_handle_nested_tables_comments_quotes_and_missing_top_level_values(source):
    updated = replace_settings(source, dict(MaxRounds=5, Providers=dict(builder="claude"),
                                            MaxCostUSDPerTask=Decimal("2.50")))
    values = parse_psd1(updated)
    rounds = next(key for key in values if key.lower() == "maxrounds")
    assert values[rounds] == 5 and values["Providers"] == {"builder":"claude"}
    assert values["MaxCostUSDPerTask"] == 2.5
    assert updated.startswith("\ufeff") == source.startswith("\ufeff")
    if "Nested" in source:
        assert "Nested=@{MaxRounds=7};Text='a''b'" in updated


def test_limits_accept_exact_bounds_and_preserve_bom_crlf_comments_and_backup(store, api):
    path = store.home / "factory.psd1"
    original = "\ufeff@{\r\nMaxCallsPerTask = 1 # keep\r\nMaxCostUSDPerTask=1.25\r\nAutoPR=$false\r\nPrRemote='other'\r\n}\r\n"
    path.write_bytes(original.encode())
    result = post(api, "limites", limites=dict(MaxCallsPerTask="10000", MaxCallsPerProject=1000000,
                  MaxCostUSDPerTask="100000.00", MaxCostUSDPerProject=1000000, MaxRounds=20))
    assert result.status_code == 200
    assert result.json()["limites"] == dict(MaxCallsPerTask=10000, MaxCallsPerProject=1000000,
                  MaxCostUSDPerTask=100000, MaxCostUSDPerProject=1000000, MaxRounds=20)
    assert "MaxCallsPerTask = 10000 # keep\r\n" in path.read_bytes().decode()
    assert b"AutoPR=$false\r\nPrRemote='other'\r\n" in path.read_bytes()
    assert path.with_name(path.name + ".previous").read_bytes() == original.encode()
    assert post(api, "limites", limites=dict(MaxCallsPerTask=0, MaxCostUSDPerTask=0, MaxRounds=1)).status_code == 200


@pytest.mark.parametrize("values", [
    {}, {"Unknown":2}, {"MaxRounds":0}, {"MaxRounds":21}, {"MaxRounds":1.5},
    {"MaxCallsPerTask":10001}, {"MaxCallsPerProject":1000001}, {"MaxCallsPerTask":True},
    {"MaxCostUSDPerTask":100000.01}, {"MaxCostUSDPerProject":1000000.01},
    {"MaxCostUSDPerTask":0.001}, {"MaxCostUSDPerTask":"NaN"}, {"MaxCostUSDPerTask":"Infinity"},
    {"MaxCallsPerTask":-1}, {"MaxCallsPerTask":[]}, {"MaxCallsPerTask":""},
])
def test_invalid_limits_preserve_config_and_never_create_backup(store, api, values):
    path = store.home / "factory.psd1"
    original = path.read_bytes()
    assert post(api, "limites", limites=values).status_code == 400
    assert path.read_bytes() == original and not path.with_name(path.name + ".previous").exists()


@pytest.mark.parametrize("body", [
    dict(porRol={"unknown":"claude"}), dict(porRol={"builder":"missing"}),
    dict(porRol={"builder":[]}), dict(porRol=[]), dict(respaldo="claude"),
    dict(respaldo=["missing"]), dict(respaldo=[True]), dict(AutoPR=True),
])
def test_invalid_assignment_preserves_config(store, api, body):
    path = store.home / "factory.psd1"
    original = path.read_bytes()
    assert post(api, "asignar", **body).status_code == 400
    assert path.read_bytes() == original


def test_pending_mutation_blocks_project_configuration_without_adopting_marker(store, api):
    path = store.home / "factory.psd1"
    original = path.read_bytes()
    marker = api.app.state.engine / MARKER
    marker.parent.mkdir(exist_ok=True)
    marker.write_text("{}")
    assert post(api, "limites", limites=dict(MaxRounds=5)).status_code == 503
    assert path.read_bytes() == original and marker.read_text() == "{}"


def test_concurrent_disjoint_settings_keep_both_changes(store, api):
    from types import SimpleNamespace
    request = SimpleNamespace(app=api.app)
    def update(number):
        body = dict(project="demo", limites={"MaxCallsPerTask":4} if number == 0 else {"MaxRounds":6})
        return update_project(request, body, "limites")
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert len(list(executor.map(update, range(2)))) == 2
    values = config(api).json()["limites"]
    assert values["MaxCallsPerTask"] == 4 and values["MaxRounds"] == 6


def test_external_config_change_during_preparation_is_preserved(store, api, monkeypatch):
    from factory_api import project_settings
    original = project_settings.replace_settings
    path = store.home / "factory.psd1"
    external = b"@{ProjectName='demo';MaxRounds=9;AutoPR=$false}"
    def changed(source, updates, removals=()):
        result = original(source, updates, removals)
        path.write_bytes(external)
        return result
    monkeypatch.setattr(project_settings, "replace_settings", changed)
    assert post(api, "limites", limites=dict(MaxRounds=5)).status_code == 409
    assert path.read_bytes() == external and not path.with_name(path.name + ".previous").exists()


def test_saved_limits_are_effective_for_the_native_budget_without_a_provider_call(store, api):
    from factory_core.budget import BudgetExceeded, BudgetLedger
    from factory_core.configuration import load_configuration
    assert post(api, "limites", limites=dict(MaxCallsPerProject=1)).status_code == 200
    settings = load_configuration(store.home / "factory.psd1")
    ledger = BudgetLedger(store.home / ".factory")
    reservation = ledger.reserve(settings, "T-001")
    ledger.complete(reservation, None)
    with pytest.raises(BudgetExceeded):
        ledger.reserve(settings, "T-002")
