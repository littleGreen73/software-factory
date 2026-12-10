"""Paridad de los workflows de GitHub: la logica de enlace PR-issue se ejecuta con Node igual que el caso legacy."""
import json
import re
import shutil
import subprocess

import pytest

from factory_p0.inventory import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
RUNNER = r"""
const [, file, body, state, pr] = process.argv;
const text = require('fs').readFileSync(file, 'utf8').replace(/\r\n/g, '\n');
const script = text.split('          script: |\n')[1].split('\n').map(l => l.replace(/^ {12}/, '')).join('\n');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const failures = [], requests = [];
const data = { state }; if (pr === '1') data.pull_request = {};
new AsyncFunction('context', 'core', 'github', script)(
  { repo: { owner: 'example', repo: 'factory' }, payload: { pull_request: { body } } },
  { setFailed: m => failures.push(m), info: () => {} },
  { rest: { issues: { get: async a => { requests.push(a); return { data }; } } } },
).then(() => console.log(JSON.stringify({ failures, requests })));
"""
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node no disponible")


def link(body, state="open", pull_request=False):
    out = subprocess.run(["node", "-e", RUNNER, str(WORKFLOWS / "pr-issue.yml"), body, state, "1" if pull_request else "0"],
                         check=True, capture_output=True, text=True, timeout=30).stdout
    return json.loads(out)


def text(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8").replace("\r\n", "\n")


def test_pr_linkage_accepts_real_open_tracking_issues_and_never_mutates_github():
    for body in ("Closes #42", "Fixes #42", "Resolves #42", "Refs #42", "Closes example/factory#42"):
        result = link(body)
        assert result["failures"] == []
        assert result["requests"] == [{"owner": "example", "repo": "factory", "issue_number": 42}]


def test_pr_linkage_rejects_missing_hidden_foreign_closed_or_pull_request_references():
    for body in ("", "<!-- Closes #42 -->", "```\nCloses #42\n```", "~~~\nCloses #42\n~~~", "Closes other/repo#42",
                 "Closes #9999999999999999999"):
        result = link(body)
        assert len(result["failures"]) == 1 and result["requests"] == [], body
    assert len(link("Closes #42", "closed")["failures"]) == 1
    assert len(link("Closes #42", "open", True)["failures"]) == 1


def test_workflows_keep_read_only_permissions_local_fake_regression_and_manual_distribution():
    for name in ("local-regression.yml", "pr-issue.yml", "portable-package.yml"):
        content = text(name)
        assert "contents: read" in content
        assert not re.search(r"pull_request_target|secrets\.|permissions:\s*write-all", content)
    assert "branches: [main]" in text("local-regression.yml")
    packaging = text("portable-package.yml")
    assert "workflow_dispatch:" in packaging
    assert not re.search(r"push:|release:|gh release|--Publicar", packaging)
    assert "Expand-Archive" in packaging and "offline-package.mjs verify" in packaging
