import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_api import project_creation as creation
from factory_core.configuration import load_configuration
from factory_core.directory_links import directory_link
from factory_core.mutations import MARKER, MutationError, ensure_no_mutation
from factory_core.storage import read_json
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "factory"
    engine = root / "engine"
    engine.mkdir(parents=True)
    shutil.copytree(ROOT / "template", root / "template")
    shutil.copy2(ROOT / "engine" / "vault-required.json", engine / "vault-required.json")
    shutil.copy2(ROOT / "engine" / "VERSION", engine / "VERSION")
    shutil.copy2(ROOT / "engine" / "package.json", engine / "package.json")
    registry = engine / "projects.json"
    registry.write_text("{}")
    projects = tmp_path / "projects"
    token = "abcdef01" * 8
    app = create_app(engine, registry, token=token, projects_root=projects)
    with TestClient(app, base_url="http://127.0.0.1:5680",
                    headers={"x-factory-token": token}) as session:
        yield session, root, projects, registry


def new(setup, **opts):
    return setup[0].post("/api/projects/new", json=dict(name="synthetic") | opts)


def check(setup, **opts):
    return setup[0].post("/api/projects/check", json=dict(name="synthetic") | opts)


def local_repo(path):
    path.mkdir()
    creation.git("init", "--quiet", "-b", "main", str(path))
    (path / "source.txt").write_text("original")
    creation.git("add", ".", cwd=path)
    creation.git("-c", "user.name=fixture", "-c", "user.email=fixture@invalid",
                 "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "fixture", cwd=path)
    return path


def files(root):
    return {str(path.relative_to(root)): path.read_bytes()
            for path in root.rglob("*") if path.is_file() and not path.is_relative_to(root / ".git")}


def test_native_directory_junction_preserves_target_and_can_be_removed_without_traversal(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "private.txt").write_text("keep")
    link = tmp_path / "link"
    directory_link(link, target)
    assert link.resolve() == target and (link / "private.txt").read_text() == "keep"
    if link.is_symlink():
        link.unlink()
    else:
        link.rmdir()
    assert (target / "private.txt").read_text() == "keep"


def test_check_creates_no_files_and_rejects_bad_names_and_injection(setup):
    client, root, projects, registry = setup
    before = files(root)
    response = check(setup)
    assert response.status_code == 200 and response.json()["ok"]
    assert not projects.exists() and files(root) == before
    for opts in (dict(name="../outside"), dict(name="two words"), dict(repo="--upload-pack=bad"),
                 dict(repo="ext::bad"), dict(baseBranch="../main"), dict(testCmd="echo 'bad'"),
                 dict(repoMode="enlazar"), dict(sharedVault=True)):
        response = check(setup, **opts)
        assert response.status_code == 200 and not response.json()["ok"], response.text
    assert check(setup, runTests="true").status_code == 400
    assert check(setup, command="arbitrary").status_code == 400
    assert not projects.exists()


def test_create_new_project_uses_native_git_and_preserves_template_settings(setup, monkeypatch):
    commands = []
    original = creation.command
    def observe(args, **kwargs):
        commands.append(args)
        assert args[0] == "git"
        return original(args, **kwargs)
    monkeypatch.setattr(creation, "command", observe)
    response = new(setup, testCmd="echo synthetic", baseBranch="develop")
    assert response.status_code == 201, response.text
    _, root, projects, registry = setup
    home = projects / "synthetic"
    cfg = load_configuration(home / "factory.psd1")
    assert cfg.ProjectName == "synthetic" and cfg.TestCmd == "echo synthetic" and cfg.BaseBranch == "develop"
    assert cfg.AutoPR is False and cfg.PrRemote == "origin"
    assert creation.git("branch", "--show-current", cwd=home / "target") == "develop"
    assert (home / "vault" / "AGENTS.md").exists()
    assert read_json(registry) == dict(synthetic=str(home))
    assert read_json(root / "engine" / ".factory" / "project-create.json")["phase"] == "complete"
    assert not (root / "engine" / MARKER).exists()
    assert new(setup).status_code == 409
    assert not (home / ".factory" / "budget.json").exists()


@pytest.mark.parametrize("mode", ["clonar", "enlazar"])
def test_existing_repo_and_vault_are_preserved_and_only_missing_structure_is_added(setup, tmp_path, mode):
    repo = local_repo(tmp_path / "source")
    vault = tmp_path / "knowledge"
    vault.mkdir()
    convention = vault / "03_Arquitectura_y_Codigo" / "CONVENCIONES.md"
    convention.parent.mkdir()
    convention.write_bytes(b"\xef\xbb\xbf# Custom\r\n")
    before_repo = files(repo)
    original_config = (repo / ".git" / "config").read_bytes()
    original_index = (repo / ".git" / "index").read_bytes()
    response = new(setup, repo=str(repo), repoMode=mode, vault=str(vault), testCmd="echo synthetic")
    assert response.status_code == 201, response.text
    home = setup[2] / "synthetic"
    assert (home / "vault").resolve() == vault
    assert (home / "target").resolve() == repo if mode == "enlazar" else (home / "target").resolve() != repo
    assert convention.read_bytes() == b"\xef\xbb\xbf# Custom\r\n"
    assert (vault / "prompts" / "lecciones_conocimiento.md").exists()
    assert files(repo) == before_repo
    assert (repo / ".git" / "config").read_bytes() == original_config
    assert (repo / ".git" / "index").read_bytes() == original_index


def test_shared_vault_updates_owners_and_old_tasks_without_touching_other_settings(setup, tmp_path):
    response = new(setup, name="first")
    assert response.status_code == 201
    first = setup[2] / "first"
    vault = first / "vault"
    pending = vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending"
    pending.mkdir(exist_ok=True, parents=True)
    (pending / "T-1-old.md").write_bytes(b"---\r\nid: T-1\r\n---\r\nold")
    (pending / "T-2-owned.md").write_text("---\nproyecto: first\n---\nkeep")
    original = (first / "factory.psd1").read_bytes()
    assert not check(setup, name="second", vault=str(vault)).json()["ok"]
    response = new(setup, name="second", vault=str(vault), sharedVault=True)
    assert response.status_code == 201, response.text
    cfg = load_configuration(first / "factory.psd1")
    assert cfg.SharedVault and cfg.ProjectName == "first"
    assert cfg.AutoPR is False and cfg.PrRemote == "origin"
    assert b"AutoPR          = $false" in original and b"AutoPR          = $false" in (first / "factory.psd1").read_bytes()
    assert "proyecto: first" in (pending / "T-1-old.md").read_text()
    assert (pending / "T-2-owned.md").read_text() == "---\nproyecto: first\n---\nkeep"
    assert load_configuration(setup[2] / "second" / "factory.psd1").SharedVault


def test_interrupted_preparation_is_preserved_and_blocks_motor_without_registering(setup, monkeypatch):
    def interrupted(home, *args):
        home.mkdir()
        (home / "keep.txt").write_text("partial")
        raise OSError("private-error")
    monkeypatch.setattr(creation, "prepare_home", interrupted)
    response = new(setup)
    assert response.status_code == 409 and "private-error" not in response.text
    home = setup[2] / "synthetic"
    assert (home / "keep.txt").read_text() == "partial"
    assert read_json(setup[3]) == {}
    with pytest.raises(MutationError):
        ensure_no_mutation(setup[1] / "engine")
    assert "recuperacion manual" in new(setup).json()["error"]


def test_partial_external_edits_resume_same_request_and_preserve_concurrent_conflict(setup, tmp_path, monkeypatch):
    vault = tmp_path / "adopted"
    vault.mkdir()
    original = creation.exclusive_write
    attempts = []
    def interrupted(path, raw):
        if path.is_relative_to(vault):
            attempts.append(path)
            if len(attempts) == 2:
                raise OSError("synthetic crash")
        return original(path, raw)
    monkeypatch.setattr(creation, "exclusive_write", interrupted)
    response = new(setup, vault=str(vault))
    assert response.status_code == 409
    assert attempts[0].is_file() and read_json(setup[3]) == {}
    conflict = attempts[1]
    conflict.parent.mkdir(parents=True, exist_ok=True)
    conflict.write_text("external content")
    monkeypatch.setattr(creation, "exclusive_write", original)
    response = new(setup, vault=str(vault))
    assert response.status_code == 409 and "Cambio externo" in response.text
    assert conflict.read_text() == "external content"
    assert read_json(setup[3]) == {}
    assert new(setup, name="different").status_code == 409


def test_failed_registry_publication_resumes_without_recloning_or_replacing_vault(setup, monkeypatch):
    original = creation.write_json
    def interrupted(path, value, **kwargs):
        if path == setup[3]:
            raise OSError("synthetic registry error")
        return original(path, value, **kwargs)
    monkeypatch.setattr(creation, "write_json", interrupted)
    assert new(setup).status_code == 409
    home = setup[2] / "synthetic"
    (home / "vault" / "custom.md").write_text("keep")
    monkeypatch.setattr(creation, "write_json", original)
    response = new(setup)
    assert response.status_code == 201, response.text
    assert (home / "vault" / "custom.md").read_text() == "keep"
    assert read_json(setup[3]) == dict(synthetic=str(home))


def test_http_authentication_and_errors_never_create_project(setup):
    client = setup[0]
    assert client.post("/api/projects/new", json=dict(name="x"),
                       headers={"x-factory-token": ""}).status_code == 403
    response = new(setup, name="bad name")
    assert response.status_code == 409 and response.json()["comprobacion"]["ok"] is False
    assert read_json(setup[3]) == {}


@pytest.mark.parametrize("name", ["CON", "nul", "LPT1", "COM9"])
def test_windows_device_names_are_rejected_before_creation(setup, name):
    assert check(setup, name=name).json()["ok"] is False
    assert new(setup, name=name).status_code == 409
    assert read_json(setup[3]) == {}


def test_shared_owner_named_vault_is_not_confused_with_vault_file_edits(setup):
    assert new(setup, name="vault").status_code == 201
    owner = setup[2] / "vault"
    response = new(setup, name="another", vault=str(owner / "vault"), sharedVault=True)
    assert response.status_code == 201, response.text
    assert load_configuration(owner / "factory.psd1").SharedVault
    assert not (owner / "vault" / "factory.psd1").exists()


def test_completed_journal_with_pending_marker_finishes_same_transaction(setup, monkeypatch):
    original = creation.clear_marker
    def interrupted(*args):
        raise OSError("crash after registration")
    monkeypatch.setattr(creation, "clear_marker", interrupted)
    assert new(setup).status_code == 409
    assert read_json(setup[3]) == {"synthetic": str(setup[2] / "synthetic")}
    monkeypatch.setattr(creation, "clear_marker", original)
    assert new(setup).status_code == 201
    assert not (setup[1] / "engine" / MARKER).exists()
    assert new(setup).status_code == 409


def test_adopted_vault_wrong_type_is_rejected_without_writes(setup, tmp_path):
    vault = tmp_path / "wrong-type"
    vault.mkdir()
    (vault / "prompts").write_text("do not replace")
    response = check(setup, vault=str(vault))
    assert response.status_code == 200 and not response.json()["ok"]
    assert new(setup, vault=str(vault)).status_code == 409
    assert (vault / "prompts").read_text() == "do not replace"
    assert not setup[2].exists()


def test_run_tests_is_explicit_and_never_implicitly_run_during_creation(setup, tmp_path):
    repo = local_repo(tmp_path / "test-source")
    command = 'echo synthetic > "baseline marker.txt"'
    assert check(setup, repo=str(repo), testCmd=command).json()["ok"]
    assert not (repo / "baseline marker.txt").exists()
    response = check(setup, repo=str(repo), testCmd=command, runTests=True)
    assert response.status_code == 200 and response.json()["ok"], response.text
    assert (repo / "baseline marker.txt").read_text().strip() == "synthetic"
    (repo / "baseline marker.txt").unlink()
    assert new(setup, repo=str(repo), testCmd=command, runTests=True).status_code == 201
    assert not (repo / "baseline marker.txt").exists()


def test_remote_check_uses_only_allowed_transport_and_does_not_run_provider(setup, monkeypatch):
    calls = []
    def fake(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("ls-remote", "--heads"):
            return "a" * 40 + "\trefs/heads/main\n"
        return "main"
    monkeypatch.setattr(creation, "git", fake)
    response = check(setup, repo="https://synthetic.invalid/empty.git")
    assert response.status_code == 200 and response.json()["ok"]
    assert any(args[:2] == ("ls-remote", "--heads") for args in calls)
    assert not setup[2].exists()
    assert not check(setup, repo="ext::arbitrary").json()["ok"]


def test_retry_rejects_retargeted_adopted_junction_before_external_writes(setup, tmp_path, monkeypatch):
    vault, other = tmp_path / "first-vault", tmp_path / "other-vault"
    vault.mkdir()
    other.mkdir()
    alias = tmp_path / "selected-vault"
    directory_link(alias, vault)
    original = creation.write_json
    def interrupted(path, value, **kwargs):
        if path == setup[3]:
            raise OSError("synthetic interrupt")
        return original(path, value, **kwargs)
    monkeypatch.setattr(creation, "write_json", interrupted)
    assert new(setup, vault=str(alias)).status_code == 409
    if alias.is_symlink():
        alias.unlink()
    else:
        alias.rmdir()
    directory_link(alias, other)
    monkeypatch.setattr(creation, "write_json", original)
    response = new(setup, vault=str(alias))
    assert response.status_code == 409 and "boveda de alta cambio" in response.text
    assert list(other.iterdir()) == [] and read_json(setup[3]) == {}


def test_global_lock_cannot_be_a_junction_or_symlink(setup, tmp_path):
    control = setup[1] / "engine" / ".factory"
    control.mkdir()
    external = tmp_path / "outside-control"
    external.mkdir()
    directory_link(control / "global-run.lock", external)
    assert new(setup).status_code == 409
    assert read_json(setup[3]) == {} and list(external.iterdir()) == []
