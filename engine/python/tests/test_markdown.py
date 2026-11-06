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


def test_read_is_confined_to_existing_markdown_inside_vault(store):
    store.new("wiki/a.md", "# A\n")
    (store.home / "secreto.md").write_text("outside", encoding="utf-8")
    assert store.read("wiki/a.md")["markdown"] == "# A\n"
    for path, status in [
        ("../secreto.md", 403), (str(store.home / "secreto.md"), 403),
        ("wiki/a.txt", 400), (".obsidian/x.md", 403), ("wiki/no.md", 404),
    ]:
        with pytest.raises(MarkdownError) as caught:
            store.read(path)
        assert caught.value.status == status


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
    with pytest.raises(MarkdownError) as caught:
        store.save("../outside.md", "escape", result["version"])
    assert caught.value.status == 403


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
    (store.vault / ".obsidian").mkdir()
    assert store.create("../Informe Fase 1!", "draft")["ruta"] == "documentos-ia/informe-fase-1.md"
    assert store.create("Informe Fase 1", "draft 2")["ruta"] == "documentos-ia/informe-fase-1-2.md"
    with pytest.raises(MarkdownError) as caught:
        store.create("empty", "  ")
    assert caught.value.status == 400
    assert store.read("first.md")["version"] == original["version"]
    assert store.files() == ["documentos-ia/informe-fase-1-2.md", "documentos-ia/informe-fase-1.md",
                             "first-copia-2.md", "first-copia.md", "first.md"]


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


def test_rename_rewrites_short_and_qualified_links_preserving_alias_and_anchor(store):
    original = store.new("folder/old.md", "self [[old#Heading|alias]]")
    store.new("ref.md", "[[old]] [[folder/old.md#H|label]]")
    result = store.rename("folder/old.md", "new/place.md", original["version"])
    assert result == {"ruta": "new/place.md", "enlacesActualizados": ["ref.md"]}
    assert store.read("ref.md")["markdown"] == "[[place]] [[new/place.md#H|label]]"
    assert store.read("new/place.md")["markdown"] == "self [[place#Heading|alias]]"
    assert not (store.vault / "folder" / "old.md").exists()


def test_rename_external_version_and_ambiguous_links_do_not_mutate_files(store):
    old = store.new("old.md", "preserve")
    with pytest.raises(MarkdownError) as caught:
        store.rename("old.md", "new.md", "stale")
    assert caught.value.status == 409
    other = store.new("folder/old.md", "other")
    store.new("ref.md", "[[old]]")
    with pytest.raises(MarkdownError, match="ambiguos"):
        store.rename("folder/old.md", "new.md", other["version"])
    assert store.read("old.md")["markdown"] == "preserve"
    assert store.read("ref.md")["markdown"] == "[[old]]"
    assert not (store.vault / "new.md").exists()


def test_rename_recovers_after_partial_link_writes_without_losing_source(store, monkeypatch):
    store.new("old.md", "original")
    store.new("a.md", "[[old]]")
    store.new("b.md", "[[old]]")
    from factory_api import markdown
    original = markdown.atomic_write
    def interrupted(path, raw, *args, **kwargs):
        if path.name == "b.md":
            raise PermissionError("synthetic filesystem failure")
        return original(path, raw, *args, **kwargs)
    monkeypatch.setattr(markdown, "atomic_write", interrupted)
    with pytest.raises(MarkdownError) as caught:
        store.rename("old.md", "new.md")
    assert caught.value.status == 503
    assert store.read("old.md")["markdown"] == store.read("new.md")["markdown"] == "original"
    assert store.read("a.md")["markdown"] == "[[new]]"
    assert store.read("b.md")["markdown"] == "[[old]]"
    with pytest.raises(MarkdownError, match="pendiente"):
        store.save("old.md", "must not interleave", store.read("old.md")["version"])
    monkeypatch.undo()
    assert store.rename("old.md", "new.md")["enlacesActualizados"] == ["a.md", "b.md"]
    assert not (store.vault / "old.md").exists()
    assert store.read("b.md")["markdown"] == "[[new]]"


def test_doubt_resolution_requires_confirmation_and_preserves_content_and_links(store):
    store.new("revisar/question.md", "\ufeff---\nestado: pendiente\nfuentes: original\n---\n# Question\nBody")
    store.new("reference.md", "[[revisar/question#H|alias]]")
    with pytest.raises(MarkdownError) as caught:
        store.resolve_doubt("revisar/question.md", False)
    assert caught.value.status == 400
    result = store.resolve_doubt("revisar/question.md", True)
    assert result == {"ruta": "revisar/resueltas/question.md"}
    text = store.read(result["ruta"])["markdown"]
    assert text.startswith("\ufeff---\n")
    assert "estado: resuelta" in text and "fuentes: original" in text and "Body" in text
    assert store.read("reference.md")["markdown"] == "[[revisar/resueltas/question#H|alias]]"
    assert not (store.vault / "revisar" / "question.md").exists()
    with pytest.raises(MarkdownError) as caught:
        store.resolve_doubt("revisar/T-1-bloqueada.md", True)
    assert caught.value.status == 403


def test_rename_qualifies_short_links_when_destination_name_is_not_unique(store):
    store.new("folder/old.md", "original")
    store.new("other/new.md", "unrelated")
    store.new("ref.md", "[[old#Heading|alias]]")
    store.rename("folder/old.md", "folder/New.md")
    assert store.read("ref.md")["markdown"] == "[[folder/New#Heading|alias]]"
    assert store.read("other/new.md")["markdown"] == "unrelated"


def test_rename_recovers_when_source_removed_before_journal_completion(store, monkeypatch):
    from factory_api import markdown
    store.new("old.md", "preserve")
    original = markdown.write_json
    def interrupted(path, data, *args, **kwargs):
        if path.name == "markdown-rename.json" and data["complete"]:
            raise PermissionError("synthetic journal completion failure")
        return original(path, data, *args, **kwargs)
    monkeypatch.setattr(markdown, "write_json", interrupted)
    with pytest.raises(MarkdownError) as caught:
        store.rename("old.md", "new.md")
    assert caught.value.status == 503
    assert not (store.vault / "old.md").exists()
    assert store.read("new.md")["markdown"] == "preserve"
    monkeypatch.undo()
    assert store.rename("old.md", "new.md")["ruta"] == "new.md"
    assert json.loads((store.home / ".factory" / "markdown-rename.json").read_text())["complete"]


@pytest.mark.parametrize("changed", ["old.md", "new.md", "b.md"])
def test_rename_retry_never_overwrites_external_changes(store, monkeypatch, changed):
    from factory_api import markdown
    store.new("old.md", "preserve")
    store.new("a.md", "[[old]]")
    store.new("b.md", "[[old]]")
    original = markdown.atomic_write
    def interrupted(path, raw, *args, **kwargs):
        if path.name == "b.md":
            raise PermissionError("synthetic interruption")
        return original(path, raw, *args, **kwargs)
    monkeypatch.setattr(markdown, "atomic_write", interrupted)
    with pytest.raises(MarkdownError):
        store.rename("old.md", "new.md")
    monkeypatch.undo()
    (store.vault / changed).write_text("external edit", encoding="utf-8")
    with pytest.raises(MarkdownError) as caught:
        store.rename("old.md", "new.md")
    assert caught.value.status == 409
    assert store.read(changed)["markdown"] == "external edit"
    assert (store.vault / "old.md").exists()


def test_invalid_rename_journal_is_preserved_and_blocks_writes(store):
    store.new("old.md", "preserve")
    journal = store.home / ".factory" / "markdown-rename.json"
    journal.write_bytes(b'{"source":')
    with pytest.raises(MarkdownError) as caught:
        store.rename("old.md", "new.md")
    assert caught.value.status == 409
    assert journal.read_bytes() == b'{"source":'
    assert store.read("old.md")["markdown"] == "preserve"
