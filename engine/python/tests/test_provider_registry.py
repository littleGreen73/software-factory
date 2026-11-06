import os

import pytest
from pydantic import ValidationError

from factory_core.models import Configuration
from factory_core.provider_registry import load_router
from factory_core.providers import ProviderConfig
from factory_core.storage import write_json


def test_legacy_config_roles_models_aliases_and_fallback_order(tmp_path):
    registry = tmp_path / "providers.json"
    write_json(registry, {"local": {"adaptador": "ollama", "modelo": "model-local", "env": {}}})
    config = Configuration.model_validate({
        "Provider": "claude", "Providers": {"reviewer": "local"},
        "Models": {"reviewer": "base"}, "Model": "default",
        "ProviderFallback": ["local", "codex"], "ProviderModels": {"codex": "fallback"},
    })
    router = load_router(config, "reviewer", registry)
    assert router.enabled is False
    assert [(p.kind, p.model) for p in router.providers] == [
        ("ollama", "model-local"), ("codex", "fallback"),
    ]
    assert [p.alias for p in router.providers] == ["local", "codex"]
    assert load_router(config, "builder", registry).providers[0].kind == "claude"


def test_custom_codex_alias_resolves_adapter_model_and_protected_environment(tmp_path):
    registry = tmp_path / "providers.json"
    write_json(registry, {"miia": {
        "adaptador": "codex", "modelo": "modelo-propio",
        "env": {"MIIA_KEY": {"protection": "dpapi-current-user-v1", "data": "blob"}},
    }})
    config = Configuration(Providers={"reviewer": "miia"}, Models={"reviewer": "fallback"})

    provider = load_router(config, "reviewer", registry).providers[0]

    assert (provider.alias, provider.kind, provider.model) == ("miia", "codex", "modelo-propio")
    assert provider.environment["MIIA_KEY"]["data"] == "blob"


def test_plaintext_registry_fails_without_exposing_secret(tmp_path):
    registry = tmp_path / "providers.json"
    write_json(registry, {"custom": {
        "adaptador": "openai-api", "modelo": "fake", "env": {"OPENAI_API_KEY": "synthetic-secret"},
    }})
    with pytest.raises(ValueError) as caught:
        load_router(Configuration(Provider="custom"), "builder", registry)
    assert "synthetic-secret" not in str(caught.value)


@pytest.mark.parametrize("key", ["PATH", "NODE_OPTIONS", "PYTHONPATH", "ComSpec", "LD_PRELOAD"])
def test_environment_cannot_inject_executable_configuration(key):
    with pytest.raises(ValidationError):
        ProviderConfig(kind="claude", model="fake", environment={key: {"data": "fake"}})


def test_dpapi_values_only_enter_child_environment(monkeypatch):
    monkeypatch.setattr("factory_core.providers.unprotect", lambda value: "synthetic-value")
    config = ProviderConfig(kind="claude", model="fake", environment={"SYNTHETIC_API_KEY": {"data": "blob"}})
    before = dict(os.environ)
    assert config.child_environment()["SYNTHETIC_API_KEY"] == "synthetic-value"
    assert dict(os.environ) == before
    assert "synthetic-value" not in repr(config)
    assert "environment" not in config.model_dump()


def test_invalid_registry_or_unknown_provider_fail_closed(tmp_path):
    registry = tmp_path / "providers.json"
    for data in ([], {"custom": []}):
        write_json(registry, data)
        with pytest.raises(ValueError):
            load_router(Configuration(Provider="custom"), "builder", registry)
    with pytest.raises(ValueError, match="desconocido"):
        load_router(Configuration(Provider="missing", Model="fake"), "builder")
    with pytest.raises(ValueError, match="modelo"):
        load_router(Configuration(), "builder")
    for data in ({"ProviderFallback": "claude"}, {"Providers": []},
                 {"Models": "fake"}, {"AgentTimeoutSec": False}):
        with pytest.raises(ValidationError):
            Configuration.model_validate(data)


def test_malformed_provider_registry_fails_without_exposing_contents_or_usage(tmp_path):
    registry = tmp_path / "providers.json"
    registry.write_text('{"private-test-value":', encoding="utf-8")
    usage = tmp_path / "usage.jsonl"
    with pytest.raises(ValueError) as caught:
        load_router(Configuration(Provider="custom", Model="fake"), "builder", registry)
    assert "private-test-value" not in str(caught.value)
    assert not usage.exists()
