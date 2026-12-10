from pathlib import Path
from types import SimpleNamespace

import pytest

from factory_api import vault_prompts
from factory_api.markdown import MarkdownError
from factory_core.directory_links import directory_link

pytestmark = pytest.mark.usefixtures("no_external_network")


def test_catalog_is_project_local_sorted_and_excludes_overrides_and_directories(tmp_path):
    assert vault_prompts.catalog(tmp_path) == []
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for name in ("b.md", "A-1.md", "builder.override.md", ".hidden.md", "other.txt"):
        (prompts / name).write_text("Own project", encoding="utf-8")
    (prompts / "directory.md").mkdir()
    before = {path.name: path.read_bytes() for path in prompts.iterdir() if path.is_file()}
    assert vault_prompts.catalog(tmp_path) == ["A-1.md", "b.md"]
    assert vault_prompts.read(tmp_path, "A-1.md") == "Own project"
    assert {path.name: path.read_bytes() for path in prompts.iterdir() if path.is_file()} == before


@pytest.mark.parametrize("name", ["../outside.md", "x/y.md", r"x\y.md", "builder.override.md",
                                 "-bad.exe", "", None, [], "a" * 256 + ".md"])
def test_invalid_prompt_names_never_read_another_path(tmp_path, name):
    with pytest.raises(MarkdownError) as error:
        vault_prompts.read(tmp_path, name)
    assert error.value.status == 400


def test_missing_prompt_is_reported_as_not_found(tmp_path):
    with pytest.raises(MarkdownError) as error:
        vault_prompts.read(tmp_path, "missing.md")
    assert error.value.status == 404


def test_prompt_note_limits_keep_utf16_contract():
    assert vault_prompts.arguments(dict(prompt="wiki.md", nota="😀" * 150))["nota"] == "😀" * 150
    for args in (dict(prompt="wiki.md", nota="😀" * 151), dict(prompt="wiki.md", nota="\0"),
                 dict(prompt="wiki.md", nota="\ud800"), dict(prompt="wiki.md", arbitrary=True)):
        with pytest.raises(MarkdownError):
            vault_prompts.arguments(args)


@pytest.mark.parametrize("content", [b"", b"\xff", b"before\0after", b"x" * 200_001],
                         ids=["empty", "invalid-utf8", "nul", "oversized"])
def test_unsafe_prompt_content_is_rejected_without_writing(tmp_path, content):
    folder = tmp_path / "prompts"
    folder.mkdir()
    path = folder / "prompt.md"
    path.write_bytes(content)
    with pytest.raises(MarkdownError) as error:
        vault_prompts.read(tmp_path, "prompt.md")
    assert error.value.status == 409 and path.read_bytes() == content


def test_prompt_folder_cannot_be_a_junction_to_external_documents(tmp_path):
    vault, other = tmp_path / "vault", tmp_path / "external"
    vault.mkdir()
    other.mkdir()
    (other / "private.md").write_text("not project context")
    directory_link(vault / "prompts", other)
    with pytest.raises(MarkdownError):
        vault_prompts.catalog(vault)
    with pytest.raises(MarkdownError):
        vault_prompts.read(vault, "private.md")
    assert (other / "private.md").read_text() == "not project context"


def test_catalog_exact_limits_are_measured_without_scanning_unbounded_entries(tmp_path, monkeypatch):
    def entry(number):
        return SimpleNamespace(name=f"{number:04d}.md", is_symlink=lambda: False,
                               is_junction=lambda: False, is_file=lambda: True)
    entries = [entry(number) for number in range(1000)]
    monkeypatch.setattr(Path, "iterdir", lambda self: iter(entries))
    assert len(vault_prompts.catalog(tmp_path)) == 1000
    entries.append(entry(1000))
    with pytest.raises(MarkdownError, match="1000 prompts"):
        vault_prompts.catalog(tmp_path)
    entries[:] = [SimpleNamespace(name="ignored.txt")] * 10_000
    assert vault_prompts.catalog(tmp_path) == []
    entries.append(SimpleNamespace(name="ignored.txt"))
    with pytest.raises(MarkdownError, match="Demasiadas entradas"):
        vault_prompts.catalog(tmp_path)


def test_unreadable_catalog_is_an_explicit_error_not_an_empty_success(tmp_path, monkeypatch):
    def failed(path):
        raise PermissionError("private path")
    monkeypatch.setattr(Path, "iterdir", failed)
    with pytest.raises(MarkdownError) as error:
        vault_prompts.catalog(tmp_path)
    assert error.value.status == 503 and "private path" not in str(error.value)


def test_maximum_prompt_size_is_accepted_exactly(tmp_path):
    folder = tmp_path / "prompts"
    folder.mkdir()
    (folder / "prompt.md").write_bytes(b"x" * 200_000)
    assert len(vault_prompts.read(tmp_path, "prompt.md")) == 200_000
