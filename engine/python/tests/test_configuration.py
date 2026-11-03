import json

import pytest

from factory_core.configuration import (
    ConfigurationError, ProjectRegistry, load_configuration, parse_psd1,
)
from factory_p0.inventory import ROOT


def test_real_template_parses_without_executing_powershell():
    config = load_configuration(ROOT / "template" / "factory.psd1")
    assert config.TestCmd == "npm test"
    assert config.Models["builder"]
    assert config.ProtectedPaths == [".github/*", ".env*", "package-lock.json", "factory.psd1"]
    assert not config.AutoPR and config.PrRemote == "origin"


def test_literal_types_comments_quoting_and_case_insensitive_keys(tmp_path):
    source = '''\ufeff@{
    # inline and block comments are data-free
    Flag = $TRUE
    Null = $null
    <# block #> Values = @(1, -2, 3.5, 'can''t', "a`nb`$c")
    Map = @{ Builder = 'model' }; Empty = @()
}'''
    values = parse_psd1(source)
    assert values == {"Flag": True, "Null": None, "Values": [1, -2, 3.5, "can't", "a\nb$c"],
                      "Map": {"Builder": "model"}, "Empty": []}
    path = tmp_path / "factory.psd1"
    path.write_text("@{ tEsTcMd = 'echo test'; Models = @{ Builder = 'explicit' } }")
    config = load_configuration(path)
    assert config.TestCmd == "echo test" and config.Models == {"builder": "explicit"}


@pytest.mark.parametrize("source", [
    "@{ Value = $(Write-Output 'do not execute') }",
    "@{ Value = (Get-Content 'secret') }",
    "@{ Value = [System.IO.File]::ReadAllText('secret') }",
    '@{ Value = "$env:SECRET" }',
    "@{ Value = $env:SECRET }",
    "@{ Value = 'ok' }; Write-Output 'execute'",
    "@{ A = 1; a = 2 }",
    "@{ Value = @('unterminated' }",
    "@{ Value = unknown }",
    "@{ Value = 1 Other = 2 }",
    "@{ Value = 1e9999 }",
    "@{ Value = @(",
    "@{",
    "@()",
    "@{ Value = " + "@(" * 70 + "1" + ")" * 70 + " }",
])
def test_nonliteral_malformed_or_ambiguous_psd1_is_rejected(source):
    with pytest.raises(ConfigurationError):
        parse_psd1(source)


def test_registry_resolves_only_registered_project_and_keeps_real_vault(tmp_path):
    home = tmp_path / "project"
    home.mkdir()
    (home / "vault").mkdir()
    (home / "factory.psd1").write_text("@{ TestCmd = 'explicit' }")
    registry = tmp_path / "projects.json"
    registry.write_text(json.dumps({"demo": str(home)}))
    project = ProjectRegistry(registry).project("demo")
    assert project.vault == (home / "vault").resolve()
    assert project.config.TestCmd == "explicit"
    with pytest.raises(FileNotFoundError):
        ProjectRegistry(registry).project("missing")
    with pytest.raises(ConfigurationError):
        ProjectRegistry(registry).project("../project")
    registry.write_text('{"demo":"relative"}')
    with pytest.raises(ConfigurationError):
        ProjectRegistry(registry).entries()


def test_corrupt_registry_does_not_disappear_as_empty(tmp_path):
    path = tmp_path / "projects.json"
    path.write_text("{broken")
    with pytest.raises(ValueError):
        ProjectRegistry(path).entries()


def test_typed_configuration_errors_do_not_echo_private_values(tmp_path):
    path = tmp_path / "factory.psd1"
    path.write_text("@{ AgentTimeoutSec = 'private-invalid-value' }")
    with pytest.raises(ConfigurationError) as caught:
        load_configuration(path)
    assert "private-invalid-value" not in str(caught.value)
    assert "tipos y limites" in str(caught.value)
