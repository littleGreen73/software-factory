import json
import os
import subprocess

import pytest

from factory_api.development import read_tail
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MAX_MD
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_project_state import target


@pytest.mark.parametrize("shared", [False, True])
def test_complete_development_http_without_git_matches_real_node_server(store, client, shared):
    if shared:
        (store.home / "factory.psd1").write_text("@{ ProjectName = 'demo'; SharedVault = $true }")
    store.new("03_Arquitectura_y_Codigo/tasks/pending/T-009.md", "titulo: Paused\nen_espera: true\n")
    store.new("revisar/T-007-bloqueada.md", "# Blocked")
    store.new("03_Arquitectura_y_Codigo/BITACORA.md", "entry\n" * 1000)
    store.new("log.md", "wiki\n" * 1000)
    logs = store.home / ".factory" / "logs"
    logs.mkdir()
    (logs / "20261103-123045-builder.log").write_bytes(
        b"\xef\xbb\xbfFICHEROS: a.py\r\nRESULTADO: LISTO\r\n")
    (logs / "20261103-123146-reviewer.log").write_bytes(
        ("Details\n" * 1000 + "VEREDICTO: OK\r\nRIESGO: bajo\r\n").encode())
    (logs / "T-001-tests.log").write_text("Native gate OK\n")
    (logs / "ignored.txt").write_text("not an agent step")
    state = dict(id="T-001", nextStage="build")
    (store.home / ".factory" / "state.json").write_text(json.dumps(state))
    response = client.get("/api/status?project=demo&git=0")
    assert response.status_code == 200
    actual = response.json()
    assert actual["state"] == state
    assert actual["steps"][0]["resultado"] == ["RESULTADO: LISTO"]
    assert actual["steps"][1]["resultado"] == ["VEREDICTO: OK", "RIESGO: bajo"]
    assert actual["tests"] == ["T-001-tests.log"]
    assert actual["sinProyecto"] == (["T-002.md", "T-008.md", "T-009.md"] if shared else [])
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    script = f"""
        const {{createServer}} = await import({json.dumps(module)});
        const app = createServer({{registryFile:{json.dumps(str(store.home / 'projects.json'))},
            providersFile:{json.dumps(str(store.home / 'providers.json'))},token:'synthetic'}});
        const port = await app.listen(0);
        try {{
            const response = await fetch(`http://127.0.0.1:${{port}}/api/status?project=demo&git=0`);
            if (!response.ok) throw new Error('HTTP '+response.status+': '+await response.text());
            console.log(JSON.stringify(await response.json()));
        }} finally {{ await app.close(); }}
    """
    wrapped = "(async () => {" + script + "})().catch(error => { console.error(error); process.exitCode = 1; });"
    completed = subprocess.run(["node", "-e", wrapped], capture_output=True, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    expected = json.loads(completed.stdout)
    assert actual.keys() == expected.keys()
    for key in expected:
        assert actual[key] == expected[key], key


def test_status_returns_indexed_queue_and_rejects_corrupt_engine_state(store, client):
    task = "03_Arquitectura_y_Codigo/tasks/pending/T-987654-status.md"
    store.new(task, "titulo: Indexed task\n")
    response = client.get("/api/status", params={"project": "demo", "git": "0"})
    assert response.status_code == 200 and task.rsplit("/", 1)[-1] in response.json()["pendientes"]

    state = store.home / ".factory" / "state.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("{broken")
    broken = client.get("/api/status", params={"project": "demo", "git": "0"})
    assert broken.status_code == 503 and "state.json" in broken.json()["error"]
    assert state.read_text() == "{broken"


def test_shared_indexed_queue_excludes_foreign_waiting_tasks(store, client):
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; SharedVault = $true }", encoding="utf-8"
    )
    own = "03_Arquitectura_y_Codigo/tasks/pending/T-011-own.md"
    foreign = "03_Arquitectura_y_Codigo/tasks/pending/T-012-foreign.md"
    store.new(own, "proyecto: demo\nen_espera: true\n")
    store.new(foreign, "proyecto: other\nen_espera: true\n")
    response = client.get("/api/status", params={"project": "demo", "git": "0"})
    assert response.status_code == 200
    result = response.json()
    assert "T-011-own.md" in result["pendientes"]
    assert "T-012-foreign.md" not in result["pendientes"]
    assert "T-012-foreign.md" not in result.get("enEspera", [])


def test_development_git_is_local_readonly_and_includes_native_gate_logs(store, client, target):
    target.git("branch", "factory/T-001")
    logs = store.home / ".factory" / "logs"
    logs.mkdir()
    (logs / "T-001-tests.log").write_text("Gate passed\n")
    index = target.path / ".git" / "index"
    before = index.read_bytes(), index.stat().st_mtime_ns
    response = client.get("/api/status?project=demo")
    assert response.status_code == 200
    result = response.json()
    assert result["ramas"] == ["factory/T-001"]
    assert result["commits"] == target.git("log", "--all", "--oneline", "-n", "8").strip().splitlines()
    assert (index.read_bytes(), index.stat().st_mtime_ns) == before
    assert result["tests"] == ["T-001-tests.log"] and result["steps"] == []
    assert target.branch() == "main"


def test_queue_reads_only_task_metadata_not_unrelated_design_documents(store, client):
    req = store.vault / "02_Requisitos_y_Consultoria" / "REQ-01.md"
    req.write_bytes(b"x" * (MAX_MD + 1))
    with DocumentIndex(store) as index:
        index.sync()
        index.db.execute("UPDATE document_records SET metadata='invalid' WHERE kind='spec'")
        index.db.commit()
        scope = index.task_source()
        assert scope.documents == {} and scope.specs == []
        assert len(scope.tasks) == 7
    assert client.get("/api/status?project=demo&git=0").status_code == 200
    assert client.get("/api/objetos?project=demo").status_code == 503


def test_watch_is_stable_and_detects_changes_even_if_config_mtime_and_size_are_preserved(store, client):
    def signature():
        response = client.get("/api/watch?project=demo")
        assert response.status_code == 200, response.text
        value = response.json()["signature"]
        assert len(value) == 64
        return value

    before = signature()
    assert signature() == before
    config = store.home / "factory.psd1"
    info = config.stat()
    config.write_text(config.read_text().replace("demo", "DEMO"))
    os.utime(config, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert config.stat().st_size == info.st_size
    after = signature()
    assert after != before and signature() == after
    store.new("03_Arquitectura_y_Codigo/tasks/pending/T-100.md", "titulo: New task")
    assert signature() != after


def test_log_tails_are_bounded_and_do_not_return_unpaired_surrogates(tmp_path):
    path = tmp_path / "output.log"
    path.write_text("😀xxx", encoding="utf-8")
    assert read_tail(path, 4) == "…xxx"
    path.write_bytes(b"\xef\xbb\xbf" + b"x" * 40000 + b"\r\nRESULTADO: LISTO\r\n")
    text = read_tail(path)
    assert text.startswith("…") and text.endswith("\r\nRESULTADO: LISTO\r\n")
    assert len(text.encode("utf-16-le")) == 8002
    assert read_tail(tmp_path / "absent.log") == ""


def test_invalid_state_missing_git_and_internal_links_are_explicit(store, client, monkeypatch):
    assert client.get("/api/status?project=demo").status_code == 503
    assert client.get("/api/status?project=demo&git=0").status_code == 200
    state = store.home / ".factory" / "state.json"
    state.write_text("{bad")
    assert client.get("/api/status?project=demo&git=0").status_code == 503
    assert state.read_text() == "{bad"
    state.write_text("null")
    import factory_api.development as development

    monkeypatch.setattr(development, "linked", lambda path: path.name == "logs")
    assert client.get("/api/status?project=demo&git=0").status_code == 409
    assert client.get("/api/watch?project=demo").status_code == 409
    assert client.get("/api/watch?project=demo", headers={"x-factory-token": "bad"}).status_code == 403
