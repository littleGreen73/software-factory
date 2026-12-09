"""Paridad de project-backup.test.js: copia offline, restauracion e inspeccion Git del proyecto."""
import errno
import json
import os
import subprocess
import sys

import pytest

from factory_api.document_index import DocumentIndex
from factory_api.history_index import HistoryIndex
from factory_api.markdown import MarkdownStore
from factory_core import project_backup
from factory_core.configuration import Project
from factory_core.directory_links import directory_link
from factory_core.models import Configuration
from factory_core.project_backup import (BackupError, backup_project, inspect_project_git,
                                         rename_with_retry, restore_project)

SRC = os.path.join(os.path.dirname(__file__), "..", "src")


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=Fixture", "-c",
                           "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
                          check=True, capture_output=True, text=True, timeout=60).stdout


def cli(*args):
    env = dict(os.environ, PYTHONPATH=SRC)
    return subprocess.run([sys.executable, "-m", "factory_core.project_backup", *map(str, args)],
                          capture_output=True, text=True, env=env, timeout=60)


def project(root, name="project"):
    home = root / name
    (home / "vault").mkdir(parents=True)
    (home / "factory.psd1").write_text("@{}", encoding="utf-8")
    return home


def store(home):
    return MarkdownStore(Project("demo", home, home / "vault", home / "target", Configuration()))


def test_backup_restores_sources_histories_and_budgets_rebuilding_the_index(tmp_path):
    root = tmp_path.resolve()
    home = project(root)
    (home / ".factory" / "chat").mkdir(parents=True)
    (home / "vault" / "nota.md").write_text("# Nota\nContenido", encoding="utf-8")
    (home / ".factory" / "budget.json").write_text(
        '{"version":1,"total":{"calls":3,"costUSD":0.1,"unknown":2},"tasks":{},"pending":{}}', encoding="utf-8")
    (home / ".factory" / "chat" / "abc123.jsonl").write_text(
        '{"rol":"usuario","texto":"Pregunta"}\n{"rol":"asistente","texto":"Respuesta"}\n', encoding="utf-8")
    (home / ".factory" / "state.json").write_text(
        json.dumps({"status": "pausada", "task": str(home / "vault" / "nota.md")}), encoding="utf-8")
    with DocumentIndex(store(home)) as index:
        index.sync()
    backup, restored = root / "backup", root / "restored"
    with pytest.raises(BackupError, match="offline"):
        backup_project(home, backup)
    backup_project(home, backup, offline=True)
    assert not (backup / ".factory" / "documents.sqlite").exists()
    with pytest.raises(BackupError, match="existe"):
        backup_project(home, backup, offline=True)
    restore_project(backup, restored, offline=True)
    assert (restored / "vault" / "nota.md").read_text(encoding="utf-8") == "# Nota\nContenido"
    state = json.loads((restored / ".factory" / "state.json").read_text(encoding="utf-8"))
    assert state["task"] == str(restored / "vault" / "nota.md")
    assert json.loads((restored / ".factory" / "budget.json").read_text(encoding="utf-8"))["total"]["calls"] == 3
    with DocumentIndex(store(restored)) as index:
        index.sync()
        assert index.search("contenido")["total"] == 1
        assert len(HistoryIndex(index.db, restored).conversation("abc123")["records"]) == 2
    (backup / "vault" / "nota.md").write_text("dañado", encoding="utf-8")
    with pytest.raises(BackupError, match="verificación"):
        restore_project(backup, root / "bad-restore", offline=True)
    assert not (root / "bad-restore").exists()
    with pytest.raises(BackupError, match="dentro"):
        backup_project(home, home / "nested", offline=True)
    (home / ".factory" / "state.json").write_text('{"status":"en curso"}', encoding="utf-8")
    with pytest.raises(BackupError, match="activo"):
        backup_project(home, root / "active", offline=True)


def test_restore_rejects_traversal_and_incoherent_worktree_metadata(tmp_path):
    home, backup = project(tmp_path), tmp_path / "backup"
    backup_project(home, backup, offline=True)
    manifest_file = backup / "backup-manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["entries"][0]["ruta"] = "vault/../../fuera.md"
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BackupError, match="Ruta inválida"):
        restore_project(backup, tmp_path / "restored", offline=True)
    worktree = home / "target" / ".git" / "worktrees" / "T-1"
    worktree.mkdir(parents=True)
    (worktree / "gitdir").write_text("ruta externa", encoding="utf-8")
    report = inspect_project_git(home)
    assert report["compatible"] is False
    assert any(f["code"] == "external-worktree" and f["severity"] == "blocker" for f in report["findings"])
    with pytest.raises(BackupError, match="Disposición Git no recuperable automáticamente"):
        backup_project(home, tmp_path / "linked", offline=True)
    assert not (tmp_path / "linked").exists()


def test_git_inspection_is_read_only_and_hides_remote_urls(tmp_path):
    root = tmp_path.resolve()
    home = project(root)
    target = home / "target"
    target.mkdir()
    git(target, "init", "-q", "-b", "main")
    (target / "base.txt").write_text("Base", encoding="utf-8")
    git(target, "add", ".")
    git(target, "commit", "-qm", "Fixture")
    git(target, "remote", "add", "origin", "https://example.invalid/repo.git")
    git(target, "remote", "add", "PrRemote", "https://example.invalid/pr.git")
    git(target, "checkout", "-q", "--detach", "HEAD")
    config_before = (target / ".git" / "config").read_bytes()
    head_before = (target / ".git" / "HEAD").read_bytes()
    report = inspect_project_git(home)
    assert report["compatible"] is True and report["branch"] is None
    assert report["remotes"] == ["origin", "PrRemote"]
    assert any(f["code"] == "detached-head" and f["severity"] == "warning" for f in report["findings"])
    assert any(f["code"] == "remotes-preserved" for f in report["findings"])
    assert "example.invalid" not in json.dumps(report)
    assert (target / ".git" / "config").read_bytes() == config_before
    assert (target / ".git" / "HEAD").read_bytes() == head_before
    result = cli("inspect", home)
    assert result.returncode == 0 and json.loads(result.stdout)["remotes"] == ["origin", "PrRemote"]
    backup, restored = root / "backup", root / "restored"
    created = backup_project(home, backup, offline=True)
    assert any(f["code"] == "detached-head" for f in created["warnings"])
    restore_project(backup, restored, offline=True)
    assert git(restored / "target", "rev-parse", "HEAD") == git(target, "rev-parse", "HEAD")
    assert git(restored / "target", "remote").split() == ["PrRemote", "origin"]


def test_git_inspection_explains_external_gitdirs_and_nested_repositories(tmp_path):
    root = tmp_path.resolve()
    home = project(root)
    target, external = home / "target", root / "external.git"
    target.mkdir()
    external.mkdir()
    (target / ".git").write_text(f"gitdir: {external}\n", encoding="utf-8")
    pointer_before = (target / ".git").read_bytes()
    report = inspect_project_git(home)
    assert report["compatible"] is False
    assert any(f["code"] == "external-gitdir" and "no sigue ni copia almacenes externos" in f["message"]
               for f in report["findings"])
    with pytest.raises(BackupError, match="Disposición Git no recuperable automáticamente"):
        backup_project(home, root / "external-backup", offline=True)
    assert (target / ".git").read_bytes() == pointer_before
    assert not (root / "external-backup").exists()
    (target / ".git").unlink()
    git(target, "init", "-q", "-b", "main")
    (target / "vendor" / "submodule").mkdir(parents=True)
    (target / "vendor" / "submodule" / ".git").write_text("gitdir: ../.git/modules/submodule\n", encoding="utf-8")
    report = inspect_project_git(home)
    assert report["compatible"] is False
    assert any(f["code"] == "nested-git-repository" and "submódulo" in f["message"] for f in report["findings"])


def test_git_inspection_blocks_credentials_alternates_and_non_directory_target(tmp_path):
    root = tmp_path.resolve()
    home = project(root)
    target = home / "target"
    git_dir = target / ".git"
    (git_dir / "objects" / "info").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "config").write_text('[remote "origin"]\n\turl = https://super-secret-token@example.invalid/repo.git\n',
                                    encoding="utf-8")
    (git_dir / "objects" / "info" / "alternates").write_text("C:/private/objects\n", encoding="utf-8")
    config_before = (git_dir / "config").read_bytes()
    alternates_before = (git_dir / "objects" / "info" / "alternates").read_bytes()
    report = inspect_project_git(home)
    assert report["compatible"] is False
    codes = {f["code"] for f in report["findings"]}
    assert {"remote-credentials", "git-alternates"} <= codes
    for secret in ("super-secret-token", "example.invalid", "C:/private"):
        assert secret not in json.dumps(report)
    assert (git_dir / "config").read_bytes() == config_before
    assert (git_dir / "objects" / "info" / "alternates").read_bytes() == alternates_before
    result = cli("inspect", home)
    assert result.returncode == 2
    assert "super-secret-token" not in result.stdout and "example.invalid" not in result.stdout
    assert json.loads(result.stdout)["compatible"] is False
    with pytest.raises(BackupError, match="Disposición Git no recuperable automáticamente"):
        backup_project(home, root / "credential-backup", offline=True)
    import shutil
    shutil.rmtree(target)
    target.write_text("not a directory", encoding="utf-8")
    report = inspect_project_git(home)
    assert report["compatible"] is False
    assert any(f["code"] == "target-not-directory" for f in report["findings"])


def test_portable_worktrees_resume_at_restored_paths_without_touching_source_pointers(tmp_path):
    root = tmp_path.resolve()
    home = project(root)
    target, worktree = home / "target", home / "work" / "T-1"
    target.mkdir()
    (home / ".factory").mkdir()
    git(target, "init", "-q", "-b", "main")
    (target / "base.txt").write_text("Base", encoding="utf-8")
    git(target, "add", ".")
    git(target, "commit", "-qm", "Fixture")
    git(target, "worktree", "add", "-q", "-b", "factory/T-1", str(worktree))
    (worktree / "base.txt").write_text("Borrador sin confirmar", encoding="utf-8")
    (home / ".factory" / "state.json").write_text(json.dumps(
        {"status": "interrumpida", "id": "T-1", "nextStage": "build", "worktree": str(worktree)}), encoding="utf-8")
    source_pointer = (worktree / ".git").read_text(encoding="utf-8")
    source_config = (target / ".git" / "config").read_text(encoding="utf-8")
    backup, restored = root / "backup", root / "restored"
    backup_project(home, backup, offline=True)
    restore_project(backup, restored, offline=True)
    restored_work, restored_target = restored / "work" / "T-1", restored / "target"
    assert git(restored_work, "branch", "--show-current").strip() == "factory/T-1"
    assert "M base.txt" in git(restored_work, "status", "--porcelain")
    assert git(restored_work, "rev-parse", "HEAD") == git(worktree, "rev-parse", "HEAD")
    assert str(home) not in git(restored_target, "worktree", "list", "--porcelain")
    assert json.loads((restored / ".factory" / "state.json").read_text(encoding="utf-8"))["worktree"] == str(restored_work)
    assert (worktree / ".git").read_text(encoding="utf-8") == source_pointer
    assert (target / ".git" / "config").read_text(encoding="utf-8") == source_config


def test_backup_canonicalizes_aliases_with_the_native_realpath(tmp_path):
    # Node: realpathSync.native frente a los alias 8.3 de Windows. Python usa os.path.realpath,
    # que en Windows resuelve nombres cortos y uniones; aqui se prueba con un alias enlazado.
    real_root = tmp_path.resolve()
    home = project(real_root)
    (home / "vault" / "note.md").write_text("# Synthetic", encoding="utf-8")
    alias = real_root / "alias"
    directory_link(alias, home)
    (home / ".factory").mkdir()
    (home / ".factory" / "state.json").write_text(
        json.dumps({"status": "pausada", "task": str(alias / "vault" / "note.md")}), encoding="utf-8")
    backup = real_root / "backup"
    backup_project(alias, backup, offline=True)
    manifest = json.loads((backup / "backup-manifest.json").read_text(encoding="utf-8"))
    assert manifest["sourceHome"] == os.path.realpath(home)
    assert manifest["sourceHomeAlias"] == str(alias)
    restored = real_root / "restored"
    restore_project(backup, restored, offline=True)
    task = json.loads((restored / ".factory" / "state.json").read_text(encoding="utf-8"))["task"]
    assert task == os.path.join(os.path.realpath(restored), "vault", "note.md")


def test_adopted_vault_becomes_an_independent_copy_and_cannot_host_the_destination(tmp_path):
    home, vault, alias = tmp_path / "project", tmp_path / "knowledge", tmp_path / "alias"
    home.mkdir()
    vault.mkdir()
    (home / "factory.psd1").write_text("@{}", encoding="utf-8")
    (vault / "nota.md").write_text("# Adoptada", encoding="utf-8")
    directory_link(home / "vault", vault)
    directory_link(alias, vault)
    with pytest.raises(BackupError, match="dentro"):
        backup_project(home, alias / "nested", offline=True)
    backup, restored = tmp_path / "backup", tmp_path / "restored"
    backup_project(home, backup, offline=True)
    restore_project(backup, restored, offline=True)
    assert not project_backup.is_link(str(restored / "vault"))
    assert (restored / "vault" / "nota.md").read_text(encoding="utf-8") == "# Adoptada"


@pytest.mark.parametrize("change", ["edit", "add", "delete"])
def test_backup_rejects_late_changes_before_publishing_any_copy(tmp_path, monkeypatch, change):
    root = tmp_path.resolve()
    home, backup = project(root, change), root / f"{change}-backup"
    first, last = home / "vault" / "a.md", home / "vault" / "z.md"
    first.write_text("Original", encoding="utf-8")
    last.write_text("Last", encoding="utf-8")
    original = project_backup.copy_file

    def racing_copy(source, destination):
        original(source, destination)
        if source != str(last):
            return
        if change == "edit":
            first.write_text("Modified", encoding="utf-8")
        elif change == "add":
            (home / "vault" / "new.md").write_text("Added", encoding="utf-8")
        else:
            first.unlink()

    monkeypatch.setattr(project_backup, "copy_file", racing_copy)
    with pytest.raises(BackupError, match="cambió durante la copia"):
        backup_project(home, backup, offline=True)
    assert not backup.exists()
    assert not any(p.name.startswith(f"{change}-backup.partial-") for p in root.iterdir())
    assert last.read_text(encoding="utf-8") == "Last"


def test_final_rename_retries_transient_locks_and_gives_up_on_real_errors(tmp_path):
    def failing(codes):
        calls = []

        def rename(source, target):
            calls.append(1)
            code = codes[len(calls) - 1] if len(calls) <= len(codes) else None
            if code:
                raise OSError(code, os.strerror(code))
        return calls, rename

    missing_target = str(tmp_path / "no-existe")
    calls, rename = failing([errno.EPERM, errno.EBUSY])
    rename_with_retry("a", missing_target, delay=0, rename=rename)
    assert len(calls) == 3
    calls, rename = failing([errno.ENOENT])
    with pytest.raises(OSError) as error:
        rename_with_retry("a", "b", delay=0, rename=rename)
    assert error.value.errno == errno.ENOENT and len(calls) == 1
    calls, rename = failing([errno.EPERM] * 8)
    with pytest.raises(OSError) as error:
        rename_with_retry("a", missing_target, attempts=3, delay=0, rename=rename)
    assert error.value.errno == errno.EPERM and len(calls) == 3
