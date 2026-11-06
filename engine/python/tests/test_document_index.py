import json
import os
import sqlite3
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MAX_MD, MarkdownError, MarkdownStore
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


def test_large_index_paginates_searches_deep_links_and_rebuilds(store):
    for i in range(720):
        store.new(f"nota-{i:04d}.md", f"# Nota {i}\nFactura [[a/b/c/d/e/f/g/h/destino]]")
    destination = "a/b/c/d/e/f/g/h/destino.md"
    store.new(destination, "# Destino")

    with DocumentIndex(store) as index:
        info = index.sync()
        assert info["total"] == 721
        files = []
        for offset in range(0, info["total"], 113):
            page = index.list(offset, 113)
            assert page["total"] == 721
            files.extend(page["ficheros"])
        assert len(files) == len(set(files)) == 721
        assert destination in files
        assert index.search("Factura", 700, 50)["resultados"]
        assert index.search("Factura")["total"] == 720
        assert len(index.backlinks(destination, 700, 50)["ficheros"]) == 20

    (store.home / ".factory" / "documents.sqlite").unlink()
    with DocumentIndex(store) as rebuilt:
        rebuilt.sync()
        assert rebuilt.search("Factura")["total"] == 720


def test_external_edits_moves_deletions_unicode_and_literal_fts_reconcile(store):
    store.new("Árbol.md", "# Árbol before\n\nNeedle * literal [[folder/nota]] [[nota]]")
    store.new("folder/nota.md", "uno")
    store.new("other/nota.md", "dos")
    with DocumentIndex(store) as index:
        index.sync()
        assert index.search("árbol")["total"] == 1
        assert index.search("* literal")["resultados"][0]["ruta"] == "Árbol.md"
        assert index.search('needle" OR *')["total"] == 0
        assert index.resolve("nota")["ruta"] is None
        assert index.backlinks("folder/nota.md")["ficheros"] == ["Árbol.md"]

        path = store.vault / "Árbol.md"
        before = path.stat()
        path.write_text("# Árbol after\n\nNeedle * literal [[folder/nota]] [[nota]]", encoding="utf-8")
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert index.sync()["updated"] == 1
        assert index.search("before")["total"] == 0
        assert index.search("after")["total"] == 1

        moved = store.vault / "moved" / "nota.md"
        moved.parent.mkdir(parents=True)
        os.replace(store.vault / "folder" / "nota.md", moved)
        (store.vault / "other" / "nota.md").unlink()
        index.sync()
        assert index.list()["total"] == 2
        assert index.resolve("nota")["ruta"] == "moved/nota.md"
        assert index.backlinks("moved/nota.md")["ficheros"] == ["Árbol.md"]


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


def test_schema_one_rebuilds_structured_records_from_cached_text(store, monkeypatch):
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-001-task.md"
    spec = "02_Requisitos_y_Consultoria/specs/SPEC-001-login.md"
    store.new(task, "titulo: Login\nproyecto: demo\nriesgo: alto\n")
    store.new(spec, "# SPEC-001 · Login\n**Estado**: Aprobada\n")
    with DocumentIndex(store) as index:
        index.sync()
        index.db.execute("DROP TABLE document_records")
        index.db.execute("PRAGMA user_version=1")
        index.db.commit()

    def must_not_read(relative):
        pytest.fail("schema migration must rebuild records from cached indexed text")

    monkeypatch.setattr(store, "read", must_not_read)
    with DocumentIndex(store) as migrated:
        assert migrated.db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert migrated.sync()["updated"] == 0
        rows = migrated.db.execute(
            "SELECT kind,id,project FROM document_records ORDER BY kind,id"
        ).fetchall()
        assert [tuple(row) for row in rows] == [
            ("spec", "SPEC-001", ""),
            ("task", "T-001", "demo"),
        ]


def test_large_files_stay_visible_but_out_of_search(store):
    path = store.vault / "enorme.md"
    path.write_bytes(b"a" * (MAX_MD + 1))
    with DocumentIndex(store) as index:
        assert index.sync()["excluded"] == 1
        assert index.list()["ficheros"] == ["enorme.md"]
        assert index.search("aaa")["total"] == 0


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
    deep_path = "a/b/c/d/e/f/g/h/profundo.md"
    assert client.post("/api/md/nuevo", json={
        "project": "demo", "ruta": deep_path, "markdown": "# Deep search marker"}).status_code == 201
    assert client.post("/api/md/nuevo", json={
        "project": "demo", "ruta": "enlace.md",
        "markdown": "[[a/b/c/d/e/f/g/h/profundo]]"}).status_code == 201
    page = client.get("/api/md/lista", params={"project": "demo", "limit": 1}).json()
    assert len(page["ficheros"]) == 1 and page["nextOffset"] is not None
    assert client.get("/api/md/buscar", params={
        "project": "demo", "q": "Deep search marker"}).json()["total"] == 1
    assert client.get("/api/md/resolver", params={
        "project": "demo", "nombre": "profundo"}).json()["ruta"] == deep_path
    assert client.get("/api/md/backlinks", params={
        "project": "demo", "ruta": deep_path}).json()["ficheros"] == ["enlace.md"]
    assert client.get("/api/md/lista", params={"project": "demo", "limit": 0}).status_code == 400
    assert client.get("/api/md/backlinks", params={
        "project": "demo", "ruta": "../outside.md"}).status_code == 403
    db_file = store.home / ".factory" / "documents.sqlite"
    db_file.write_bytes(b"synthetic corrupt database")
    assert client.get("/api/md/lista", params={"project": "demo"}).status_code == 503
    assert db_file.read_bytes() == b"synthetic corrupt database"
