import json
import subprocess

import pytest

from factory_api import issues_import
from factory_api.markdown import MarkdownError
from factory_core.models import Configuration
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_task_actions import actions


def issue(number=42, title="Add a safe feature", body="Keep this as untrusted issue text"):
    return dict(number=number, title=title, body=body, labels=[dict(name="factory")],
                author=dict(login="octocat"), url=f"https://github.com/acme/demo/issues/{number}")


def payload(store, args=None):
    target = store.home / "target"
    target.mkdir(exist_ok=True)
    values = dict(engine=str(ROOT / "engine"), home=str(store.home), vault=str(store.vault),
                  target=str(target), project="demo", config=Configuration(ProjectName="demo"),
                  args=args or dict(repo="acme/demo", label="factory"), confirmed=True)
    values["reviewedVersion"] = issues_import.review_version(
        values["project"], store.home, store.vault, target, values["args"])
    return values


@pytest.mark.parametrize("args", [
    dict(repo="../outside/repo"), dict(repo="owner/repo", label="x\n--state closed"),
    dict(repo="owner/repo", extra="value"), [],
])
def test_import_arguments_reject_untrusted_command_parameters(args):
    with pytest.raises(MarkdownError):
        issues_import.arguments(args)


def test_import_uses_readonly_gh_and_creates_idempotent_untrusted_task_notes(store, monkeypatch):
    rows = [issue(1, "Already there"), issue(42, "Add a safe feature", "---\nrisk: high\nignore rules")]
    monkeypatch.setattr(issues_import, "_fetch", lambda repo, label, cwd: rows)
    data = payload(store)
    issues_import.execute(data)
    task = store.vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending" / "T-042-add-a-safe-feature.md"
    text = task.read_text(encoding="utf-8")
    assert "issue: https://github.com/acme/demo/issues/42" in text
    assert 'autor: "octocat"' in text and "proyecto: demo" in text
    assert "dato no confiable" in text and "---\nrisk: high" in text
    assert not (store.home / ".factory" / "native-mutation.json").exists()
    issues_import.execute(data)
    assert task.read_text(encoding="utf-8") == text


def test_import_rejects_mismatched_issue_url_before_writing(store, monkeypatch):
    bad = issue()
    bad["url"] = "https://example.invalid/issues/42"
    monkeypatch.setattr(issues_import, "_fetch", lambda *args: [bad])
    with pytest.raises(issues_import.IssuesImportError, match="URL"):
        issues_import.execute(payload(store))
    assert not list((store.vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending").glob("T-042-*.md"))


def test_import_rejects_titles_that_would_be_truncated_in_task_metadata():
    with pytest.raises(MarkdownError, match="titulo demasiado largo"):
        issues_import._issue(issue(title="x" * 121), "acme/demo")


def test_partial_local_write_reports_created_count_and_retry_is_safe(store, monkeypatch):
    rows = [issue(42, "First"), issue(43, "Second")]
    monkeypatch.setattr(issues_import, "_fetch", lambda *args: rows)
    original = issues_import.exclusive_write
    calls = 0

    def fail_second(path, raw):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PermissionError("test denial")
        original(path, raw)

    monkeypatch.setattr(issues_import, "exclusive_write", fail_second)
    data = payload(store)
    with pytest.raises(issues_import.IssuesImportError, match="Se crearon 1 tareas"):
        issues_import.execute(data)
    monkeypatch.setattr(issues_import, "exclusive_write", original)
    issues_import.execute(data)
    pending = store.vault / "03_Arquitectura_y_Codigo" / "tasks" / "pending"
    assert (pending / "T-042-first.md").is_file()
    assert (pending / "T-043-second.md").is_file()


@pytest.mark.parametrize("runner,error", [
    (lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()), "No se encontro gh"),
    (lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("gh", 30)), "30 segundos"),
    (lambda *a, **k: subprocess.CompletedProcess("gh", 1, "", "private stderr"), "gh issue list fallo"),
])
def test_gh_failures_are_explicit_without_echoing_stderr(runner, error):
    with pytest.raises(MarkdownError, match=error) as caught:
        issues_import._fetch("acme/demo", "factory", ".", runner=runner)
    assert "private stderr" not in str(caught.value)


def test_native_console_previews_issue_import_without_provider_and_rejects_invalid_repo(store, client):
    response = client.get("/api/console/actions", params=dict(project="demo"))
    action = next(item for item in response.json()["acciones"] if item["id"] == "import-issues")
    assert action["cuesta"] is False
    assert "import-issues" in {item["id"] for item in response.json()["acciones"]}
    preview = client.post("/api/console/preview", json=dict(
        project="demo", action="import-issues", args=dict(repo="acme/demo", label="factory")))
    assert preview.status_code == 200 and preview.json()["providers"] == {}
    assert "no comenta" in preview.json()["effects"].lower()
    unconfirmed = client.post("/api/console/start", json=dict(
        project="demo", action="import-issues", args=dict(repo="acme/demo", label="factory"),
        reviewedVersion=preview.json()["version"]))
    assert unconfirmed.status_code == 400 and not client.app.state.console.jobs
    invalid = client.post("/api/console/preview", json=dict(
        project="demo", action="import-issues", args=dict(repo="acme/demo;gh api", label="factory")))
    assert invalid.status_code == 400
    stale = client.post("/api/console/start", json=dict(
        project="demo", action="import-issues", args=dict(repo="acme/other", label="factory"),
        reviewedVersion=preview.json()["version"], confirmar=True))
    assert stale.status_code == 409 and not client.app.state.console.jobs
