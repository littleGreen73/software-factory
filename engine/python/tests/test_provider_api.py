import base64
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from factory_api.provider_store import ProviderStore
from factory_core.models import Configuration
from factory_core.provider_registry import load_router
from factory_core.storage import write_json
from factory_p0.dpapi import PROTECTION, ProtectionError, unprotect
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions


@pytest.fixture
def api(actions):
    actions.app.state.engine.mkdir()
    return actions


@pytest.fixture
def cipher(monkeypatch):
    def protect(value, name):
        return dict(protection=PROTECTION, data=base64.b64encode(value.encode()).decode(),
                    hint="" if any(part in name for part in ("URL", "HOST", "ENDPOINT")) else value[-4:])
    monkeypatch.setattr("factory_api.provider_store.protect", protect)
    monkeypatch.setattr("factory_api.provider_store.unprotect",
                        lambda value: base64.b64decode(value["data"]).decode())
    return protect


def save(api, name="custom", **changes):
    return api.post("/api/proveedores/guardar", json=dict(
        nombre=name, adaptador="openai-api", modelo="synthetic-model",
        env=[dict(nombre="OPENAI_API_KEY", valor="synthetic-private-key")]) | changes)


def config(api):
    return api.get("/api/proveedores/config", params=dict(project="demo"))


def test_native_configuration_and_masked_listing_match_node_complete_http(store, api, cipher):
    path = api.app.state.engine / "providers.json"
    write_json(path, {"custom": dict(adaptador="openai-api", modelo="synthetic",
                                   env={"OPENAI_API_KEY": cipher("synthetic-secret", "OPENAI_API_KEY")}),
                      "legacy": dict(adaptador="claude", modelo="", env={"CLI_API_KEY": "legacy-secret"})})
    (store.home / "factory.psd1").write_text(
        "@{\nProvider = 'custom'\nProviders = @{ reviewer = 'codex' }\n"
        "ProviderFallback = @('claude', 'codex')\nProviderModels = @{ codex = 'fallback' }\n"
        "Models = @{ builder = 'primary' }\nMaxCallsPerTask = 7\nMaxCostUSDPerTask = 2.50\n}\n")
    response = config(api)
    assert response.status_code == 200
    script = f"""
        const {{createServer}} = await import({json.dumps((ROOT / "engine/dashboard/server.js").as_uri())});
        const app = createServer({{registryFile:{json.dumps(str(store.home / "projects.json"))},
            providersFile:{json.dumps(str(path))},token:'synthetic'}});
        const port=await app.listen(0);
        try {{
            const response=await fetch(`http://127.0.0.1:${{port}}/api/proveedores/config?project=demo`,
                {{headers:{{'x-factory-token':'synthetic'}}}});
            if(!response.ok) throw new Error(await response.text());
            console.log(JSON.stringify(await response.json()));
        }} finally {{ await app.close(); }}
    """
    completed = subprocess.run(["node", "-e", "(async()=>{" + script + "})().catch(e=>{console.error(e);process.exit(1)})"],
                               capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    expected = json.loads(completed.stdout)
    expected["adaptadores"].append("ollama")
    expected["rolesAsignables"] = ["spec_writer", "builder", "reviewer", "assistant", "vault_prompt"]
    assert response.json() == expected
    assert "synthetic-secret" not in response.text and "legacy-secret" not in response.text


def test_save_encrypts_all_values_preserves_empty_updates_and_never_activates_runtime(store, api, cipher):
    before = dict(os.environ)
    assert save(api).json() == dict(nombre="custom")
    path = api.app.state.engine / "providers.json"
    registry = json.loads(path.read_text())
    assert registry["custom"]["env"]["OPENAI_API_KEY"]["protection"] == PROTECTION
    assert "synthetic-private-key" not in path.read_text()
    assert save(api, env=[dict(nombre="OPENAI_API_KEY", valor="")]).status_code == 200
    assert json.loads(path.read_text()) == registry
    listing = config(api).json()["propios"][0]
    assert listing["env"] == [dict(nombre="OPENAI_API_KEY", puesta=True, fin="-key", valor="", protegida=True)]
    router = load_router(Configuration(Provider="custom"), "builder", path)
    assert not router.enabled
    assert dict(os.environ) == before
    assert not (store.home / ".factory" / "budget.json").exists()
    assert not path.with_name("providers.json.previous").exists()


@pytest.mark.parametrize("changes", [
    dict(nombre="claude"), dict(nombre="../secret"), dict(adaptador="arbitrary"),
    dict(env=[]), dict(env=[dict(nombre="PATH", valor="unsafe")]),
    dict(env=[dict(nombre="OPENAI_API_KEY", valor="x\nprivate")]),
    dict(env=[dict(nombre="OPENAI_API_KEY", valor="x" * 4001)]),
    dict(env=[dict(nombre="OPENAI_API_KEY", valor="x"), dict(nombre="OPENAI_API_KEY", valor="y")]),
    dict(modelo="-inject"), dict(modelo=["wrong"]), dict(env="wrong"),
    dict(extra="unknown"),
])
def test_invalid_or_injectable_provider_never_changes_registry(store, api, cipher, changes):
    response = save(api, **changes)
    assert response.status_code == 400
    assert not (api.app.state.engine / "providers.json").exists()


@pytest.mark.parametrize("endpoint", ["http://external.example", "https://user:pass@external.example",
                                      "https://external.example/?private=key", "file:///private"])
def test_unsafe_endpoints_never_persist(store, api, cipher, endpoint):
    response = save(api, env=[dict(nombre="OPENAI_API_KEY", valor="synthetic"),
                             dict(nombre="OPENAI_BASE_URL", valor=endpoint)])
    assert response.status_code == 400
    assert not (api.app.state.engine / "providers.json").exists()


def test_plaintext_migration_is_explicit_atomic_and_does_not_make_plaintext_backups(store, api, cipher):
    path = api.app.state.engine / "providers.json"
    write_json(path, {"old": dict(adaptador="claude", env={"CLI_API_KEY": "legacy-private-key"})})
    assert config(api).json()["propios"][0]["env"][0]["protegida"] is False
    assert api.post("/api/proveedores/proteger", json={}).json() == dict(ok=True, proveedores=1)
    assert "legacy-private-key" not in path.read_text()
    assert not path.with_name(path.name + ".previous").exists()
    assert api.post("/api/proveedores/borrar", json=dict(nombre="old")).json() == dict(ok=True)
    assert json.loads(path.read_text()) == {}
    assert api.post("/api/proveedores/borrar", json=dict(nombre="old")).status_code == 400


def test_provider_protection_http_requires_local_auth_and_preserves_malformed_configuration(api):
    path = api.app.state.engine / "providers.json"
    path.write_text("{broken")
    assert api.post("/api/proveedores/proteger", json={},
                    headers={"x-factory-token": "invalid"}).status_code == 403
    assert api.post("/api/proveedores/proteger", json={}, headers={
        "x-factory-token": api.headers["x-factory-token"],
        "origin": "http://evil.invalid",
    }).status_code == 403
    response = api.post("/api/proveedores/proteger", json={})
    assert response.status_code == 503
    assert path.read_text() == "{broken"


def test_protection_failure_preserves_original_bytes_and_hides_secrets(store, api, monkeypatch):
    path = api.app.state.engine / "providers.json"
    write_json(path, {"old": dict(adaptador="claude", env={"CLI_API_KEY": "legacy-private-key"})})
    before = path.read_bytes()
    def fail(*args):
        raise ProtectionError("synthetic-private-key")
    monkeypatch.setattr("factory_api.provider_store.protect", fail)
    response = save(api)
    assert response.status_code == 503 and "synthetic-private-key" not in response.text
    assert path.read_bytes() == before


def test_external_edit_during_encryption_is_preserved_instead_of_overwritten(store, api, cipher, monkeypatch):
    path = api.app.state.engine / "providers.json"
    external = b'{"external":{"adaptador":"claude","env":{}}}'
    def changed(value, name):
        path.write_bytes(external)
        return cipher(value, name)
    monkeypatch.setattr("factory_api.provider_store.protect", changed)
    assert save(api).status_code == 409
    assert path.read_bytes() == external


def test_exact_secret_length_and_local_endpoints_remain_supported(store, api, cipher):
    assert save(api, env=[dict(nombre="OPENAI_API_KEY", valor="x" * 4000),
                         dict(nombre="OPENAI_BASE_URL", valor="http://127.0.0.1:1234/v1")]).status_code == 200
    assert config(api).json()["propios"][0]["env"][1]["fin"] == ""
    assert save(api, name="local", adaptador="ollama", env=[]).status_code == 200
    assert save(api, name="local", adaptador="ollama",
                env=[dict(nombre="OLLAMA_BASE_URL", valor="https://external.example")]).status_code == 400


def test_linked_provider_registry_is_never_read_or_replaced(store, api, cipher):
    path = api.app.state.engine / "providers.json"
    target = store.home / "external-providers.json"
    target.write_text("{}")
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("Windows symlink privilege unavailable")
    assert config(api).status_code == 409 and save(api).status_code == 409
    assert path.is_symlink() and target.read_text() == "{}"


@pytest.mark.parametrize("raw", [b'{"private-secret":', b'[]', b'{"a":{},"a":{}}',
                                  b'{"custom":{"adaptador":"claude","env":{"PATH":"private"}}}'])
def test_corrupt_registry_preserved_on_reads_and_writes(store, api, cipher, raw):
    path = api.app.state.engine / "providers.json"
    path.write_bytes(raw)
    for response in (config(api), save(api), api.post("/api/proveedores/proteger", json={})):
        assert response.status_code == 503 and "private-secret" not in response.text
    assert path.read_bytes() == raw


def test_concurrent_native_writers_are_serialized_without_lost_aliases(store, api, cipher):
    service = ProviderStore(api.app.state.engine)
    def add(number):
        return service.mutate("guardar", dict(nombre=f"alias{number}", adaptador="claude", modelo="", env=[]))
    with ThreadPoolExecutor(max_workers=4) as executor:
        assert len(list(executor.map(add, range(20)))) == 20
    assert len(service.load()) == 20
    assert save(api).status_code == 400
    assert api.post("/api/proveedores/proteger", json={"unknown":True}).status_code == 400


@pytest.mark.skipif(os.name != "nt", reason="DPAPI CurrentUser requires Windows")
def test_real_windows_dpapi_writes_interoperable_encrypted_values(store, api):
    assert save(api).status_code == 200
    path = api.app.state.engine / "providers.json"
    value = json.loads(path.read_text())["custom"]["env"]["OPENAI_API_KEY"]
    assert unprotect(value) == "synthetic-private-key"
    assert "synthetic-private-key" not in path.read_text()
