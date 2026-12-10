"""Paridad de la auditoria tecnica: consultas git reutilizadas y renovadas al cambiar el repo (estado.test.js 5)."""
import subprocess
import time

from factory_api import technical_audit as audit_module
from factory_api.records import ProjectSource
from factory_api.technical_audit import clear_git_snapshots, git_snapshot, technical_audit


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True)


def commit(target, name, message):
    (target / name).write_text(name, encoding="utf-8")
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", message)


def audit(target):
    source = ProjectSource(documents={}, tasks=[dict(k="done", id="T-001", archivo="T-001-a.md")], specs=[],
                           excluded_task_ids=frozenset())
    return technical_audit(source, git_snapshot(target))


def test_audit_reuses_git_queries_and_renews_them_when_the_repo_changes(tmp_path, monkeypatch):
    clear_git_snapshots()
    target = tmp_path / "target"
    target.mkdir()
    git(target, "init", "-q", "-b", "main")
    commit(target, "a.txt", "T-001: a")
    calls = []
    real = audit_module._git_snapshot
    monkeypatch.setattr(audit_module, "_git_snapshot", lambda *a: calls.append(a) or real(*a))
    assert audit(target)["commits"]["total"] == 1
    started = time.perf_counter()
    audit(target)
    assert len(calls) == 1 and time.perf_counter() - started < 0.2
    commit(target, "b.txt", "T-002: b")
    renewed = audit(target)
    assert renewed["commits"]["total"] == 2 and renewed["commits"]["ids"]["T-002"] and len(calls) == 2
    git(target, "checkout", "-q", "-b", "factory/T-003")
    commit(target, "c.txt", "T-003: c")
    git(target, "checkout", "-q", "main")
    assert audit(target)["ramasSinFusionar"] == ["factory/T-003"]
    (target / "d.txt").write_text("d", encoding="utf-8")
    git(target, "add", "-A")
    assert audit(target)["limpio"] is False
    clear_git_snapshots()
