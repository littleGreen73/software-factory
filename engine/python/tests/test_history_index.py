import json
import os
import subprocess

import pytest

from factory_api.document_index import DocumentIndex
from factory_api.history_index import MAX_LINE, HistoryIndex
from factory_api.markdown import MarkdownError, MarkdownStore
from factory_core.configuration import Project
from factory_core.models import Configuration
from factory_p0.inventory import ROOT


@pytest.fixture
def history(tmp_path):
    (tmp_path / "vault").mkdir()
    store = MarkdownStore(Project("demo", tmp_path, tmp_path / "vault",
                                 tmp_path / "target", Configuration()))
    with DocumentIndex(store) as index:
        yield HistoryIndex(index.db, tmp_path)


def write_rows(history, rows, source="usage.jsonl"):
    file = history.home / ".factory" / source
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return file


def test_incremental_append_partial_last_line_and_corrupt_line_are_transactional(history):
    file = write_rows(history, [dict(task="T-001", costUSD=0.1)])
    assert history.ingest("usage.jsonl") == dict(inserted=1, pendingBytes=0)
    assert history.ingest("usage.jsonl") == dict(inserted=0, pendingBytes=0)
    with file.open("ab") as stream:
        stream.write(b'{"task":"T-002","costUSD":')
    assert history.ingest("usage.jsonl")["pendingBytes"] > 0
    assert history.usage()["total"]["llamadas"] == 1
    with file.open("ab") as stream:
        stream.write(b"0.2}\n")
    assert history.usage()["total"]["llamadas"] == 2
    prior = dict(history.db.execute("SELECT * FROM history_sources").fetchone())
    with file.open("ab") as stream:
        stream.write(b'{"task":"T-003"}\ninvalid\n')
    with pytest.raises(MarkdownError) as caught:
        history.ingest("usage.jsonl")
    assert caught.value.status == 503
    assert dict(history.db.execute("SELECT * FROM history_sources").fetchone()) == prior
    assert history.db.execute("SELECT count(*) FROM history_events").fetchone()[0] == 2


def test_missing_usage_history_is_empty_and_has_no_errors(history):
    summary = history.usage()
    assert summary["hayDatos"] is False
    assert summary["total"]["llamadas"] == 0
    assert summary["porTarea"] == []
    assert not history.db.in_transaction


def test_rewrite_truncation_removal_and_no_final_newline_preserve_authoritative_history(history):
    file = write_rows(history, [dict(task="T-001"), dict(task="T-002")])
    assert history.usage()["total"]["llamadas"] == 2
    file.write_text('{"task":"T-003"}', encoding="utf-8")
    assert history.usage()["porTarea"][0]["task"] == "T-003"
    with file.open("a", encoding="utf-8") as stream:
        stream.write('\n{"task":"T-004"}\n')
    assert history.usage()["total"]["llamadas"] == 2
    file.unlink()
    assert history.usage()["hayDatos"] is False
    assert not history.db.execute("SELECT * FROM history_sources").fetchall()


def test_native_usage_live_and_task_runs_match_node_on_same_sqlite_database(history):
    rows = [
        dict(ts="2026-11-03T00:00:00Z", task="T-001", agent="builder", model="model",
             provider="claude", costUSD=0.1, input=12, output=8, cacheRead=3, wallMs=300, retry=False),
        dict(task="T-001", agent="reviewer", model="model", provider="codex", usdKnown=False,
             costUSD=0.0, measured=False, input=10, output=4, wallMs=200, retry=True,
             timedOut=True, premiumRequests=1),
        dict(task="T-002", agent="builder", model="api", provider="openai", usdKnown=True,
             costUSD=0.012345, input=4, output=2, cacheWrite=7),
        dict(task="", agent="chat", model="ollama", provider="ollama", usdKnown=False, costUSD=None),
        dict(task="T-003", agent="builder", model="legacy", costUSD=0.005, input=1, output=1, wallMs=100),
    ]
    file = write_rows(history, rows)
    file.write_bytes(b"\xef\xbb\xbf" + file.read_bytes())
    write_rows(history, [dict(kind="start", ts="first"), dict(kind="end", ts="last")], "live.jsonl")
    native = dict(usage=history.usage(), live=history.live(), runs=history.task_runs("T-001"))
    module = (ROOT / "engine" / "dashboard" / "document-index.js").as_uri()
    history_module = (ROOT / "engine" / "dashboard" / "history-index.js").as_uri()
    script = f"""
        const {{DocumentIndex}} = await import({json.dumps(module)});
        const {{HistoryIndex}} = await import({json.dumps(history_module)});
        const index = new DocumentIndex({json.dumps(str(history.home))});
        const history = new HistoryIndex(index.db,{json.dumps(str(history.home))});
        console.log(JSON.stringify({{usage:history.usage(),live:history.live(),runs:history.taskRuns('T-001')}}));
        index.close();
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert native == json.loads(completed.stdout)
    assert native["usage"]["total"]["sinCosteUSD"] == 2
    assert native["usage"]["total"]["costUSD"] == pytest.approx(0.1173)
    providers = {row["proveedor"]: row for row in native["usage"]["porProveedor"]}
    assert providers["claude"]["llamadas"] == 2
    assert providers["codex"]["premium"] == 1
    with file.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(rows[0]) + "\n")
    assert history.usage()["total"]["llamadas"] == 6


def test_long_chat_pages_preserve_ordinals_and_ingest_appended_messages_once(history):
    chat = history.home / ".factory" / "chat"
    chat.mkdir(parents=True)
    file = chat / "abc123.jsonl"
    records = [dict(rol="usuario", texto=f"Mensaje {number}", ts="2026-10-30T12:00:00Z")
               for number in range(205)]
    file.write_text("\ufeff" + "".join(json.dumps(record) + "\n" for record in records),
                    encoding="utf-8")
    seen, before = [], None
    while True:
        page = history.conversation("abc123", before, 40)
        seen.extend(record["idx"] for record in page["records"])
        before = page["before"]
        if before is None:
            break
    assert len(set(seen)) == 205 and min(seen) == 0 and max(seen) == 204
    with file.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(dict(rol="asistente", texto="Respuesta", ts="later")) + "\n")
        stream.write(json.dumps(dict(rol="aplicado", msg=205, i=0)) + "\n")
    result = history.conversation("abc123")
    assert result["records"][-1]["idx"] == 205
    assert result["applied"] == ["205:0"]
    assert history.ingest("chat/abc123.jsonl") == dict(inserted=0, pendingBytes=0)
    assert history.db.execute(
        "SELECT count(*) FROM history_events WHERE source='chat/abc123.jsonl'"
    ).fetchone()[0] == 207
    assert history.conversations()["total"] == 1


def test_live_and_task_runs_are_bounded_by_sql_not_by_loading_all_events(history):
    write_rows(history, [dict(task="T-001", n=number) for number in range(205)])
    runs = history.task_runs("T-001")
    assert runs["total"] == 205 and len(runs["rows"]) == 100
    assert runs["rows"][0]["n"] == 105 and runs["rows"][-1]["n"] == 204
    write_rows(history, [dict(kind="step", n=number) for number in range(650)], "live.jsonl")
    live = history.live()
    assert len(live) == 600 and live[0]["n"] == 50


@pytest.mark.parametrize("source", ["../other.jsonl", "chat/../private.jsonl",
                                   "chat/short.jsonl", "providers.json", "other.jsonl"])
def test_history_source_allowlist_is_confined(history, source):
    with pytest.raises(MarkdownError) as caught:
        history.ingest(source)
    assert caught.value.status == 400


@pytest.mark.parametrize("raw", [
    b"[]\n", b'{"a":1,"a":2}\n', b'{"input":NaN}\n', b'{"input":1e999}\n',
    b'{"kind":{}}\n', b'{"ts":123}\n', b'{"kind":"\\ud800"}\n', b"\xff\n",
])
def test_invalid_history_is_preserved_and_never_advanced(history, raw):
    file = history.home / ".factory" / "usage.jsonl"
    file.write_bytes(raw)
    with pytest.raises(MarkdownError) as caught:
        history.ingest("usage.jsonl")
    assert caught.value.status == 503
    assert file.read_bytes() == raw
    assert history.db.execute("SELECT count(*) FROM history_events").fetchone()[0] == 0


def test_history_line_bound_is_explicit_and_never_partially_committed(history):
    file = history.home / ".factory" / "usage.jsonl"
    file.write_bytes(b'{"text":"' + b"x" * MAX_LINE + b'"}\n')
    with pytest.raises(MarkdownError) as caught:
        history.ingest("usage.jsonl")
    assert caught.value.status == 413
    assert not history.db.execute("SELECT * FROM history_sources").fetchall()


def test_middle_rewrite_with_same_size_and_mtime_is_detected_by_change_time(history):
    file = write_rows(history, [dict(task="T-001", costUSD=0.1, n=number) for number in range(400)])
    assert history.usage()["total"]["costUSD"] == 40
    before = file.stat()
    lines = file.read_bytes().splitlines(keepends=True)
    lines[200] = lines[200].replace(b"0.1", b"0.9")
    file.write_bytes(b"".join(lines))
    os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert file.stat().st_size == before.st_size
    assert history.usage()["total"]["costUSD"] == pytest.approx(40.8)
