import json
import os
import sqlite3
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MarkdownError, MarkdownStore
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


@pytest.fixture
def store(tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    return MarkdownStore(Project("demo", tmp_path, vault, tmp_path / "target", Configuration()))


def test_index_reconciliation_pagination_literals_and_ambiguity(store):
    store.new("a.md", "# Title\r\nNeedle * literal\n[[folder/note]] [[note]]")
    store.new("folder/note.md", "one")
    store.new("other/note.md", "two")
    with DocumentIndex(store) as index:
        assert index.sync()["updated"] == 3
        assert index.sync()["updated"] == 0
        assert index.list(0, 1)["nextOffset"] == 1
        assert index.list(2, 1)["nextOffset"] is None
        assert index.search("* literal")["resultados"][0]["ruta"] == "a.md"
        assert index.search("le", 0, 1)["total"] == 1
        assert index.search('needle" OR *')["total"] == 0
        assert index.resolve("note") == {"ruta": None,
                                        "candidatos": ["folder/note.md", "other/note.md"]}
        assert index.resolve("folder/note")["ruta"] == "folder/note.md"
        assert index.backlinks("folder/note.md")["ficheros"] == ["a.md"]
        assert index.backlinks("other/note.md")["ficheros"] == []
        assert index.backlinks("other/note.md")["ambiguo"]
        (store.vault / "a.md").unlink()
        assert index.sync()["deleted"] == 1
        assert index.search("needle")["total"] == 0
        assert index.backlinks("folder/note.md")["total"] == 0


def test_external_edit_with_preserved_mtime_and_size_is_detected(store):
    store.new("note.md", "before")
    path = store.vault / "note.md"
    with DocumentIndex(store) as index:
        index.sync()
        old = path.stat()
        path.write_text("after!")
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
        assert index.sync()["updated"] == 1
        assert index.search("after!")["total"] == 1


@pytest.mark.parametrize("offset,limit", [("-1", "2"), ("0", "501"), ("0", "0"),
                                        (True, 1), ("9" * 100, 1)])
def test_pagination_is_bounded_and_strict(offset, limit):
    with pytest.raises(MarkdownError):
        DocumentIndex.pagination(offset, limit)


def test_existing_node_database_and_return_to_node_remain_compatible(store):
    store.new("note.md", "# Note\n[[other]]")
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-001-task.md"
    original = store.new(task, "id: T-001\ntitulo: Before\n")
    script = f"""
        const {{ DocumentIndex }} = await import({json.dumps((ROOT / 'engine' / 'dashboard' / 'document-index.js').as_uri())});
        const index = new DocumentIndex({json.dumps(str(store.home))});
        index.sync();
        index.db.close();
    """
    subprocess.run(["node", "--input-type=module", "-e", script],
                   check=True, capture_output=True, timeout=30)
    with DocumentIndex(store) as index:
        index.sync()
        assert set(index.list()["ficheros"]) == {"note.md", task}
        assert index.db.execute("PRAGMA user_version").fetchone()[0] == 2
    store.new("new.md", "needle")
    store.save(task, "id: T-001\ntitulo: After\n", original["version"])
    with DocumentIndex(store) as index:
        index.sync()
        row = index.db.execute("SELECT metadata FROM document_records WHERE ruta=?", (task,)).fetchone()
        assert json.loads(row[0])["titulo"] == "After"
    verify = script.replace("index.db.close();", """
        if (index.list().total !== 3 || index.search('needle').total !== 1) throw Error('rollback mismatch');
        const row = index.db.prepare("SELECT metadata FROM document_records WHERE id=?").get('T-001');
        if (JSON.parse(row.metadata).titulo !== 'After') throw Error('stale task metadata');
        index.db.close();
    """)
    subprocess.run(["node", "--input-type=module", "-e", verify],
                   check=True, capture_output=True, timeout=30)


def test_newer_or_corrupt_index_is_not_reset(store):
    path = store.home / ".factory"
    path.mkdir()
    db_file = path / "documents.sqlite"
    with sqlite3.connect(db_file) as db:
        db.execute("PRAGMA user_version=99")
    original = db_file.read_bytes()
    with pytest.raises(MarkdownError):
        DocumentIndex(store)
    assert db_file.read_bytes() == original
    db_file.write_bytes(b"synthetic corrupt database")
    with pytest.raises(sqlite3.DatabaseError):
        DocumentIndex(store)
    assert db_file.read_bytes() == b"synthetic corrupt database"


def test_authenticated_http_documents_roundtrip_and_external_conflict(store):
    (store.home / "factory.psd1").write_text("@{}")
    registry = store.home / "projects.json"
    registry.write_text(json.dumps({"demo": str(store.home)}))
    token = "abcdef01" * 8
    client = TestClient(create_app(ROOT / "engine", registry, token=token),
                        base_url="http://127.0.0.1:5680", headers={"x-factory-token": token})
    created = client.post("/api/md/nuevo", json={"project": "demo", "ruta": "note.md",
                                                "markdown": "# Before\r\n"})
    assert created.status_code == 201
    document = client.get("/api/md", params={"project": "demo", "ruta": "note.md"}).json()
    result = client.get("/api/md/lista", params={"project": "demo", "limit": 1})
    assert result.json()["ficheros"] == ["note.md"] and result.json()["nextOffset"] is None
    body = {"project": "demo", **document, "markdown": "# After\n"}
    assert client.post("/api/md/guardar", json=body).status_code == 200
    assert client.post("/api/md/guardar", json=body).status_code == 409
    assert client.get("/api/md/buscar", params={"project": "demo", "q": "After"}).json()["total"] == 1
    rename = {"project": "demo", "ruta": "note.md", "nuevaRuta": "revisar/question.md",
              "version": document["version"]}
    assert client.post("/api/md/renombrar", json=rename).status_code == 409
    rename["version"] = store.read("note.md")["version"]
    assert client.post("/api/md/renombrar", json=rename).json()["ruta"] == "revisar/question.md"
    doubt = {"project": "demo", "ruta": "revisar/question.md", "confirmar": 1}
    assert client.post("/api/wiki/resolver-duda", json=doubt).status_code == 400
    doubt["confirmar"] = True
    assert client.post("/api/wiki/resolver-duda", json=doubt).json() == {
        "ruta": "revisar/resueltas/question.md"}
    assert client.post("/api/md/nuevo", json={"project": "demo", "ruta": "../escape.md"}).status_code == 403
    db_file = store.home / ".factory" / "documents.sqlite"
    db_file.write_bytes(b"synthetic corrupt database")
    assert client.get("/api/md/lista", params={"project": "demo"}).status_code == 503
    assert db_file.read_bytes() == b"synthetic corrupt database"
