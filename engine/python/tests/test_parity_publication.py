"""Paridad de pr.tests.ps1, publish.tests.ps1 e issue-reference.tests.ps1.

Remoto Git local (bare) que el motor ve como GitHub y un gh falso: no toca GitHub ni gasta cuota.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from factory_core.issue_reference import IssueReferenceError, task_issue_reference
from factory_core.models import Configuration
from factory_core.pipeline import Pipeline
from factory_core.publication import PublicationError
from factory_core.publish_tasks import publish_tasks
from factory_core.repository import Repository
from factory_core.selection import SPECS, TASKS
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")
GITHUB_URL = "https://github.com/test/repo.git"
REAL_RUN = subprocess.run


def git(*args) -> str:
    return REAL_RUN(["git", *map(str, args)], check=True, capture_output=True, text=True,
                    timeout=120).stdout.strip()


def remote_has(bare: Path, branch: str) -> bool:
    return bool(git("--git-dir", bare, "branch", "--list", branch))


class LocalGitHubRepository(Repository):
    """Remote URL reads as GitHub; pushes and fetches really go to the local bare remote."""

    def git(self, *args, cwd=None):
        if args[:2] == ("remote", "get-url") and args[-1] in self.remotes():
            return GITHUB_URL + "\n"
        return super().git(*args, cwd=cwd)

    def remotes(self):
        return super().git("remote").split()


class FakeGh:
    def __init__(self, monkeypatch, fail_create=False, existing=None, issues=None):
        self.calls, self.bodies = [], []
        self.fail_create, self.existing = fail_create, existing or []
        self.issues = issues if issues is not None else []
        monkeypatch.setattr("factory_core.publication.subprocess.run", self)

    def __call__(self, args, **kwargs):
        args = list(args)
        if args[0] != "gh":
            return REAL_RUN(args, **kwargs)
        self.calls.append(args[1:])
        command = args[1:3]
        if command == ["pr", "list"]:
            output = json.dumps(self.existing if "--head" in args else [])
        elif command == ["issue", "list"]:
            output = json.dumps(self.issues)
        elif command == ["pr", "create"]:
            if "--body-file" in args:
                self.bodies.append(Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8"))
            else:
                self.bodies.append(args[args.index("--body") + 1])
            if self.fail_create:
                return subprocess.CompletedProcess(args, 1, stdout=b"", stderr=b"error: no autorizado")
            output = f"https://github.com/test/repo/pull/{7 + len(self.bodies) - 1}\n"
        else:
            output = ""
        return subprocess.CompletedProcess(args, 0, stdout=output.encode(), stderr=b"")

    def text(self) -> str:
        return "\n".join(" ".join(call) for call in self.calls)

    def created(self) -> list[str]:
        return [" ".join(call) for call in self.calls if call[:2] == ["pr", "create"]]


# ---------------------------------------------------------------- pr.tests.ps1 (finish stage)

def make_pipeline(tmp_path, *, task_extra="", remote=True, auto_pr=False):
    target = tmp_path / "target"
    target.mkdir()
    git("init", "-b", "main", "--quiet", target)
    git("-C", target, "config", "user.name", "Factory Test")
    git("-C", target, "config", "user.email", "fixture@invalid")
    (target / "source.txt").write_text("before")
    git("-C", target, "add", ".")
    git("-C", target, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture")
    bare = tmp_path / "remote.git"
    if remote:
        git("init", "-q", "--bare", bare)
        git("-C", target, "remote", "add", "origin", bare)
    project, vault = tmp_path / "project", tmp_path / "vault"
    (vault / TASKS / "pending").mkdir(parents=True)
    (vault / SPECS).mkdir(parents=True)
    (vault / TASKS / "pending" / "T-9-x.md").write_text(
        "id: T-9\nspec: SPEC-1\ntitulo: Tarea de prueba\n" + task_extra, encoding="utf-8")
    (vault / SPECS / "SPEC-1-design.md").write_text("**Estado**: Aprobada\nImplement source")

    def respond(tools, prompt, invocation):
        if invocation.role == "builder":
            tools.write_file("source.txt", "after")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        return "VEREDICTO: OK\nRIESGO: bajo"

    class Router:
        def invoke_validated(self, tools, prompt, invocation, parser):
            return parser(respond(tools, prompt, invocation))

    engine = tmp_path / "engine"
    engine.mkdir()
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    config = Configuration(TestCmd=f'"{sys.executable}" -c "assert True"', AutoPR=auto_pr)
    pipeline = Pipeline(engine, project, vault, config, "0.0.1", target=target,
                        router_factory=lambda role: Router(), allow_publish=True)
    if remote:
        pipeline.repo = LocalGitHubRepository(target)
    return pipeline, bare


def bitacora(pipeline) -> str:
    return (pipeline.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").read_text(encoding="utf-8")


def test_pr_high_risk_autopr_pushes_branch_and_opens_draft(tmp_path, monkeypatch):
    pipeline, bare = make_pipeline(tmp_path, task_extra="riesgo: alto\n", auto_pr=True)
    gh = FakeGh(monkeypatch)
    result = pipeline.run()
    assert result["result"] == "pr-creado"
    assert result["prUrl"] == "https://github.com/test/repo/pull/7"
    assert remote_has(bare, "factory/T-9")
    created = gh.created()[0]
    assert "--draft" in created
    assert "--base main" in created and "--head factory/T-9" in created
    assert "revisión humana" in gh.bodies[0]
    assert git("-C", pipeline.repo.path, "branch", "--list", "factory/T-9")
    assert not (pipeline.work / "T-9").exists()
    assert "pull/7" in bitacora(pipeline)
    assert not git("-C", pipeline.repo.path, "log", "main", "--oneline", "--grep", "factory: T-9")


def test_pr_autopr_disabled_does_not_push_or_call_gh(tmp_path, monkeypatch):
    pipeline, bare = make_pipeline(tmp_path, task_extra="riesgo: alto\n", auto_pr=False)
    gh = FakeGh(monkeypatch)
    result = pipeline.run()
    assert result["result"] == "pr-pendiente"
    assert "desactivado" in result["prNote"]
    assert not remote_has(bare, "factory/T-9")
    assert gh.calls == []


def test_pr_autopr_without_remote_stays_pending_and_closes_task(tmp_path, monkeypatch):
    pipeline, _ = make_pipeline(tmp_path, task_extra="riesgo: alto\n", remote=False, auto_pr=True)
    FakeGh(monkeypatch)
    result = pipeline.run()
    assert result["result"] == "pr-pendiente"
    assert "no tiene el remoto" in result["prNote"]
    assert (pipeline.vault / TASKS / "done" / "T-9-x.md").is_file()


def test_pr_gh_failure_keeps_pushed_branch_and_worktree(tmp_path, monkeypatch):
    pipeline, bare = make_pipeline(tmp_path, task_extra="riesgo: alto\n", auto_pr=True)
    FakeGh(monkeypatch, fail_create=True)
    result = pipeline.run()
    assert result["result"] == "pr-pendiente"
    assert "gh pr create falló" in result["prNote"] and "no autorizado" in result["prNote"]
    assert remote_has(bare, "factory/T-9")
    assert (pipeline.work / "T-9").is_dir()


def test_pr_low_risk_with_autopr_merges_without_gh_or_push(tmp_path, monkeypatch):
    pipeline, bare = make_pipeline(tmp_path, auto_pr=True)
    gh = FakeGh(monkeypatch)
    result = pipeline.run()
    assert result["result"] == "merge"
    assert gh.calls == []
    assert not remote_has(bare, "factory/T-9")


ISSUE = "issue: https://github.com/u/hodie/issues/42\n"


def test_pr_issue_reference_in_merge_commit(tmp_path, monkeypatch):
    pipeline, _ = make_pipeline(tmp_path, task_extra=ISSUE)
    FakeGh(monkeypatch)
    assert pipeline.run()["result"] == "merge"
    message = git("-C", pipeline.repo.path, "log", "main", "-1", "--format=%B")
    assert "Closes u/hodie#42" in message and "Closes #42" not in message


def test_pr_issue_reference_in_pr_body(tmp_path, monkeypatch):
    pipeline, _ = make_pipeline(tmp_path, task_extra="riesgo: alto\n" + ISSUE, auto_pr=True)
    gh = FakeGh(monkeypatch)
    assert pipeline.run()["result"] == "pr-creado"
    assert "Closes u/hodie#42" in gh.bodies[0]


def test_pr_task_without_issue_has_no_closes(tmp_path, monkeypatch):
    pipeline, _ = make_pipeline(tmp_path)
    FakeGh(monkeypatch)
    assert pipeline.run()["result"] == "merge"
    assert "Closes" not in git("-C", pipeline.repo.path, "log", "main", "-1", "--format=%B")


# ---------------------------------------------------------------- publish.tests.ps1

class Case:
    def __init__(self, tmp_path: Path, name: str, auto_low=False):
        root = tmp_path / name
        self.target, self.vault, self.bare = root / "target", root / "vault", root / "remote.git"
        self.done = self.vault / TASKS / "done"
        self.done.mkdir(parents=True)
        self.target.mkdir(parents=True)
        (self.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").write_text("# bitacora\n", encoding="utf-8")
        self.g("init", "-q", "-b", "main")
        (self.target / "a.txt").write_text("base")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "base")
        self.g("checkout", "-q", "-b", "factory/T-9")
        (self.target / "src").mkdir()
        (self.target / "src" / "ok.js").write_text("export const a = 1;")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "cambio")
        self.g("checkout", "-q", "main")
        git("init", "-q", "--bare", self.bare)
        self.g("remote", "add", "origin", self.bare)
        self.g("push", "-q", "origin", "main")
        (self.done / "T-9-x.md").write_text(
            '---\nid: T-9\ntitulo: "Tarea de prueba"\nspec: SPEC-001\nestado: pendiente\n---\ncuerpo',
            encoding="utf-8")
        self.config = Configuration(AutoMergeBajo=auto_low)
        self.repo = LocalGitHubRepository(self.target)

    def g(self, *args):
        return git("-C", self.target, "-c", "user.name=t", "-c", "user.email=t@t",
                   "-c", "commit.gpgsign=false", *args)

    def publish(self, publish=False, repository=None):
        return publish_tasks(self.target, self.vault, self.target.parent / ".factory", self.config,
                             publish=publish, repository=repository or self.repo)


def issue_12(monkeypatch, **kwargs):
    return FakeGh(monkeypatch, issues=[{"number": 12, "title": "[T-9] Algo"}], **kwargs)


def test_publish_dry_run_announces_and_writes_nothing(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub1")
    gh = issue_12(monkeypatch)
    output = case.publish().output
    assert "SIMULACI" in output
    assert "Se publicaría T-9" in output and "sobre main" in output and "Closes #12" in output
    assert not git("--git-dir", case.bare, "branch", "--list", "factory/*")
    assert not gh.created()


def test_publish_pushes_branch_and_opens_draft_with_closes(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub1")
    gh = issue_12(monkeypatch)
    output = case.publish(publish=True).output
    assert remote_has(case.bare, "factory/T-9")
    created = gh.created()[0]
    assert created.index("--draft") < created.index("--base main") < created.index("--head factory/T-9")
    assert "Closes #12" in gh.bodies[0] and "revisi" in gh.bodies[0]
    assert "PR T-9 → https://github.com/test/repo/pull/" in output
    assert git("--git-dir", case.bare, "rev-parse", "main") == case.g("rev-parse", "origin/main")


def test_publish_foreign_issue_uses_qualified_reference(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub-foreign")
    with (case.done / "T-9-x.md").open("a", encoding="utf-8") as stream:
        stream.write("\nissue: https://github.com/another/project/issues/42")
    gh = issue_12(monkeypatch)
    output = case.publish(publish=True).output
    assert "Closes another/project#42" in gh.bodies[0] and "Closes #42" not in gh.bodies[0]
    assert "Closes another/project#42" in output


def test_publish_stacks_second_task_on_first(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub2")
    case.g("checkout", "-q", "-b", "factory/T-10", "factory/T-9")
    (case.target / "otro.txt").write_text("x")
    case.g("add", "-A")
    case.g("commit", "-q", "-m", "cambio 2")
    case.g("checkout", "-q", "main")
    (case.done / "T-10-y.md").write_text('---\nid: T-10\ntitulo: "Segunda"\n---\nx', encoding="utf-8")
    gh = issue_12(monkeypatch)
    case.publish(publish=True)
    text = gh.text()
    assert "--base main --head factory/T-9" in text
    assert "--base factory/T-9 --head factory/T-10" in text


def test_publish_skips_manual_tasks(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub3")
    (case.done / "T-8-manual.md").write_text("---\nid: T-8\ncierre: manual\n---\nx", encoding="utf-8")
    issue_12(monkeypatch)
    assert "T-8" not in case.publish().output


def test_publish_skips_task_with_existing_pr_without_pushing(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub3")
    FakeGh(monkeypatch, existing=[{"number": 7, "url": "https://github.com/t/r/pull/7", "state": "OPEN"}])
    output = case.publish(publish=True).output
    assert "Omitida T-9: ya tiene el PR #7" in output
    assert not remote_has(case.bare, "factory/T-9")


def test_publish_rejects_non_github_remote_with_fix_command(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub3")
    issue_12(monkeypatch)
    with pytest.raises(PublicationError) as error:
        case.publish(publish=True, repository=Repository(case.target))
    assert "no es GitHub" in str(error.value) and "remote set-url" in str(error.value)


def run_auto(tmp_path, monkeypatch, name, risk, active):
    case = Case(tmp_path, name, auto_low=active)
    with (case.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n#### [2026-10-30] - T-9\n- Spec: [[S]] · Rama: factory/T-9 · "
                     f"Revisión: OK en 1 vuelta(s) · Riesgo: {risk} → merge\n")
    gh = issue_12(monkeypatch)
    return case.publish(publish=True).output, gh


def test_publish_auto_merge_low_risk_opens_ready_pr(tmp_path, monkeypatch):
    output, gh = run_auto(tmp_path, monkeypatch, "pub4", "bajo", True)
    assert gh.created() and "--draft" not in gh.text()


def test_publish_auto_merge_low_risk_enables_squash_auto_merge(tmp_path, monkeypatch):
    output, gh = run_auto(tmp_path, monkeypatch, "pub4", "bajo", True)
    assert any(call[:2] == ["pr", "merge"] and call[-2:] == ["--auto", "--squash"] for call in gh.calls)
    assert "Auto-merge activado en T-9" in output


def test_publish_auto_merge_high_risk_stays_draft(tmp_path, monkeypatch):
    _, gh = run_auto(tmp_path, monkeypatch, "pub5", "alto", True)
    assert "--draft" in gh.created()[0] and not any(call[:2] == ["pr", "merge"] for call in gh.calls)
    assert "**Riesgo:** alto" in gh.bodies[0]


def test_publish_auto_merge_off_by_default_stays_draft(tmp_path, monkeypatch):
    _, gh = run_auto(tmp_path, monkeypatch, "pub6", "bajo", False)
    assert "--draft" in gh.created()[0] and not any(call[:2] == ["pr", "merge"] for call in gh.calls)


def test_publish_reads_risk_from_native_python_log_entry(tmp_path, monkeypatch):
    case = Case(tmp_path, "pub7", auto_low=True)
    with (case.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").open("a", encoding="utf-8") as stream:
        stream.write("\n#### [2026-10-30] - T-9\n<!-- factory-closure:T-9:abc -->\n- Motor: v0.0.1\n"
                     "Spec: [[S]]; rama factory/T-9; review y tests motor OK en 1 vueltas; riesgo bajo -> merge\n")
    gh = issue_12(monkeypatch)
    case.publish(publish=True)
    assert "--draft" not in gh.created()[0]


# ---------------------------------------------------------------- issue-reference.tests.ps1

def test_issue_reference_qualified_preserves_owner_and_repository():
    assert task_issue_reference("issue: https://github.com/example/project/issues/42") == "example/project#42"


def test_issue_reference_current_repository_is_concise():
    assert task_issue_reference("issue: https://github.com/example/project/issues/42",
                                "example/project") == "#42"


def test_issue_reference_foreign_issue_stays_qualified():
    assert task_issue_reference("issue: https://github.com/other/project/issues/42",
                                "example/project") == "other/project#42"


def test_issue_reference_task_without_issue_link():
    assert task_issue_reference("id: T-42") is None


@pytest.mark.parametrize("url", [
    "https://github.com/example/project/pull/42",
    "https://example.invalid/issues/42",
    "https://github.com/example/project/issues/0",
])
def test_issue_reference_rejects_invalid_urls(url):
    with pytest.raises(IssueReferenceError):
        task_issue_reference(f"issue: {url}")
