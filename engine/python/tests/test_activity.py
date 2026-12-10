import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.activity import humanize_live, live_summary
from factory_api.app import create_app
from factory_api.markdown import MarkdownError
from factory_p0.inventory import ROOT


@pytest.fixture
def activity_home(tmp_path):
    (tmp_path / "vault").mkdir()
    (tmp_path / ".factory").mkdir()
    (tmp_path / "factory.psd1").write_text("@{ ProjectName = 'demo' }")
    (tmp_path / "projects.json").write_text(json.dumps({"demo": str(tmp_path)}))
    return tmp_path


def node_summary(home, events):
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{liveSummary}} = await import({json.dumps(module)});
        const fs = await import('node:fs');
        console.log(JSON.stringify(liveSummary({json.dumps(str(home))},JSON.parse(fs.readFileSync(0,'utf8')))));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               input=json.dumps(events).encode("utf-8"),
                               check=True, capture_output=True, timeout=30)
    return json.loads(completed.stdout)


def sample_events():
    return [
        dict(kind="quota", limit=20, status="allowed", utilization=0.25, resetsAt="later"),
        dict(kind="start", agent="builder", model="fake", provider="test", task="T-001", ts="start"),
        *[dict(kind="tool", name=name, target=r"C:\repo\src\code.py", ts=str(i), agent="builder")
          for i, name in enumerate(("Read", "Edit", "MultiEdit", "NotebookEdit", "Write",
                                    "Glob", "Grep", "Bash", "Task", "custom"))],
        dict(kind="text", text="Thought", agent="builder", ts="text"),
        dict(kind="step", text="Check", agent="builder", ts="step"),
        dict(kind="detail", text="Details"),
    ]


@pytest.mark.parametrize("case", ["empty", "no-start", "running", "paused", "finished",
                                  "new-start", "detail-only", "missing-fields"])
def test_complete_live_models_match_node(activity_home, case):
    events, state = sample_events(), None
    if case == "empty":
        events = []
    elif case == "no-start":
        events = events[2:]
    elif case == "paused":
        state = dict(id="T-001", nextStage="review", round=2, status="pausada",
                     pauseReason="risk", pauseDetail="Review required")
    elif case == "finished":
        events.append(dict(kind="end", agent="builder", ok=False, ts="end"))
    elif case == "new-start":
        events.extend([dict(kind="end", agent="builder", ok=True),
                       dict(kind="start", agent="reviewer", provider="test", ts="next"),
                       dict(kind="tool", name="Read", target="file.md", agent="reviewer", ts="read")])
    elif case == "detail-only":
        events = [dict(kind="detail", text="No tool yet")]
    elif case == "missing-fields":
        events = [dict(kind="quota"), dict(kind="start"), dict(kind="tool"), dict(kind="step")]
    (activity_home / ".factory" / "state.json").write_text(json.dumps(state))
    assert live_summary(events, state) == node_summary(activity_home, events)


def test_every_tool_humanization_matches_node(activity_home):
    events = sample_events()
    module = (ROOT / "engine" / "dashboard" / "status-lib.js").as_uri()
    script = f"""
        const {{humanizeLive}} = await import({json.dumps(module)});
        console.log(JSON.stringify({json.dumps(events)}.map(humanizeLive)));
    """
    completed = subprocess.run(["node", "--input-type=module", "-e", script],
                               check=True, capture_output=True, timeout=30)
    assert [humanize_live(event) for event in events] == json.loads(completed.stdout)


def test_http_live_uses_incremental_history_and_validated_state(activity_home):
    home, token = activity_home, "abcdef01" * 8
    log = home / ".factory" / "live.jsonl"
    rows = [dict(kind="tool", name="Read", target=f"{i}.md", ts=str(i), agent="builder")
            for i in range(610)]
    raw = "".join(json.dumps(row) + "\n" for row in rows)
    log.write_text(raw)
    with TestClient(create_app(ROOT / "engine", home / "projects.json", token=token),
                    base_url="http://127.0.0.1:5680",
                    headers={"x-factory-token": token}) as session:
        response = session.get("/api/live", params={"project": "demo"})
        assert response.status_code == 200
        assert response.json() == node_summary(home, rows[-600:])
        assert log.read_text() == raw
        with log.open("a") as stream:
            stream.write('{"kind":"end"')
        assert session.get("/api/live?project=demo").json() == response.json()
        with log.open("a") as stream:
            stream.write(',"agent":"builder","ts":"end"}\n')
        assert session.get("/api/live?project=demo").json()["terminada"]
        log.write_text('{"kind":"tool","text":false}\n')
        assert session.get("/api/live?project=demo").status_code == 503
        assert log.read_text() == '{"kind":"tool","text":false}\n'
        log.write_text("")
        state = home / ".factory" / "state.json"
        state.write_text("{bad")
        assert session.get("/api/live?project=demo").status_code == 503
        assert state.read_text() == "{bad"
        state.write_text("null")
        assert session.get("/api/live?project=demo").json() == live_summary([], None)
        assert session.get("/api/live?project=missing").status_code == 404
        assert session.get("/api/live?project=demo", headers={"x-factory-token": "bad"}).status_code == 403


def test_malformed_pause_detail_is_not_silently_stringified():
    with pytest.raises(MarkdownError, match="Motivo"):
        live_summary([], dict(id="T-001", nextStage="build", pauseDetail={}))
