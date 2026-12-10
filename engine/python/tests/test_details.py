import json
import subprocess

import pytest

from factory_api.detail_routes import findings, run_view
from factory_api.document_index import DocumentIndex
from factory_api.markdown import MarkdownError, MarkdownStore
from factory_p0.inventory import ROOT
from test_objects import store, client
from test_project_state import target, commit


def oracle(store, queries, resource="/api/ficha"):
    module = (ROOT / "engine" / "dashboard" / "server.js").as_uri()
    script = f"""
        const {{createServer}} = await import({json.dumps(module)});
        const app = createServer({{registryFile:{json.dumps(str(store.home / 'projects.json'))},
            providersFile:{json.dumps(str(store.home / 'providers.json'))},token:'synthetic'}});
        const port = await app.listen(0), results = [];
        try {{
            for (const query of {json.dumps(queries)}) {{
                const url = new URL({json.dumps(resource)},`http://127.0.0.1:${{port}}`);
                url.search = new URLSearchParams({{project:'demo',...query}});
                const response = await fetch(url);
                if (!response.ok) throw new Error('HTTP '+response.status+': '+await response.text());
                results.push(await response.json());
            }}
            console.log(JSON.stringify(results));
        }} finally {{ await app.close(); }}
    """
    completed = subprocess.run(["node", "-e", "(async()=>{" + script + "})().catch(error=>{"
                                "console.error(error);process.exitCode=1;});"],
                               capture_output=True, timeout=90)
    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    return json.loads(completed.stdout)


@pytest.mark.parametrize("shared", [False, True])
def test_complete_task_and_spec_http_cards_match_real_node(store, client, target, shared):
    (store.home / "factory.psd1").write_text(
        "@{ ProjectName = 'demo'; SharedVault = " + ("$true" if shared else "$false") + " }")
    for relative, append in [
        ("02_Requisitos_y_Consultoria/specs/SPEC-001.md",
         "\n## Por qué\nA synthetic need with [[links]].\n\n## Limits\nNot in summary.\n"),
        ("02_Requisitos_y_Consultoria/specs/SPEC-002.md", "\n**Requisito**: RF-99\n"),
        ("03_Arquitectura_y_Codigo/TEC-01.md", ""),
    ]:
        note = store.read(relative)
        text = note["markdown"]
        if relative.endswith("TEC-01.md"):
            text = text.replace("SPEC-001/FR-001 |", "SPEC-001/FR-001, SPEC-001/FR-999 |", 1)
        store.save(relative, text + append, note["version"])
    store.new("03_Arquitectura_y_Codigo/BITACORA.md",
              "#### [2026-01-02] - T-0010\nWrong task.\n"
              "#### [2026-01-02] - T-001\n\n First \nSecond\n#### Next\nExcluded\n")
    store.new("revisar/20260102-T-001-bloqueada.md", "  " + "Blocked 😀 " * 120 + "  ")
    store.new("02_Requisitos_y_Consultoria/REQ-PLANTILLA.md", "# RF-01: Ignored")
    commit(target, "Decoy T-0010")
    commit(target, "Prefix decoy prefixT-001")
    commit(target, "Implement T-001 and SPEC-001")
    log = store.home / ".factory" / "logs" / "T-001-hallazgos.json"
    log.parent.mkdir()
    log.write_text(json.dumps(dict(reportados=3, unicos=2, confirmados=1, refutados=1,
        verificado=True, veredicto="Cambios", veredictoReviewer="Cambios", ronda=2, fecha="2026-01-02",
        lista=[dict(severidad="alta", confianza=9, ubicacion="src/app.py:1", defecto="Synthetic",
                    evidencia="Only local", arreglo="Repair", estado="confirmado", motivo="Proof")]),
        ensure_ascii=False), encoding="utf-8")
    with (store.home / ".factory" / "usage.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(dict(task="T-001", ts="2026-01-02", agent="reviewer", model=None,
                                    wallMs=1500, input=2, cacheRead=3, cacheWrite=4, output=5,
                                    provider="custom", costUSD=0.25, usdKnown=True, timedOut=True)) + "\n")
    queries = [dict(kind="task", id=f"T-{i:03d}") for i in (1, 2, 3, 4, 5, 6, 8)]
    queries += [dict(kind="spec", id=f"SPEC-{i:03d}") for i in (1, 2)]
    responses = [client.get("/api/ficha", params=dict(project="demo", **query)) for query in queries]
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    actual = [response.json() for response in responses]
    assert actual == oracle(store, queries)
    assert actual[0]["bitacora"] == ["First", "Second"]
    assert len(actual[0]["commits"]) == 1
    assert next(fr for fr in actual[0]["frs"] if fr["id"] == "FR-999")["falta"]
    assert actual[0]["runs"][-1]["seg"] == 2 and actual[0]["runs"][-1]["entrada"] == 9
    assert actual[-1]["rfs"] == [dict(id="RF-99", titulo="", md="", linea=0, falta=True)]
    assert actual[-2]["resumen"] == "A synthetic need with [[links]]."


@pytest.mark.parametrize("query,status", [
    (dict(kind="task", id="T-999"), 404), (dict(kind="spec", id="SPEC-999"), 404),
    (dict(kind="task", id="T-0010"), 404), (dict(kind="other", id="T-001"), 400),
    (dict(kind="task", id="../T-001"), 400), (dict(kind="spec", id="T-001"), 400),
    (dict(kind="task", id="T-" + "0" * 101), 400),
])
def test_invalid_or_missing_detail_is_not_an_empty_success(store, client, query, status):
    response = client.get("/api/ficha", params=dict(project="demo", **query))
    assert response.status_code == status
    assert "error" in response.json()


def test_unknown_project_detail_is_not_found(client):
    response = client.get("/api/ficha", params=dict(project="missing", kind="task", id="T-001"))
    assert response.status_code == 404
    assert "error" in response.json()


def test_shared_card_cannot_leak_foreign_task_and_requires_owner(store, client):
    config = store.home / "factory.psd1"
    config.write_text("@{ SharedVault = $true; ProjectName = 'demo' }")
    assert client.get("/api/ficha", params=dict(project="demo", kind="task", id="T-007")).status_code == 404
    config.write_text("@{ SharedVault = $true }")
    assert client.get("/api/ficha", params=dict(project="demo", kind="spec", id="SPEC-001")).status_code == 409


@pytest.mark.parametrize("text", ["{", "null", "[]", '{"lista":[null]}', '{"reportados":"bad"}'])
def test_corrupt_findings_fail_explicitly_and_are_preserved(store, client, text):
    log = store.home / ".factory" / "logs" / "T-001-hallazgos.json"
    log.parent.mkdir()
    log.write_text(text)
    response = client.get("/api/ficha", params=dict(project="demo", kind="task", id="T-001"))
    assert response.status_code == 503 and "hallazgos" in response.json()["error"]
    assert log.read_text() == text


def test_task_git_failure_is_visible_but_spec_card_does_not_require_a_clone(store, client):
    assert client.get("/api/ficha", params=dict(project="demo", kind="task", id="T-001")).status_code == 503
    assert client.get("/api/ficha", params=dict(project="demo", kind="spec", id="SPEC-001")).status_code == 200


def test_detail_notes_use_one_nested_snapshot_without_rereading_markdown(store, monkeypatch):
    with DocumentIndex(store) as index:
        index.sync()
        monkeypatch.setattr(MarkdownStore, "read", lambda *args: pytest.fail("Unexpected file read"))
        with index.snapshot():
            assert index.db.in_transaction
            source = index.project_source()
            assert index.db.in_transaction and source.specs
            assert index.cached_text("02_Requisitos_y_Consultoria/specs/SPEC-001.md").startswith("# SPEC-001")
            assert index.cached_text("03_Arquitectura_y_Codigo/BITACORA.md") == ""
        assert not index.db.in_transaction
        index.db.execute("UPDATE documents SET excluded=1 WHERE ruta LIKE '%SPEC-001.md'")
        index.db.commit()
        with pytest.raises(MarkdownError, match="Documento de ficha"):
            index.cached_text("02_Requisitos_y_Consultoria/specs/SPEC-001.md")


def test_task_history_has_explicit_100_row_window_and_total(store, client, target):
    usage = store.home / ".factory" / "usage.jsonl"
    usage.write_text("".join(json.dumps(dict(task="T-001", ts=str(i), wallMs=500, costUSD=0.1,
                                             measured=False)) + "\n" for i in range(105)))
    response = client.get("/api/ficha", params=dict(project="demo", kind="task", id="T-001"))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["runsTotal"] == 105 and len(result["runs"]) == 100
    assert result["runs"][0]["ts"] == "5" and result["runs"][-1]["ts"] == "104"
    assert all(run["costeUSD"] is None and not run["medido"] for run in result["runs"])
    assert result == oracle(store, [dict(kind="task", id="T-001")])[0]


def test_native_findings_defaults_limits_and_unknown_run_costs(store):
    assert findings(store.home, "T-001") is None
    assert run_view(dict(costUSD=1, provider="custom"))["costeUSD"] is None
    assert run_view(dict(costUSD=1, usdKnown=True, measured=False))["costeUSD"] is None
    path = store.home / ".factory" / "logs" / "T-001-hallazgos.json"
    path.parent.mkdir()
    path.write_text(json.dumps(dict(lista=[dict(defecto="a" * 405)] * 55)))
    result = findings(store.home, "T-001")
    assert len(result["lista"]) == 50 and len(result["lista"][0]["defecto"]) == 400
    assert result["ronda"] == 0 and result["veredicto"] == ""


def test_findings_reject_parent_links_and_nonregular_sources(store, monkeypatch):
    directory = store.home / ".factory" / "logs"
    monkeypatch.setattr("factory_api.detail_routes.linked", lambda path: path == directory)
    with pytest.raises(MarkdownError, match="enlace"):
        findings(store.home, "T-001")
    monkeypatch.setattr("factory_api.detail_routes.linked", lambda path: False)
    (directory / "T-001-hallazgos.json").mkdir(parents=True)
    with pytest.raises(MarkdownError, match="regular"):
        findings(store.home, "T-001")


@pytest.mark.parametrize("row", [dict(wallMs="bad"), dict(input=[]), dict(model={})])
def test_corrupt_run_fields_are_explicit_errors_instead_of_fake_metrics(row):
    with pytest.raises(MarkdownError, match="ejecucion"):
        run_view(row)
