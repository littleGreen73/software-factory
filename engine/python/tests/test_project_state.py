import json
import os
import subprocess
from datetime import datetime, timezone

import pytest

from factory_api.document_index import DocumentIndex
from factory_api.markdown import MarkdownError
from factory_api.records import ProjectSource
from factory_api.technical_audit import clear_git_snapshots, compare, git_snapshot, technical_audit
from factory_core.repository import Repository, RepositoryError
from factory_p0.inventory import ROOT
from test_objects import store, client


@pytest.fixture
def target(store, monkeypatch):
    target = store.home / "target"
    target.mkdir()
    subprocess.run(["git", "init", "--initial-branch=main", str(target)],
                   check=True, capture_output=True, timeout=15)
    repo = Repository(target)
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-01-02T03:04:05Z")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-02T03:04:05Z")
    (target / "README.md").write_text("Synthetic repository\n")
    repo.git("add", "README.md")
    commit(repo, "Initial T-004")
    return repo


def commit(repo, message):
    repo.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", message)


@pytest.mark.parametrize("case", ["tec", "queue", "shared", "branches"])
def test_complete_native_technical_audit_matches_node_snapshot(store, target, case):
    if case == "queue":
        (store.vault / "03_Arquitectura_y_Codigo" / "TEC-01.md").unlink()
        store.new("03_Arquitectura_y_Codigo/tasks/done/T-004-copy.md", "titulo: Duplicate legacy row")
    if case == "branches":
        target.git("switch", "-c", "factory/T-001")
        commit(target, "Build T-001 | T-999 and T-0044")
        target.git("switch", "main")
        (target.path / "dirty.txt").write_text("Untracked\n")
    closed = store.vault / "03_Arquitectura_y_Codigo" / "tasks" / "done" / "T-004.md"
    os.utime(closed, (1700000000.1234, 1700000000.1234))
    with DocumentIndex(store) as index:
        index.sync()
        source = index.project_source(shared=case == "shared", project="demo")
        index_file = target.path / ".git" / "index"
        index_before = (index_file.read_bytes(), index_file.stat().st_mtime_ns)
        snapshot = git_snapshot(target.path)
        assert (index_file.read_bytes(), index_file.stat().st_mtime_ns) == index_before
        actual = technical_audit(source, snapshot)
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    document_module = (ROOT / "engine" / "dashboard" / "document-index.js").as_uri()
    script = f"""
        const {{technicalAudit}} = await import({json.dumps(module)});
        const {{DocumentIndex}} = await import({json.dumps(document_module)});
        const home = {json.dumps(str(store.home))}, index = new DocumentIndex(home);
        index.sync();
        console.log(JSON.stringify(technicalAudit(home,index.projectSource({{
            shared:{json.dumps(case == 'shared')},project:'demo'}}))));
        index.close();
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=45)
    expected = json.loads(completed.stdout)
    assert actual.keys() == expected.keys()
    for key in expected:
        assert actual[key] == expected[key], key
    if case == "branches":
        assert actual["ramasSinFusionar"] == ["factory/T-001"] and not actual["limpio"]
        assert "T-0044" in actual["commits"]["ids"] and actual["commits"]["ids"]["T-004"]["asunto"] == "Initial T-004"
    if case == "queue":
        assert actual["global"]["hechas"] == 2 and actual["cola"]["hechas"] == 2
    if case == "shared":
        assert actual["global"]["total"] == 6 and actual["cola"]["bloqueadas"] == 0


@pytest.mark.parametrize("case", ["ok", "template", "missing", "nine", "ten", "twenty-four",
                                  "twenty-five", "negative", "deadline", "stale"])
def test_deviation_thresholds_deadlines_staleness_and_traffic_light_match_node(case):
    phase = dict(codigo="F1", nombre="Base", pct=50, deadline="", estado="active")
    status = dict(plantilla=False, fases=[phase], ultimaActualizacion="")
    actual_phase = dict(codigo="F1", pct=50, hechas=1, total=2, horasHechas=1, horasTotal=2)
    audit = dict(fases=[actual_phase], origen="TEC", ultimaActividad=None)
    if case == "template":
        status["plantilla"] = True
    elif case == "missing":
        phase["codigo"] = "F2"
    elif case in {"nine", "ten", "twenty-four", "twenty-five"}:
        actual_phase["pct"] += {"nine": 9, "ten": 10, "twenty-four": 24, "twenty-five": 25}[case]
    elif case == "negative":
        actual_phase["pct"] = 25
    elif case == "deadline":
        phase["deadline"] = "03/03/2026"
    elif case == "stale":
        status["ultimaActualizacion"] = "2026-03-01"
        audit["ultimaActividad"] = "2026-03-02T00:00:00.000Z"
    today = datetime(2026, 3, 4, tzinfo=timezone.utc)
    actual = compare(status, audit, today)
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{compare}} = await import({json.dumps(module)});
        console.log(JSON.stringify(compare({json.dumps(status)},{json.dumps(audit)},new Date('2026-03-04T00:00:00Z'))));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert actual == json.loads(completed.stdout)
    level = "bad" if case in {"twenty-five", "negative"} else "warn" if case in {
        "template", "ten", "twenty-four", "deadline", "stale"} else "ok"
    assert actual["semaforo"]["nivel"] == level


def test_authenticated_full_state_and_parts_match_real_node_http(store, client, target):
    store.new("03_Arquitectura_y_Codigo/partes/2026-01-03-parte.md",
              "---\nhoras_anotadas: 1,5\nfase: F1\n---\n# Pending\n")
    store.new("03_Arquitectura_y_Codigo/partes/2026-01-04-parte.md",
              "horas_anotadas: 2\nfase: F2\n**Aplicado**: yes\n")
    store.new("03_Arquitectura_y_Codigo/partes/sub/2026-01-05-parte.md", "horas_anotadas: 99\n")
    response = client.get("/api/estado?project=demo")
    assert response.status_code == 200
    actual = response.json()
    assert "traza" in actual and actual["resumen"]["huecos"] == len(actual["traza"]["huecos"])
    assert actual["resumen"]["horasAnotadas"] == 3.5 and actual["resumen"]["partesSinAplicar"] == 1
    assert len(actual["partes"]) == 2
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    script = f"""
        const {{createServer}} = await import({json.dumps(module)});
        const app = createServer({{registryFile:{json.dumps(str(store.home / 'projects.json'))},
            providersFile:{json.dumps(str(store.home / 'providers.json'))},token:'synthetic'}});
        const port = await app.listen(0);
        try {{
            const response = await fetch(`http://127.0.0.1:${{port}}/api/estado?project=demo`);
            if (!response.ok) throw new Error('HTTP '+response.status+': '+await response.text());
            console.log(JSON.stringify(await response.json()));
        }} finally {{ await app.close(); }}
    """
    wrapped = "(async () => {" + script + "})().catch(error => { console.error(error); process.exitCode = 1; });"
    completed = subprocess.run(["node", "-e", wrapped], capture_output=True, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    assert actual == json.loads(completed.stdout)
    assert client.get("/api/estado?project=nope").status_code == 404
    assert client.get("/api/estado?project=demo", headers={"x-factory-token": "bad"}).status_code == 403
    assert target.branch() == "main"


def test_git_errors_are_explicit_and_never_report_a_clean_empty_repository(store, client, target, monkeypatch):
    with pytest.raises(MarkdownError) as error:
        git_snapshot(store.home / "absent")
    assert error.value.status == 503
    with pytest.raises(MarkdownError) as error:
        git_snapshot(target.path, "absent")
    assert error.value.status == 409
    target.git("branch", "-m", "develop")
    assert git_snapshot(target.path, "develop")["status"] == ""
    (store.home / "factory.psd1").write_text("@{ ProjectName = 'demo'; BaseBranch = 'develop' }")
    assert client.get("/api/estado?project=demo").status_code == 200
    monkeypatch.setattr(Repository, "git", lambda *args, **kwargs: (_ for _ in ()).throw(RepositoryError("failed")))
    clear_git_snapshots()  # sin cache (como Node tras 30 s o al cambiar .git), un fallo de git es explicito
    assert client.get("/api/estado?project=demo").status_code == 503


def test_state_corruption_and_ambiguous_shared_scope_block_before_git(store, client):
    state = store.home / ".factory" / "state.json"
    state.write_text("{bad")
    assert client.get("/api/estado?project=demo").status_code == 503
    assert state.read_text() == "{bad"
    (store.home / "factory.psd1").write_text("@{ SharedVault = $true }")
    assert client.get("/api/estado?project=demo").status_code == 409


def test_corrupt_usage_history_blocks_state_and_recovers_after_source_repair(store, client, target):
    source = store.home / ".factory" / "usage.jsonl"
    source.parent.mkdir(parents=True, exist_ok=True)
    damaged = b'{"task":"T-001"}\n{broken\n'
    source.write_bytes(damaged)
    response = client.get("/api/estado?project=demo")
    assert response.status_code == 503
    assert source.read_bytes() == damaged
    assert response.json()["error"] == "Linea de historial no valida; no se avanzo el indice"
    source.write_text(json.dumps(dict(task="T-001", agent="builder", model="test", costUSD=0.1)) + "\n",
                      encoding="utf-8")
    recovered = client.get("/api/estado?project=demo")
    assert recovered.status_code == 200
    assert recovered.json()["consumo"]["total"]["llamadas"] == 1


def test_git_output_limit_cannot_return_truncated_success(target):
    limited = Repository(target.path, output_limit=1024)
    limited.output_limit = 1
    with pytest.raises(RepositoryError, match="demasiado grande"):
        limited.git("log", "--oneline")


def test_epoch_zero_task_timestamp_is_not_confused_with_missing_data(tmp_path):
    task = dict(id="T-001", k="done", archivo="T-001.md")
    source = ProjectSource({}, [task], [], frozenset(), {"done/T-001.md": 0})
    actual = technical_audit(source, dict(log="", ramas="", status=""))
    assert actual["ultimaActividad"] == "1970-01-01T00:00:00.000Z"
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{technicalAudit}} = await import({json.dumps(module)});
        const source = {{taskRecords:()=>[{json.dumps(task)}],taskMtime:()=>new Date(0),
            readAll:()=>'',ls:()=>[],excludedTaskIds:new Set()}};
        console.log(JSON.stringify(technicalAudit({json.dumps(str(tmp_path))},source)));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert actual == json.loads(completed.stdout)


def test_oversized_part_blocks_state_but_not_unrelated_object_listings(store, client, target):
    from factory_api.markdown import MAX_MD

    relative = "03_Arquitectura_y_Codigo/partes/2026-01-03-parte.md"
    store.new(relative, "horas_anotadas: 1\n")
    (store.vault / relative).write_bytes(b"x" * (MAX_MD + 1))
    with DocumentIndex(store) as index:
        index.sync()
        assert relative not in index.project_source().documents
        with pytest.raises(MarkdownError, match="estructurado demasiado grande"):
            index.project_source(include_parts=True)
    assert client.get("/api/objetos?project=demo").status_code == 200
    response = client.get("/api/estado?project=demo")
    assert response.status_code == 503
    assert "estructurado demasiado grande" in response.json()["error"]
