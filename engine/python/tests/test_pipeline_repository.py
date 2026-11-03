import subprocess
from pathlib import Path

import pytest

from factory_core.integrity import IntegrityViolation, RestoreFailure, Snapshot
from factory_core.repository import Repository, RepositoryError


@pytest.fixture
def repository(tmp_path):
    root = tmp_path / "target"
    root.mkdir()
    subprocess.run(["git", "init", "-b", "main", "--quiet", str(root)],
                   check=True, capture_output=True, timeout=120)
    repo = Repository(root)
    repo.git("config", "user.name", "Factory Test")
    repo.git("config", "user.email", "fixture@invalid")
    (root / "source.txt").write_text("base")
    repo.git("add", ".")
    repo.git("-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "fixture")
    return repo


def test_worktree_idempotence_and_existing_branch_recovery(repository, tmp_path):
    repo = repository
    work = tmp_path / "work"
    path, base = repo.ensure_worktree(work, "T-1", "main")
    assert repo.ensure_worktree(work, "T-1", "main") == (path, base)
    assert repo.branch(path) == "factory/T-1" and repo.head(path) == base
    repo.git("worktree", "remove", str(path))
    assert repo.ensure_worktree(work, "T-1", "main") == (path, base)


def test_orphan_and_foreign_worktree_are_not_adopted(repository, tmp_path):
    work = tmp_path / "work"
    (work / "T-1").mkdir(parents=True)
    (work / "T-1" / "user-file").write_text("preserve")
    with pytest.raises(RepositoryError, match="huerfano"):
        repository.ensure_worktree(work, "T-1", "main")
    assert (work / "T-1" / "user-file").read_text() == "preserve"
    path, _ = repository.ensure_worktree(work, "T-2", "main")
    with pytest.raises(RepositoryError, match="otro worktree"):
        repository.ensure_worktree(tmp_path / "elsewhere", "T-2", "main")
    assert path.exists()


def test_native_commit_and_merge_guards(repository, tmp_path):
    repo = repository
    path, base = repo.ensure_worktree(tmp_path / "work", "T-1", "main")
    (path / "source.txt").write_text("implemented")
    repo.commit_build(path, "T-1", ["source.txt"])
    assert repo.changed_files(path, base) == ["source.txt"]
    reviewed = repo.head(path)
    with pytest.raises(RepositoryError, match="despues"):
        repo.merge("T-1", "main", base, base)
    repo.merge("T-1", "main", reviewed, base)
    assert (repo.path / "source.txt").read_text() == "implemented"
    assert repo.head() != base


def test_inspect_reports_orphans_without_removing_user_files(repository, tmp_path):
    work = tmp_path / "work"
    registered, _ = repository.ensure_worktree(work, "T-1", "main")
    orphan = work / "T-2"
    orphan.mkdir()
    (orphan / "user-file").write_text("preserve")
    report = repository.inspect_worktrees(work)
    assert {row["status"] for row in report} == {"registrado", "huerfano"}
    assert {row["path"] for row in report} == {str(registered), str(orphan.resolve())}
    assert (orphan / "user-file").read_text() == "preserve"


def test_merge_refuses_dirty_or_advanced_base(repository, tmp_path):
    repo = repository
    path, base = repo.ensure_worktree(tmp_path / "work", "T-1", "main")
    (path / "source.txt").write_text("implemented")
    repo.commit_build(path, "T-1", ["source.txt"])
    head = repo.head(path)
    (repo.path / "untracked").write_text("user")
    with pytest.raises(RepositoryError, match="pendientes"):
        repo.merge("T-1", "main", head, base)
    (repo.path / "untracked").unlink()
    repo.git("-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", "base advanced")
    with pytest.raises(RepositoryError, match="base cambio"):
        repo.merge("T-1", "main", head, base)


@pytest.mark.parametrize("task", ["../outside", "-option", "T..1", "T-1.", "T/1"])
def test_git_branch_ids_are_safe(task):
    with pytest.raises(RepositoryError):
        Repository.task_branch(task)


def test_snapshot_restores_content_index_refs_and_new_ignored_files(repository, tmp_path):
    repo = repository
    path, base = repo.ensure_worktree(tmp_path / "work", "T-1", "main")
    (path / ".gitignore").write_text("ignored\n")
    (path / "preexisting").write_text("user unstaged")
    repo.git("add", ".gitignore", cwd=path)
    before_index = repo.git("ls-files", "--stage", cwd=path)
    git_dir = Path(repo.git("rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    with pytest.raises(IntegrityViolation, match="restaurada"):
        with Snapshot([repo.path, git_dir, path]):
            (path / "source.txt").write_text("malicious")
            (path / "ignored").write_text("malicious ignored")
            (path / "preexisting").unlink()
            repo.git("add", "--all", cwd=path)
            repo.git("-c", "commit.gpgsign=false", "commit", "-m", "reviewer must not commit", cwd=path)
            repo.git("branch", "malicious-ref", cwd=path)
            (repo.path / "source.txt").write_text("malicious target")
    assert repo.head(path) == base
    assert repo.git("ls-files", "--stage", cwd=path) == before_index
    assert (path / "preexisting").read_text() == "user unstaged"
    assert not (path / "ignored").exists()
    assert (repo.path / "source.txt").read_text() == "base"
    assert not repo.git("branch", "--list", "malicious-ref")


def test_snapshot_restores_even_when_agent_raises(repository):
    with pytest.raises(IntegrityViolation):
        with Snapshot([repository.path]):
            (repository.path / "source.txt").write_text("bad")
            raise RuntimeError("agent failed")
    assert (repository.path / "source.txt").read_text() == "base"
    with pytest.raises(RuntimeError, match="without mutation"):
        with Snapshot([repository.path]):
            raise RuntimeError("without mutation")


def test_snapshot_size_limit_preserves_original(repository):
    with pytest.raises(IntegrityViolation, match="demasiado grande"):
        Snapshot([repository.path], max_bytes=1)
    assert (repository.path / "source.txt").read_text() == "base"


def test_failed_restoration_preserves_backup_and_never_claims_success(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    root.mkdir()
    file = root / "source"
    file.write_text("before")
    snapshot = Snapshot([root])
    file.write_text("after")
    def denied(*args):
        raise PermissionError("synthetic restore failure")
    monkeypatch.setattr("factory_core.integrity.shutil.copy2", denied)
    with pytest.raises(RestoreFailure, match="conservar copia"):
        snapshot.restore()
    assert snapshot.backup.is_dir() and file.read_text() == "after"
    monkeypatch.undo()
    snapshot.restore()
    snapshot.close()
    assert file.read_text() == "before"


def test_snapshot_restores_file_replaced_by_directory(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    file = root / "source"
    file.write_text("before")
    with pytest.raises(IntegrityViolation, match="restaurada"):
        with Snapshot([root]):
            file.unlink()
            file.mkdir()
            (file / "extra").write_text("bad")
    assert file.read_text() == "before"
