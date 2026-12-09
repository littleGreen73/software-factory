"""Paridad de pilot-e2e.tests.ps1: simulacion de punta a punta sin cuota con el runner Python.

Agentes simulados que escriben codigo y tests de verdad; la puerta ejecuta `node --test` real.
Cubre fusion y bitacora, puerta de fase, dependencias, urgente, spec por aprobar, riesgo alto,
tests en rojo, bloqueo por vueltas y pausa por cuota (codigo 2).
"""
import shutil
import subprocess

import pytest

from factory_core.models import Configuration
from factory_core.pipeline import Pipeline
from factory_core.providers import ProviderPaused
from factory_core.runner import run_queue
from factory_core.selection import SPECS, TASKS
from factory_p0.inventory import ROOT

pytestmark = [pytest.mark.usefixtures("no_external_network"),
              pytest.mark.skipif(shutil.which("node") is None, reason="La puerta del piloto usa node --test")]


def git(*args) -> str:
    return subprocess.run(["git", *map(str, args)], check=True, capture_output=True, text=True,
                          timeout=120).stdout.strip()


class Pilot:
    PLAN = {"T-107": ["bad", "good"], "T-108": ["bad", "bad", "bad"]}

    def __init__(self, root):
        self.home, self.engine = root / "sim", root / "engine"
        self.target, self.vault = self.home / "target", self.home / "vault"
        self.pending = self.vault / TASKS / "pending"
        self.tasks = self.vault / TASKS
        for folder in (self.pending, self.vault / SPECS, self.vault / "revisar", self.target):
            folder.mkdir(parents=True, exist_ok=True)
        (self.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").write_text("# bitacora\n", encoding="utf-8")
        (self.vault / "log.md").write_text("# log\n", encoding="utf-8")
        shutil.copytree(ROOT / "engine" / "regression" / "seed", self.target, dirs_exist_ok=True)
        git("-C", self.target, "init", "-q", "-b", "main")
        git("-C", self.target, "config", "user.name", "Fixture")
        git("-C", self.target, "config", "user.email", "fixture@example.invalid")
        git("-C", self.target, "add", "-A")
        git("-C", self.target, "-c", "commit.gpgsign=false", "commit", "-qm", "seed de simulación")
        self.engine.mkdir()
        shutil.copytree(ROOT / "engine" / "prompts", self.engine / "prompts")
        self.counts: dict[str, int] = {}
        self.quota = False
        self.config = Configuration(TestCmd="node --test")

    def add_task(self, task, front="", body=""):
        (self.pending / f"{task}-sim.md").write_text(
            f'---\nid: {task}\ntitulo: "Simulación {task}"\nestado: pendiente\n{front}---\n'
            f"## Qué se pide\nAñadir la función de {task}.\n{body}", encoding="utf-8")

    def respond(self, tools, prompt, invocation):
        if invocation.role == "spec_writer":
            tools.write_file("02_Requisitos_y_Consultoria/specs/SPEC-900-sim.md",
                             "# SPEC-900\n**Estado**: Aprobada\nSpec simulada.\n")
            return "SPEC: 02_Requisitos_y_Consultoria/specs/SPEC-900-sim.md"
        if invocation.role == "builder":
            task = tools.root.name
            count = self.counts.get(task, 0)
            self.counts[task] = count + 1
            modes = self.PLAN.get(task, ["good"])
            mode = modes[min(count, len(modes) - 1)]
            function = "f_" + task.replace("-", "_")
            source = tools.read_file("src/saludo.js")
            if f"function {function}(" not in source:
                tools.write_file("src/saludo.js", source + f"\nexport function {function}() {{ return '{task}'; }}\n")
            expected = task if mode == "good" else "valor-incorrecto"
            tools.write_file("test/sim.test.js",
                             "import test from 'node:test';\nimport assert from 'node:assert/strict';\n"
                             f"import {{ {function} }} from '../src/saludo.js';\n"
                             f"test('{function}', () => {{ assert.equal({function}(), '{expected}'); }});\n")
            return "Hecho.\nFICHEROS: src/saludo.js, test/sim.test.js\nRESULTADO: LISTO"
        if self.quota:
            raise ProviderPaused("cuota", "Claude usage limit reached. Your limit will reset at 3pm.")
        return "Sin defectos.\nVEREDICTO: OK\nRIESGO: bajo"

    def run(self, maximum):
        pilot = self

        class Router:
            def invoke_validated(self, tools, prompt, invocation, parser):
                return parser(pilot.respond(tools, prompt, invocation))

        pipeline = Pipeline(self.engine, self.home, self.vault, self.config, "0.0.1",
                            target=self.target, router_factory=lambda role: Router())
        lines: list[str] = []
        code = run_queue(pipeline, maximum, lines.append)
        return code, "\n".join(lines), pipeline

    def merged(self, task) -> bool:
        return bool(git("-C", self.target, "log", "main", "--oneline", "--grep", f"factory: {task}"))


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    simulation = Pilot(tmp_path_factory.mktemp("pilot"))
    results = {}
    # Escenario 1: la tarea urgente se adelanta a la fase F1 abierta
    simulation.add_task("T-101", "origen: F1\n")
    simulation.add_task("T-109", "origen: F3\nprioridad: urgente\n")
    results["urgent"] = simulation.run(1)
    results["urgent_pending"] = (simulation.pending / "T-101-sim.md").exists()
    # Escenario 2: lote con fase, Depende, spec por aprobar, riesgo alto, tests en rojo y bloqueo
    simulation.add_task("T-100", "origen: F2\n")
    simulation.add_task("T-103", "", "Depende de: T-104\n")
    simulation.add_task("T-104")
    simulation.add_task("T-105", "spec: SPEC-905\n")
    simulation.add_task("T-106", "riesgo: alto\n")
    simulation.add_task("T-107")
    simulation.add_task("T-108")
    (simulation.vault / SPECS / "SPEC-905-sim.md").write_text(
        "# SPEC-905\n**Estado**: Borrador\nPendiente de aprobar.", encoding="utf-8")
    results["batch"] = simulation.run(10)
    results["main_tests"] = subprocess.run(["node", "--test"], cwd=simulation.target, capture_output=True,
                                           timeout=300).returncode
    # Escenario 3: la persona aprueba la spec y la tarea se construye sin spec_writer
    (simulation.vault / SPECS / "SPEC-905-sim.md").write_text(
        "# SPEC-905\n**Estado**: Aprobada\nAprobada por la persona.", encoding="utf-8")
    results["approved"] = simulation.run(1)
    # Escenario 4: pausa por cuota
    simulation.add_task("T-110")
    simulation.quota = True
    results["paused"] = simulation.run(1)
    results["paused_status"] = results["paused"][2].status()
    simulation.quota = False
    results["resumed"] = simulation.run(1)
    return simulation, results


def test_pilot_urgent_run_exits_zero(pilot):
    assert pilot[1]["urgent"][0] == 0


def test_pilot_urgent_task_is_taken_first(pilot):
    assert "== T-109" in pilot[1]["urgent"][1].splitlines()[0]


def test_pilot_urgent_task_is_done(pilot):
    simulation, _ = pilot
    assert (simulation.tasks / "done" / "T-109-sim.md").exists()


def test_pilot_other_task_stays_queued(pilot):
    assert pilot[1]["urgent_pending"]


def test_pilot_batch_run_exits_zero(pilot):
    assert pilot[1]["batch"][0] == 0


def test_pilot_phase_gate_and_dependencies_order(pilot):
    output = pilot[1]["batch"][1]
    assert 0 <= output.index("== T-101") < output.index("== T-100")
    assert 0 <= output.index("== T-104") < output.index("== T-103")


def test_pilot_unapproved_spec_is_not_taken_and_is_announced(pilot):
    simulation, results = pilot
    assert "== T-105" not in results["batch"][1]
    assert (simulation.pending / "T-105-sim.md").exists() or "== T-105" in results["approved"][1]
    assert "Esperando que se apruebe su spec en Diseño: T-105" in results["batch"][1]


def test_pilot_low_risk_tasks_are_merged(pilot):
    simulation, _ = pilot
    for task in ("T-100", "T-101", "T-103", "T-104", "T-107"):
        assert simulation.merged(task), task


def test_pilot_high_risk_task_is_pending_and_not_merged(pilot):
    simulation, results = pilot
    assert "cerrada: riesgo=alto → pr-pendiente" in results["batch"][1]
    assert not simulation.merged("T-106")
    assert git("-C", simulation.target, "branch", "--list", "factory/T-106")


def test_pilot_red_tests_return_to_builder_and_keep_log(pilot):
    simulation, _ = pilot
    assert simulation.counts["T-107"] == 2
    assert (simulation.home / ".factory" / "logs" / "T-107-tests.log").exists()


def test_pilot_exhausted_rounds_block_with_review_note(pilot):
    simulation, _ = pilot
    assert (simulation.tasks / "blocked" / "T-108-sim.md").exists()
    notes = list((simulation.vault / "revisar").glob("*T-108-bloqueada.md"))
    assert notes and "Tests en rojo" in notes[0].read_text(encoding="utf-8")
    assert not simulation.merged("T-108")


def test_pilot_log_records_tasks_and_second_round(pilot):
    simulation, _ = pilot
    text = (simulation.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md").read_text(encoding="utf-8")
    assert "- T-101" in text and "- T-106" in text
    entry = text[text.index("- T-107"):]
    assert "OK en 2 vuelta" in entry[:entry.find("####") if "####" in entry else None]


def test_pilot_main_tests_green_after_merges(pilot):
    assert pilot[1]["main_tests"] == 0


def test_pilot_clean_state_after_batch(pilot):
    assert "Cola vacía." in pilot[1]["batch"][1]


def test_pilot_approved_spec_task_builds_without_spec_writer(pilot):
    simulation, results = pilot
    assert "== T-105 (riesgo declarado: bajo) · spec aprobada de Diseño, sin spec_writer" in results["approved"][1]
    assert simulation.merged("T-105")


def test_pilot_quota_pause_exits_two_and_keeps_review_stage(pilot):
    _, results = pilot
    assert results["paused"][0] == 2
    status = results["paused_status"]
    assert status["status"] == "pausada" and status["nextStage"] == "review"


def test_pilot_relaunch_resumes_paused_task_in_review(pilot):
    simulation, results = pilot
    code, output, _ = results["resumed"]
    assert code == 0 and "Reanudando T-110 en la etapa 'review'" in output
    assert simulation.merged("T-110")
