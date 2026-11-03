import hashlib
import json

import pytest

from factory_api.markdown import MAX_MD, MarkdownError, MarkdownStore
from factory_core.configuration import Project
from factory_core.models import Configuration


@pytest.fixture
def store(tmp_path):
    (tmp_path / "vault").mkdir()
    return MarkdownStore(Project("demo", tmp_path, tmp_path / "vault",
                                 tmp_path / "target", Configuration()))


def test_read_preserves_bom_crlf_and_node_version_exactly(store):
    raw = b"\xef\xbb\xbf# Title\r\nBody\r\n"
    (store.vault / "note.md").write_bytes(raw)
    result = store.read("note.md")
    assert result["markdown"] == raw.decode("utf-8")
    assert result["version"] == hashlib.sha1(raw).hexdigest()[:16]
    assert store.read(str(store.vault / "note.md")) == result


def test_version_conflict_backup_and_unchanged_roundtrip(store):
    result = store.new("folder/note.md", "# Before\r\n")
    assert store.save(result["ruta"], "# Before\r\n", result["version"])["sinCambios"]
    updated = store.save(result["ruta"], "# After\n", result["version"])
    with pytest.raises(MarkdownError) as caught:
        store.save(result["ruta"], "# stale overwrite", result["version"])
    assert caught.value.status == 409
    assert store.read(result["ruta"])["version"] == updated["version"]
    backups = store.home / ".factory" / "md-backups"
    metadata = json.loads(next(backups.glob("*.json")).read_text())
    assert metadata["ruta"] == "folder/note.md"
    assert (backups / metadata["copia"]).read_bytes() == b"# Before\r\n"


@pytest.mark.parametrize("relative,status", [
    ("../outside.md", 403), (".obsidian/config.md", 403), (".git/secret.md", 403),
    (".factory/secret.md", 403), ("folder/../../outside.md", 403),
    ("C:\\outside.md", 403), ("note.txt", 400), ("bad\0.md", 400),
])
def test_paths_cannot_escape_or_edit_metadata(store, relative, status):
    with pytest.raises(MarkdownError) as caught:
        store.new(relative, "forbidden")
    assert caught.value.status == status


def test_documents_new_duplicates_and_agent_drafts_never_overwrite(store):
    original = store.new("first.md", "preserve")
    with pytest.raises(MarkdownError) as caught:
        store.new("first.md", "overwrite")
    assert caught.value.status == 409
    assert store.duplicate("first.md")["ruta"] == "first-copia.md"
    assert store.duplicate("first.md")["ruta"] == "first-copia-2.md"
    assert store.create("Document Name", "draft")["ruta"] == "documentos-ia/document-name.md"
    assert store.read("first.md")["version"] == original["version"]
    assert store.files() == ["documentos-ia/document-name.md", "first-copia-2.md",
                             "first-copia.md", "first.md"]


def test_javascript_utf16_size_boundary_and_invalid_unicode(store):
    store.new("boundary.md", "\U0001f600" * (MAX_MD // 2))
    for text in ("\U0001f600" * (MAX_MD // 2) + "x", "x" * (MAX_MD + 1), "\ud800"):
        with pytest.raises(MarkdownError):
            store.new("too-large.md", text)
    assert not (store.vault / "too-large.md").exists()


def test_links_are_rejected_and_hidden_folders_are_not_listed(store, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.md").write_text("private")
    try:
        (store.vault / "linked").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            pytest.skip("Windows symlink privilege unavailable")
        raise
    with pytest.raises(MarkdownError) as caught:
        store.read("linked/private.md")
    assert caught.value.status == 403
    assert store.files() == []
