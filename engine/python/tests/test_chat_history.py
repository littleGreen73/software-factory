import json
import os
import subprocess

import pytest

from factory_api.chat_routes import parse_changes
from factory_api.history_index import HistoryIndex
from factory_p0.inventory import ROOT
from test_objects import store, client


def history(home, identifier, records, *, ending=b""):
    directory = home / ".factory" / "chat"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (identifier + ".jsonl")
    path.write_bytes(b"".join(json.dumps(record, ensure_ascii=False).encode() + b"\n" for record in records) + ending)
    return path


def get(client, path="", **query):
    return client.get("/api/chat" + path, params=dict(project="demo", **query))


def oracle(store, paths):
    script = f"""
        const {{createServer}} = await import({json.dumps((ROOT / "engine/dashboard/server.js").as_uri())});
        const app=createServer({{registryFile:{json.dumps(str(store.home / "projects.json"))},token:'synthetic'}});
        const port=await app.listen(0), result=[];
        try {{
            for(const path of {json.dumps(paths)}) {{
                const r=await fetch(`http://127.0.0.1:${{port}}${{path}}`,{{headers:{{'x-factory-token':'synthetic'}}}});
                if(!r.ok) throw new Error(await r.text());
                result.push(await r.json());
            }}
            console.log(JSON.stringify(result));
        }} finally {{ await app.close(); }}
    """
    completed = subprocess.run(["node", "-e", "(async()=>{" + script + "})().catch(e=>{console.error(e);process.exit(1)})"],
                               capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(completed.stdout)


def test_complete_chat_pages_and_proposal_diffs_match_real_node_http_without_writes(store, client):
    store.new("wiki/temas/existing.md", "\ufeff# Existing\r\n")
    text = ("Review\n<<<CAMBIO wiki/temas/existing.md>>>\n# Revised\n<<<FIN>>>\n"
            "<<<CAMBIO wiki/temas/new.md>>>\n# New\n<<<FIN>>>")
    path = history(store.home, "chat001", [
        dict(rol="usuario", texto="Question", ts="2026-11-03T10:00:00Z"),
        dict(rol="asistente", texto=text, ts="2026-11-03T10:00:01Z"),
        dict(rol="aplicado", msg=1, i=0, ts="2026-11-03T10:00:02Z"),
        dict(rol="error", texto="Synthetic error", ts="2026-11-03T10:00:03Z"),
        dict(rol="usuario", texto="Later", ts="2026-11-03T10:00:04Z"),
    ])
    history(store.home, "chat002", [dict(rol="usuario", texto="Other question", ts="2026-11-03T11:00:00Z")])
    paths = ["/api/chat/lista?project=demo&limit=1",
             "/api/chat/lista?project=demo&offset=1&limit=1",
             "/api/chat?project=demo&id=chat001&limit=2",
             "/api/chat?project=demo&id=chat001&before=3&limit=2",
             "/api/chat?project=demo&id=chat001&limit=100",
             "/api/chat?project=demo&id=absent1"]
    before = {note: note.read_bytes() for note in store.vault.rglob("*.md")}
    source = path.read_bytes()
    actual = [client.get(url).json() for url in paths]
    assert actual == oracle(store, paths)
    changes = actual[4]["mensajes"][1]["cambios"]
    assert changes[0]["aplicado"] and changes[0]["actual"] == "\ufeff# Existing\r\n"
    assert not changes[1]["existe"] and changes[1]["version"] == ""
    assert path.read_bytes() == source
    assert all(note.read_bytes() == raw for note, raw in before.items())
    assert not (store.vault / "wiki/temas/new.md").exists()


def test_sql_paging_large_conversations_never_skips_or_duplicates_ordinals(store, client):
    records = [dict(rol="usuario" if number % 2 else "asistente",
                    texto=f"Message {number}", ts=f"{number:06}") for number in range(1201)]
    history(store.home, "large01", records)
    seen, bound = [], None
    while True:
        page = get(client, id="large01", limit=100, **({"before":bound} if bound is not None else {}))
        assert page.status_code == 200
        data = page.json()
        seen[0:0] = [message["idx"] for message in data["mensajes"]]
        bound = data["before"]
        if bound is None:
            break
    assert seen == list(range(1201))
    for number in range(105):
        history(store.home, f"list{number:03}", [dict(rol="usuario", texto=f"Title {number}", ts=f"{number:06}")])
    first = get(client, "/lista", limit=100).json()
    second = get(client, "/lista", limit=100, offset=first["nextOffset"]).json()
    assert first["total"] == 106 and second["nextOffset"] is None
    assert len({item["id"] for item in first["conversaciones"] + second["conversaciones"]}) == 106


def test_unchanged_sources_are_not_redecoded_on_repeated_paginated_requests(store, client, monkeypatch):
    history(store.home, "cached1", [dict(rol="usuario", texto="Cached")])
    assert get(client, id="cached1").status_code == 200
    def forbidden(*args):
        raise AssertionError("Unchanged source redecoded")
    monkeypatch.setattr(HistoryIndex, "_decode", forbidden)
    assert get(client, id="cached1").status_code == 200
    assert get(client, "/lista").status_code == 200


def test_partial_history_is_visible_and_append_completion_keeps_ordinals(store, client):
    path = history(store.home, "partial", [dict(rol="usuario", texto="Complete")],
                   ending=b'{"rol":"asistente","texto":"pend')
    result = get(client, id="partial")
    assert result.status_code == 200 and result.json()["pendingBytes"] > 0
    assert len(result.json()["mensajes"]) == 1
    assert get(client, "/lista").json()["pendingBytes"] > 0
    with path.open("ab") as stream:
        stream.write(b'ing"}\n')
    result = get(client, id="partial").json()
    assert "pendingBytes" not in result and [message["idx"] for message in result["mensajes"]] == [0,1]


@pytest.mark.parametrize("record", [b'{"rol":"usuario","texto":1}\n', b'not-json\n', b'[]\n',
                                  b'{"rol":"usuario","texto":"a","texto":"b"}\n'])
def test_corrupt_history_fails_explicitly_and_preserves_original_source(store, client, record):
    path = history(store.home, "corrupt", [], ending=record)
    assert get(client, id="corrupt").status_code == 503
    assert get(client, "/lista").status_code == 503
    assert path.read_bytes() == record


@pytest.mark.parametrize("query", [
    dict(id="../outside"), dict(id="short"), dict(id="upperCASE"), dict(id="valid01", before="-1"),
    dict(id="valid01", before="9007199254740992"), dict(id="valid01", limit="0"),
    dict(id="valid01", limit="101"), dict(id="valid01", before="1.5"),
])
def test_invalid_conversation_paging_and_paths_fail_before_reading_sources(store, client, query):
    assert get(client, **query).status_code == 400


def test_other_project_history_is_isolated_even_with_the_same_conversation_id(store, client, tmp_path):
    home = tmp_path / "other"
    (home / "vault").mkdir(parents=True)
    (home / "factory.psd1").write_text("@{ProjectName='other'}")
    registry = store.home / "projects.json"
    registry.write_text(json.dumps({"demo":str(store.home), "other":str(home)}))
    history(home, "same001", [dict(rol="usuario", texto="Other private message")])
    assert get(client, id="same001").json()["mensajes"] == []
    assert get(client, "/lista").json()["conversaciones"] == []


def test_proposals_keep_five_limit_and_path_errors_without_touching_files(store, client):
    text = "".join(f"<<<CAMBIO {'../outside.md' if number == 0 else f'new{number}.md'}>>>\n"
                   f"# {number}\n<<<FIN>>>\n" for number in range(7))
    assert len(parse_changes(text)) == 5
    history(store.home, "propose", [dict(rol="asistente", texto=text)])
    result = get(client, id="propose").json()["mensajes"][0]
    assert len(result["cambios"]) == 5 and result["cambios"][0]["error"]
    assert result["texto"] == "(propuesta de cambios)"
    assert not (store.home.parent / "outside.md").exists()


def test_index_reconciles_deleted_conversations_and_same_stamp_replacements(store, client):
    path = history(store.home, "edited1", [dict(rol="usuario", texto="first")])
    assert get(client, "/lista").json()["conversaciones"][0]["titulo"] == "first"
    stamp = path.stat()
    path.write_bytes(path.read_bytes().replace(b"first", b"other"))
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert get(client, id="edited1").json()["mensajes"][0]["texto"] == "other"
    path.write_bytes(b'{"rol":"usuario","texto":"truncated"}')
    result = get(client, id="edited1").json()
    assert [(message["idx"], message["texto"]) for message in result["mensajes"]] == [(0, "truncated")]
    path.unlink()
    assert get(client, "/lista").json()["total"] == 0


def test_response_budget_fails_explicitly_instead_of_truncating_messages(store, client):
    text = "x" * 2_000_001
    history(store.home, "bounded", [dict(rol="asistente", texto=text), dict(rol="usuario", texto=text)])
    assert get(client, id="bounded").status_code == 413
    assert get(client, id="bounded", limit=1).status_code == 200


def test_history_index_preserves_records_larger_than_one_read_chunk(store, client):
    text = "x" * 70_000
    history(store.home, "chunked", [
        dict(rol="asistente", texto=text),
        dict(rol="usuario", texto="ultimo"),
    ])
    result = get(client, id="chunked", limit=2)
    assert result.status_code == 200
    assert [message["texto"] for message in result.json()["mensajes"]] == [text, "ultimo"]


@pytest.mark.parametrize("record", [
    dict(rol="asistente", texto=None), dict(rol="error", texto=[]),
    dict(rol="aplicado", msg=True, i=0), dict(rol="aplicado", msg=0, i=-1),
])
def test_invalid_chat_schema_cannot_look_like_empty_conversations(store, client, record):
    history(store.home, "invalid", [record])
    assert get(client, "/lista").status_code == 503
    assert get(client, id="invalid").status_code == 503


def test_linked_history_directory_is_never_followed(store, client, tmp_path):
    outside = tmp_path / "outside-history"
    outside.mkdir()
    directory = store.home / ".factory" / "chat"
    try:
        directory.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Windows symlink privilege unavailable")
    assert get(client, "/lista").status_code == 403
    assert get(client, id="linked1").status_code == 403
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("query", [dict(limit=0), dict(limit=101), dict(offset=-1), dict(offset="1.5")])
def test_invalid_conversation_list_paging_fails_explicitly(store, client, query):
    assert get(client, "/lista", **query).status_code == 400
