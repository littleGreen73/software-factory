import json

import pytest

from factory_api import chat_apply
from factory_api.markdown import version
from test_objects import store, client
from test_task_actions import actions
from test_provider_api import api
from test_chat_history import history, get, oracle


@pytest.fixture
def proposal(store, api):
    store.new("wiki/temas/existing.md", "\ufeff# Original\r\n")
    path = history(store.home, "apply01", [
        dict(rol="usuario", texto="Suggest"),
        dict(rol="asistente", texto="<<<CAMBIO wiki/temas/existing.md>>>\n# Revised\n<<<FIN>>>\n"
             "<<<CAMBIO wiki/temas/new.md>>>\n# New\n<<<FIN>>>"),
    ])
    before = get(api, id="apply01").json()["mensajes"][1]["cambios"]
    body = dict(project="demo", id="apply01", msg=1, i=0, version=before[0]["version"],
                historyVersion=before[0]["historyVersion"])
    return path, body


def apply(api, body, **changes):
    return api.post("/api/chat/aplicar", json=body | changes)


def test_apply_uses_only_saved_proposal_creates_backup_and_marks_it_once(store, api, proposal):
    path, body = proposal
    before = (store.vault / "wiki/temas/existing.md").read_bytes()
    assert apply(api, body, markdown="browser-injected").status_code == 400
    result = apply(api, body)
    assert result.status_code == 200 and result.json() == dict(ruta="wiki/temas/existing.md")
    assert (store.vault / "wiki/temas/existing.md").read_text() == "# Revised"
    backups = list((store.home / ".factory/md-backups").glob("*.md"))
    assert len(backups) == 1 and backups[0].read_bytes() == before
    assert apply(api, body).status_code == 409
    assert len([json.loads(line) for line in path.read_text().splitlines() if '"aplicado"' in line]) == 1
    refreshed = get(api, id="apply01").json()
    assert refreshed["mensajes"][1]["cambios"][0]["aplicado"]
    assert apply(api, body, i=1, version="",
                 historyVersion=refreshed["mensajes"][1]["cambios"][1]["historyVersion"]).status_code == 200
    assert (store.vault / "wiki/temas/new.md").read_bytes() == b"# New"
    url = "/api/chat?project=demo&id=apply01"
    assert api.get(url).json() == oracle(store, [url])[0]


def test_corrupt_history_fails_before_proposal_selection_and_preserves_ordinals(store, api, proposal):
    path, body = proposal
    source = path.read_bytes()
    corrupt = source + b"{bad}\n"
    path.write_bytes(corrupt)
    assert get(api, id="apply01").status_code == 503
    assert apply(api, body).status_code == 503
    assert path.read_bytes() == corrupt
    assert not (store.home / ".factory/chat-apply.json").exists()
    path.write_bytes(source)
    assert [message["idx"] for message in get(api, id="apply01").json()["mensajes"]] == [0, 1]
    assert apply(api, body).status_code == 200


@pytest.mark.parametrize("changes", [dict(msg=True), dict(msg=-1), dict(i=True), dict(i=5),
                                     dict(version=None), dict(version="stale"), dict(id="../outside")])
def test_invalid_proposal_references_never_modify_notes_or_history(store, api, proposal, changes):
    path, body = proposal
    before = path.read_bytes()
    assert apply(api, body, **changes).status_code == 400
    assert path.read_bytes() == before and store.read("wiki/temas/existing.md")["markdown"] == "\ufeff# Original\r\n"


def test_stale_diff_and_external_creation_are_preserved(store, api, proposal):
    path, body = proposal
    source = path.read_bytes()
    store.save("wiki/temas/existing.md", "# External", body["version"])
    assert apply(api, body).status_code == 409
    store.new("wiki/temas/new.md", "# External new")
    assert apply(api, body, i=1, version="").status_code == 409
    assert path.read_bytes() == source
    assert store.read("wiki/temas/existing.md")["markdown"] == "# External"
    assert store.read("wiki/temas/new.md")["markdown"] == "# External new"


def test_stale_history_version_cannot_apply_a_reindexed_proposal(store, api, proposal):
    path, body = proposal
    before = path.read_bytes()
    lines = before.splitlines(keepends=True)
    inserted = json.dumps(dict(
        rol="asistente", texto="<<<CAMBIO wiki/temas/reindexed.md>>>\n# Reindexed\n<<<FIN>>>"
    ), ensure_ascii=False).encode("utf-8") + b"\n"
    path.write_bytes(lines[0] + inserted + b"".join(lines[1:]))
    changed = get(api, id="apply01").json()
    assert changed["historyVersion"] != body["historyVersion"]
    assert apply(api, body).status_code == 409
    assert store.read("wiki/temas/existing.md")["markdown"] == "\ufeff# Original\r\n"
    assert not (store.home / ".factory/chat-apply.json").exists()
    current = changed["mensajes"][1]["cambios"][0]
    assert current["ruta"] == "wiki/temas/reindexed.md"
    result = apply(api, body | dict(version=current["version"], historyVersion=changed["historyVersion"]))
    assert result.status_code == 200 and result.json() == dict(ruta="wiki/temas/reindexed.md")
    assert store.read("wiki/temas/reindexed.md")["markdown"] == "# Reindexed"


@pytest.mark.parametrize("point", ["before-document", "after-document", "partial-event", "after-event"])
def test_interrupted_apply_recovers_exact_request_without_duplicate_event(store, api, proposal, monkeypatch, point):
    path, body = proposal
    original_write = chat_apply.write_json
    if point == "before-document":
        def failed(*args, **kwargs):
            raise OSError("Synthetic document write failure")
        monkeypatch.setattr(chat_apply, "atomic_write", failed)
    elif point in ("after-document", "partial-event"):
        def failed(path, size, expected, event):
            if point == "partial-event":
                with path.open("ab") as stream:
                    stream.write(event[:10])
            raise OSError("Synthetic append failure")
        monkeypatch.setattr(chat_apply, "append_event", failed)
    else:
        calls = 0
        def failed(path, value):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("Synthetic journal completion failure")
            return original_write(path, value)
        monkeypatch.setattr(chat_apply, "write_json", failed)
    assert apply(api, body).status_code == 503
    assert not json.loads((store.home / ".factory/chat-apply.json").read_text())["complete"]
    assert apply(api, body, i=1, version="").status_code == 409
    monkeypatch.undo()
    refreshed = get(api, id="apply01").json()["mensajes"][1]["cambios"][0]
    assert refreshed["recuperable"] and not refreshed["aplicado"] and refreshed["version"] == body["version"]
    assert apply(api, body, version=refreshed["version"]).status_code == 200
    assert store.read("wiki/temas/existing.md")["markdown"] == "# Revised"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert sum(record.get("rol") == "aplicado" for record in records) == 1
    assert json.loads((store.home / ".factory/chat-apply.json").read_text())["complete"]


def interrupt_after_document(store, api, body, monkeypatch):
    original = chat_apply.append_event
    def failed(*args):
        raise OSError("Synthetic append failure")
    monkeypatch.setattr(chat_apply, "append_event", failed)
    assert apply(api, body).status_code == 503
    monkeypatch.setattr(chat_apply, "append_event", original)


def test_recovery_preserves_conflicting_document_and_history(store, api, proposal, monkeypatch):
    path, body = proposal
    interrupt_after_document(store, api, body, monkeypatch)
    store.save("wiki/temas/existing.md", "# External after apply", version("# Revised"))
    source = path.read_bytes()
    assert apply(api, body).status_code == 409
    assert path.read_bytes() == source
    assert store.read("wiki/temas/existing.md")["markdown"] == "# External after apply"
    assert (store.home / ".factory/chat-apply.json").exists()


def test_recovery_does_not_accept_changed_original_history_or_appended_foreign_event(store, api, proposal, monkeypatch):
    path, body = proposal
    interrupt_after_document(store, api, body, monkeypatch)
    original = path.read_bytes()
    for changed in (original.replace(b"Suggest", b"Altered"), original + b'{"rol":"usuario","texto":"external"}\n'):
        path.write_bytes(changed)
        assert apply(api, body).status_code == 409
        assert path.read_bytes() == changed
    path.write_bytes(original)
    assert apply(api, body).status_code == 200


def test_complete_event_after_crash_never_overwrites_later_external_revert(store, api, proposal, monkeypatch):
    path, body = proposal
    original = chat_apply.write_json
    def failed(path, value):
        if value.get("complete"):
            raise OSError("Synthetic completion failure")
        return original(path, value)
    monkeypatch.setattr(chat_apply, "write_json", failed)
    assert apply(api, body).status_code == 503
    monkeypatch.setattr(chat_apply, "write_json", original)
    store.save("wiki/temas/existing.md", "\ufeff# Original\r\n", version("# Revised"))
    before = path.read_bytes()
    assert apply(api, body).status_code == 409
    assert path.read_bytes() == before
    assert store.read("wiki/temas/existing.md")["version"] == body["version"]


def test_partial_history_cannot_be_applied_and_no_journal_or_note_changes_are_created(store, api, proposal):
    path, body = proposal
    with path.open("ab") as stream:
        stream.write(b'{"rol":"usuario","texto":"part')
    source = path.read_bytes()
    assert apply(api, body).status_code == 409
    assert path.read_bytes() == source
    assert not (store.home / ".factory/chat-apply.json").exists()


def test_proposals_cannot_escape_vault_or_change_non_markdown_files(store, api):
    for number, ruta in enumerate(("../outside.md", ".factory/secret.md", "notes.txt", "C:\\private.md")):
        identifier = f"escape{number}"
        path = history(store.home, identifier, [dict(rol="asistente", texto=f"<<<CAMBIO {ruta}>>>\nunsafe\n<<<FIN>>>")])
        before = path.read_bytes()
        result = apply(api, dict(project="demo", id=identifier, msg=0, i=0, version=""))
        assert result.status_code in (400,403)
        assert path.read_bytes() == before
    assert not (store.home / ".factory/chat-apply.json").exists()


def test_corrupt_pending_journal_is_preserved_and_blocks_all_other_proposals(store, api, proposal):
    path, body = proposal
    journal = store.home / ".factory/chat-apply.json"
    journal.write_bytes(b'{"broken":')
    before = path.read_bytes()
    assert apply(api, body).status_code == 503
    assert journal.read_bytes() == b'{"broken":' and path.read_bytes() == before


def test_unterminated_valid_history_gets_one_separator_and_new_document_recovers_without_index(
        store, api, proposal, monkeypatch):
    path, body = proposal
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    body = body | dict(i=1, version="")
    original = chat_apply.append_event
    def failed(path, size, expected, event):
        assert event.startswith(b"\n")
        with path.open("ab") as stream:
            stream.write(event[:8])
        raise OSError("Synthetic partial append")
    monkeypatch.setattr(chat_apply, "append_event", failed)
    assert apply(api, body).status_code == 503
    monkeypatch.setattr(chat_apply, "append_event", original)
    (store.home / ".factory/documents.sqlite").unlink()
    refreshed = get(api, id="apply01").json()["mensajes"][1]["cambios"][1]
    assert refreshed["recuperable"] and refreshed["version"] == ""
    assert apply(api, body).status_code == 200
    assert store.read("wiki/temas/new.md")["markdown"] == "# New"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(records) == 3 and records[-1]["rol"] == "aplicado"
