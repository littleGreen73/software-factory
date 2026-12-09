"""Paridad de core.tests.ps1, findings.tests.ps1 y review-integrity.tests.ps1 que faltaban:
metadatos de agentes en estado y bitacora, procesos huerfanos tras timeout y claims del builder.
"""
import os
import re
import subprocess
import sys
import textwrap
import time

import pytest

from factory_core.providers import ProviderConfig
from factory_core.selection import TASKS
from test_parity_publication import make_pipeline

pytestmark = pytest.mark.usefixtures("no_external_network")


class ModelRouter:
    """Router falso con proveedor visible, como el real, para registrar el modelo del agente."""

    def __init__(self, respond, model="claude-sonnet-5-5"):
        self.respond = respond
        self.providers = [ProviderConfig(kind="claude", model=model)]

    def invoke_validated(self, tools, prompt, invocation, parser):
        return parser(self.respond(tools, prompt, invocation))


def builder_then_ok(tools, prompt, invocation):
    if invocation.role == "builder":
        tools.write_file("source.txt", "after")
        return "FICHEROS: source.txt\nRESULTADO: LISTO"
    if invocation.role == "verifier":
        return "H1: REFUTADO | source.txt no tiene ese defecto\nVERIFICACION: HECHA"
    return "VEREDICTO: OK\nRIESGO: bajo"


def test_agents_metadata_records_prompt_version_hash_and_model(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    pipeline.router_factory = lambda role: ModelRouter(builder_then_ok)
    pipeline.next()
    pipeline.step()
    pipeline.step()
    agents = pipeline.status()["agents"]
    assert re.fullmatch(r"v\d+\.\d+\.\d+ #[0-9a-f]{8} · claude-sonnet-5-5", agents["reviewer"])
    assert re.fullmatch(r"v\d+\.\d+\.\d+ #[0-9a-f]{8} · claude-sonnet-5-5", agents["builder"])


def test_log_records_engine_version_and_agents(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    pipeline.router_factory = lambda role: ModelRouter(builder_then_ok)
    assert pipeline.run()["result"] == "merge"
    text = (pipeline.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").read_text(encoding="utf-8")
    assert re.search(r"Motor: v0\.0\.1[\s\S]*Agentes: [^\n]*reviewer v\d", text)


def test_verifier_version_is_recorded(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    pipeline.config = pipeline.config.model_copy(update={"VerifyFindings": True})

    def review(tools, prompt, invocation):
        if invocation.role == "builder":
            tools.write_file("source.txt", "after")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        if invocation.role == "reviewer":
            return ("HALLAZGO: blocker | 90 | source.txt:1 | defecto | linea 1 | arreglar\n"
                    "VEREDICTO: FALLOS\nRIESGO: bajo")
        return "H1: REFUTADO | ok.test.js prueba lo contrario\nVERIFICACION: HECHA"

    pipeline.router_factory = lambda role: ModelRouter(review)
    pipeline.next()
    pipeline.step()
    pipeline.step()
    assert re.match(r"v\d+\.\d+\.\d+", pipeline.status()["agents"]["verifier"])


def alive(pid: int) -> bool:
    if os.name == "nt":
        output = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True,
                                text=True, timeout=30).stdout
        return str(pid) in output
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A reaped-later zombie is not a running orphan.
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii") as stream:
            return stream.read().split()[2] != "Z"
    except OSError:
        return True


def test_gate_timeout_leaves_no_orphan_child_process(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    pid_file = tmp_path / "child.pid"
    script = tmp_path / "slow_tests.py"
    script.write_text(textwrap.dedent(f"""
        import subprocess, sys, time
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        open({str(pid_file)!r}, "w").write(str(child.pid))
        time.sleep(300)
    """), encoding="utf-8")
    pipeline.config = pipeline.config.model_copy(update={
        "TestCmd": f'"{sys.executable}" "{script}"', "GateTimeoutSec": 2})
    pipeline.next()
    pipeline.step()
    pipeline.step()
    started = time.monotonic()
    result = pipeline.step()
    assert result["timeout"] and time.monotonic() - started < 100
    pid = int(pid_file.read_text())
    deadline = time.monotonic() + 15
    while alive(pid) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not alive(pid)


def test_wrong_claims_record_both_differences_and_explicit_feedback(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)

    def wrong(tools, prompt, invocation):
        tools.write_file("source.txt", "after")
        return "FICHEROS: nonexistent.js\nRESULTADO: LISTO"

    pipeline.router_factory = lambda role: ModelRouter(wrong)
    pipeline.next()
    result = pipeline.step()
    assert not result["ready"] and result["claims"] == "no-coincide"
    claims = pipeline.status()["claims"]
    assert "nonexistent.js" in claims["faltan"]
    # Python only commits declared files: the undeclared change stays visible as uncommitted.
    assert "source.txt" in claims["sinConfirmar"]
    feedback = (pipeline.logs / "T-9-feedback.txt").read_text(encoding="utf-8")
    assert "diff_matches_claims" in feedback


def test_unchanged_branch_block_reason_explains_no_changes(tmp_path):
    pipeline, _ = make_pipeline(tmp_path, remote=False)
    pipeline.router_factory = lambda role: ModelRouter(
        lambda tools, prompt, invocation: "FICHEROS: (ninguno)\nRESULTADO: LISTO")
    pipeline.next()
    pipeline.step()
    result = pipeline.step()
    assert result["guard"] == "sin-cambios" and not result["ok"]
    assert "sin ningún cambio" in pipeline.status()["blockReason"]
    assert (pipeline.vault / TASKS / "pending" / "T-9-x.md").exists()
