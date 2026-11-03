import json
import subprocess

import pytest

from factory_core.publication import PublicationError, publish_review
from factory_core.repository import Repository

pytestmark = pytest.mark.usefixtures("no_external_network")


class FakeRepository:
    task_branch = staticmethod(Repository.task_branch)

    def __init__(self, path, url="https://github.com/example/project.git", push_url=None):
        self.path, self.url = path, url
        self.push_url = push_url or url
        self.commands = []

    def git(self, *args):
        self.commands.append(args)
        if args[:2] == ("remote", "get-url"):
            return self.push_url if "--push" in args else self.url
        assert args[0] == "push" and "--force" not in args
        return ""


@pytest.mark.parametrize("existing", [False, True])
def test_publication_is_idempotent_and_never_auto_merges(tmp_path, monkeypatch, existing):
    repo = FakeRepository(tmp_path)
    calls = []
    def gh(args, **kwargs):
        calls.append(args)
        if "list" in args:
            output = json.dumps([{"url": "https://github.com/example/project/pull/42"}] if existing else [])
        else:
            assert args[:3] == ["gh", "pr", "create"] and "--draft" in args
            output = "https://github.com/example/project/pull/42\n"
        return subprocess.CompletedProcess(args, 0, stdout=output.encode(), stderr=b"")
    monkeypatch.setattr("factory_core.publication.subprocess.run", gh)
    assert publish_review(repo, "T-1", "main", "origin", True, "a" * 40).endswith("/42")
    assert len(calls) == (1 if existing else 2)
    assert not any("merge" in call or "config" in call for call in repo.commands)
    assert repo.commands[-1] == ("push", "--porcelain", "origin",
                                 "a" * 40 + ":refs/heads/factory/T-1")


@pytest.mark.parametrize("url,push_url", [
    ("file:///private", None),
    ("https://user:password@github.com/example/project.git", None),
    ("https://github.com/example/project.git", "https://github.com/elsewhere/project.git"),
])
def test_unrecognized_or_redirected_remote_never_pushes(tmp_path, url, push_url):
    repo = FakeRepository(tmp_path, url, push_url)
    with pytest.raises(PublicationError):
        publish_review(repo, "T-1", "main", "origin", True, "a" * 40)
    assert not any(command[0] == "push" for command in repo.commands)


@pytest.mark.parametrize("output", ["invalid", "{}", '[{"url":"https://evil.invalid"}]'])
def test_publication_does_not_certify_invalid_responses(tmp_path, monkeypatch, output):
    repo = FakeRepository(tmp_path)
    monkeypatch.setattr("factory_core.publication.subprocess.run",
                        lambda args, **kwargs: subprocess.CompletedProcess(args, 0, stdout=output.encode()))
    with pytest.raises(PublicationError):
        publish_review(repo, "T-1", "main", "origin", True, "a" * 40)
