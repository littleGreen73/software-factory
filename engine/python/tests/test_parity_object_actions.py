"""Paridad de objetos.test.js (acciones sobre tareas) contra la API Python.

Reproduce el mismo escenario secuencial que la suite legacy: mismo TEC, misma cola y las mismas
acciones en el mismo orden. Los casos dependen del estado que dejan los anteriores.
"""
import json
import re
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_p0.inventory import ROOT

TOKEN = "0123456789abcdef" * 4
TEC = """# TEC-01

### F0 · Base (6 h)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-001 | Alta | backend | 3 | — | SPEC-001/FR-001 | W | ok |
| T-002 | Alta bis | backend | 3 | T-001 | SPEC-001/FR-001 | W | ok |
| T-003 | Cierre | backend | 1 | — | SPEC-001/FR-001 | W | ok |
| T-004 | Bloqueada | backend | 1 | — | SPEC-001/FR-001 | W | ok |

### F1 · MVP (10 h)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-101 | Notas | backend | 4 | — | SPEC-002/FR-001 | W | ok |
| T-102 | Sin enviar | backend | 4 | — | SPEC-002/FR-001 | W | ok |
"""


def spec(n, titulo, estado="Aprobada (01/01/2026)", fase="F0 · Base"):
    return f"# SPEC-{n} · {titulo}\n\n**Estado**: {estado}\n**Fase**: {fase}\n**Requisito**: RF-01\n\n- **FR-001**: algo\n"


class Scenario:
    def __init__(self, root):
        self.home = root / "p"
        self.vault = self.home / "vault"
        self.tasks = self.vault / "03_Arquitectura_y_Codigo" / "tasks"
        self.tec = self.vault / "03_Arquitectura_y_Codigo" / "TEC-01-x-Planificacion.md"
        self.state = self.home / ".factory" / "state.json"
        w = self.write
        w(self.home / "factory.psd1", "@{\n    ProjectName = 'p'\n    SharedVault = $false\n}\n")
        w(self.vault / "02_Requisitos_y_Consultoria" / "REQ-01-x-Requisitos.md", "### RF-01 · Cosa\n")
        specs = self.vault / "02_Requisitos_y_Consultoria" / "specs"
        w(specs / "SPEC-001-uno.md", spec("001", "Primera"))
        w(specs / "SPEC-002-dos.md", spec("002", "Segunda", "Borrador", "F1 · MVP"))
        w(self.tec, TEC)
        w(self.tasks / "done" / "T-001-alta.md", "---\nid: T-001\nriesgo: bajo\n---\nx")
        w(self.tasks / "pending" / "T-002-alta-bis.md", "---\nid: T-002\nriesgo: alto\n---\nx")
        w(self.tasks / "pending" / "T-003-cierre.md", "---\nid: T-003\n---\nx")
        w(self.tasks / "blocked" / "T-004-bloq.md", "---\nid: T-004\n---\nx")
        w(self.tasks / "pending" / "T-101-notas.md", "---\nid: T-101\n---\nx")
        self.running("review", 2)
        target = self.home / "target"
        target.mkdir()
        git = ["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["init", "-q", "-b", "main"], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "feat(T-001): alta de alumnos"], check=True)
        w(self.vault / "03_Arquitectura_y_Codigo" / "BITACORA.md", "# bitacora\n")
        registry = root / "projects.json"
        registry.write_text(json.dumps({"p": str(self.home)}), encoding="utf-8")
        self.client = TestClient(create_app(ROOT / "engine", registry, token=TOKEN), base_url="http://127.0.0.1:5680")

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def running(self, stage="build", round_=1):
        self.write(self.state, json.dumps({"id": "T-003", "status": "en curso", "nextStage": stage, "round": round_}))

    def idle(self):
        self.state.unlink(missing_ok=True)

    def files(self, kind):
        folder = self.tasks / kind
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def file(self, kind, task):
        return next(self.tasks / kind / name for name in self.files(kind) if name.startswith(task))

    def get(self, url):
        response = self.client.get(url, headers={"x-factory-token": TOKEN})
        assert response.status_code == 200, (url, response.text)
        return response.json()

    def post(self, url, body, token=TOKEN):
        headers = {"x-factory-token": token} if token else {}
        return self.client.post(url, json=body, headers=headers)

    def plan(self, url, body):
        planned = self.post("/api/plan", {**body, "op": url.rsplit("/", 1)[1]})
        assert planned.status_code == 200, planned.text
        return self.post(url, {**body, "planHash": planned.json()["planHash"]})

    def task(self, task):
        return next(t for t in self.get("/api/objetos?project=p")["tareas"] if t["id"] == task)

    def handoff(self, fase=""):
        return self.get("/api/design?project=p" + (f"&fase={fase}" if fase else ""))["handoff"]


@pytest.fixture(scope="module")
def s(tmp_path_factory):
    scenario = Scenario(tmp_path_factory.mktemp("objetos"))
    with scenario.client:
        yield scenario


def test_discard_moves_pending_task_out_of_queue_traceability_and_handoff(s):
    s.idle()
    r = s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-002"], "motivo": "ya no la quiero", "confirmar": True})
    assert r.status_code == 200, r.text
    assert [[x["id"], x["desde"]] for x in r.json()["descartadas"]] == [["T-002", "pending"]]
    assert not any(f.startswith("T-002") for f in s.files("pending"))
    text = s.file("discarded", "T-002").read_text(encoding="utf-8")
    assert re.search(r"(?m)^estado: descartada$", text) and re.search(r'(?m)^motivo: "ya no la quiero"$', text)
    assert re.search(r"(?m)^descartada: \d{4}-\d{2}-\d{2}$", text)
    objects = s.get("/api/objetos?project=p")
    task = next(t for t in objects["tareas"] if t["id"] == "T-002")
    assert task["etapa"] == "Descartada" and task["motivo"] == "ya no la quiero"
    assert next(x for x in objects["specs"] if x["id"] == "SPEC-001")["tareas"]["total"] == 3
    assert not any(h["id"] == "T-002" for h in s.handoff())


def test_discard_unsent_tec_task_leaves_stub_and_restore_removes_it(s):
    assert any(h["id"] == "T-102" for h in s.handoff("todas"))
    r = s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-102"], "motivo": "manual", "confirmar": True})
    assert [x["desde"] for x in r.json()["descartadas"]] == ["TEC"]
    assert re.search(r"(?m)^stub: true$", s.file("discarded", "T-102").read_text(encoding="utf-8"))
    assert not any(h["id"] == "T-102" for h in s.handoff())
    assert s.task("T-102")["etapa"] == "Descartada"
    b = s.post("/api/tareas/restaurar", {"project": "p", "ids": ["T-102"]})
    assert [x["a"] for x in b.json()["restauradas"]] == ["TEC"]
    assert not any(f.startswith("T-102") for f in s.files("discarded"))
    assert any(h["id"] == "T-102" for h in s.handoff("todas"))


def test_restore_returns_discarded_pending_task_to_queue(s):
    b = s.post("/api/tareas/restaurar", {"project": "p", "ids": ["T-002"]})
    assert [x["a"] for x in b.json()["restauradas"]] == ["pending"]
    text = s.file("pending", "T-002").read_text(encoding="utf-8")
    assert re.search(r"(?m)^estado: pendiente$", text) and not re.search("descartada|motivo", text)
    assert s.task("T-002")["etapa"] == "En cola"


def test_discard_refuses_done_running_missing_or_already_discarded_tasks(s):
    s.running()
    r = s.plan("/api/tareas/descartar", {"project": "p", "ids": ["T-001", "T-003", "T-999"],
                                         "motivo": "prueba de protecciones", "confirmar": True})
    assert r.json()["descartadas"] == []
    why = {x["id"]: x["motivo"] for x in r.json()["omitidas"]}
    assert "hecha" in why["T-001"] and "ejecutando" in why["T-003"] and "no está" in why["T-999"]
    s.idle()
    assert s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-002"]}, token="").status_code == 403
    assert s.post("/api/tareas/descartar", {"project": "p", "ids": ["../x", "abc"]}).status_code == 400
    s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-004"], "motivo": "fuera de alcance", "confirmar": True})
    again = s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-004"], "motivo": "fuera de alcance",
                                             "confirmar": True})
    assert "ya estaba descartada" in again.json()["omitidas"][0]["motivo"]
    restore = s.post("/api/tareas/restaurar", {"project": "p", "ids": ["T-001"]})
    assert restore.json()["omitidas"][0]["motivo"] == "no está descartada"


def test_restore_all_returns_queue_tasks_and_offers_tec_tasks_again(s):
    d = s.plan("/api/tareas/descartar", {"project": "p", "ids": ["T-002", "T-102"], "motivo": "prueba", "confirmar": True})
    assert len(d.json()["descartadas"]) == 2
    discarded = sorted(t["id"] for t in s.get("/api/objetos?project=p")["tareas"] if t.get("descartada"))
    assert "T-002" in discarded and "T-102" in discarded
    r = s.plan("/api/tareas/restaurar", {"project": "p", "ids": discarded})
    assert r.json()["omitidas"] == []
    assert not [t for t in s.get("/api/objetos?project=p")["tareas"] if t.get("descartada")]
    assert any(h["id"] == "T-102" for h in s.handoff())
    assert s.task("T-002")["etapa"] == "En cola"


def test_return_to_backlog_archives_the_queue_file_and_offers_it_again(s):
    s.idle()
    s.write(s.tasks / "pending" / "T-201-extra.md", "---\nid: T-201\n---\nsin TEC")
    assert s.task("T-002")["etapa"] == "En cola"
    r = s.plan("/api/tareas/devolver", {"project": "p", "ids": ["T-002", "T-201", "T-001", "T-999"]})
    assert [x["id"] for x in r.json()["devueltas"]] == ["T-002"]
    why = {x["id"]: x["motivo"] for x in r.json()["omitidas"]}
    assert "no viene del TEC" in why["T-201"]
    assert "no está en la cola" in why["T-001"] and "no está en la cola" in why["T-999"]
    assert not any(f.startswith("T-002") for f in s.files("pending"))
    assert any(re.match(r"\d{4}-\d{2}-\d{2}-T-002", p.name) for p in (s.vault / "archivo").iterdir())
    assert s.task("T-002")["etapa"] == "Sin enviar"
    assert any(h["id"] == "T-002" for h in s.handoff())
    s.running()
    assert "ejecutando" in s.post("/api/tareas/devolver", {"project": "p", "ids": ["T-003"]}).json()["omitidas"][0]["motivo"]
    assert s.post("/api/tareas/devolver", {"project": "p", "ids": ["T-101"]}, token="").status_code == 403


def test_pause_and_resume_queue_task_marks_it_and_changes_stage(s):
    s.idle()
    assert s.task("T-003")["etapa"] == "En cola"
    a = s.plan("/api/tareas/pausar", {"project": "p", "ids": ["T-003", "T-999", "T-001"], "motivo": "espero a Supabase"})
    assert [x["id"] for x in a.json()["enEspera"]] == ["T-003"]
    why = {x["id"]: x["motivo"] for x in a.json()["omitidas"]}
    assert "ni en el TEC" in why["T-999"] and "hecha, bloqueada o descartada" in why["T-001"]
    text = s.file("pending", "T-003").read_text(encoding="utf-8")
    assert re.search(r"(?m)^en_espera: true$", text) and re.search(r'(?m)^en_espera_motivo: "espero a Supabase"$', text)
    t = s.task("T-003")
    assert (t["etapa"], t["enEspera"], t["motivoEspera"]) == ("En espera", True, "espero a Supabase")
    assert len([f for f in s.get("/api/status?project=p")["enEspera"] if f.startswith("T-003")]) == 1
    assert "ya estaba en espera" in s.post("/api/tareas/pausar", {"project": "p", "ids": ["T-003"]}).json()["omitidas"][0]["motivo"]
    b = s.post("/api/tareas/reanudar", {"project": "p", "ids": ["T-003"]})
    assert [x["id"] for x in b.json()["reanudadas"]] == ["T-003"]
    assert "en_espera" not in s.file("pending", "T-003").read_text(encoding="utf-8")
    assert s.task("T-003")["etapa"] == "En cola"
    assert "no estaba en espera" in s.post("/api/tareas/reanudar", {"project": "p", "ids": ["T-003"]}).json()["omitidas"][0]["motivo"]
    assert s.post("/api/tareas/pausar", {"project": "p", "ids": ["T-003"]}, token="").status_code == 403


def test_unsent_tasks_can_wait_and_sending_them_resumes(s):
    assert any(h["id"] == "T-102" and not h.get("enEspera") for h in s.handoff())
    a = s.plan("/api/tareas/pausar", {"project": "p", "ids": ["T-102", "T-777"], "motivo": "aún no"})
    assert [x["id"] for x in a.json()["enEspera"]] == ["T-102"]
    assert "ni en el TEC" in a.json()["omitidas"][0]["motivo"]
    assert re.search(r"(?m)^stub: true$", s.file("waiting", "T-102").read_text(encoding="utf-8"))
    assert not any(f.startswith("T-102") for f in s.files("pending"))
    t = s.task("T-102")
    assert (t["etapa"], t["sinEnviar"], t["motivoEspera"]) == ("En espera", True, "aún no")
    h = next(x for x in s.handoff() if x["id"] == "T-102")
    assert h["enEspera"] is True and h["motivoEspera"] == "aún no"
    assert "ya estaba en espera" in s.post("/api/tareas/pausar", {"project": "p", "ids": ["T-102"]}).json()["omitidas"][0]["motivo"]
    r = s.post("/api/tareas/reanudar", {"project": "p", "ids": ["T-102"]})
    assert [x["id"] for x in r.json()["reanudadas"]] == ["T-102"]
    assert s.task("T-102")["etapa"] == "Sin enviar"
    s.post("/api/tareas/pausar", {"project": "p", "ids": ["T-102"]})
    sent = s.post("/api/design/handoff", {"project": "p", "ids": ["T-102"], "altos": []})
    assert sent.status_code == 201, sent.text
    assert not any(f.startswith("T-102") for f in s.files("waiting"))
    assert s.task("T-102")["etapa"] == "En cola"


def test_discarding_waiting_unsent_task_removes_its_waiting_mark(s):
    with open(s.tec, "a", encoding="utf-8") as handle:
        handle.write("| T-106 | Extra | backend | 1 | — | SPEC-001/FR-001 | W | ok |\n")
    paused = s.post("/api/tareas/pausar", {"project": "p", "ids": ["T-106"], "motivo": "x"})
    assert len(paused.json().get("enEspera") or []) == 1, paused.text
    assert any(f.startswith("T-106") for f in s.files("waiting"))
    d = s.post("/api/tareas/descartar", {"project": "p", "ids": ["T-106"], "motivo": "no", "confirmar": True})
    assert [x["id"] for x in d.json()["descartadas"]] == ["T-106"]
    assert not any(f.startswith("T-106") for f in s.files("waiting"))
    assert s.task("T-106")["etapa"] == "Descartada"


def test_manual_environment_tasks_are_flagged_and_keep_their_environment_when_sent(s):
    with open(s.tec, "a", encoding="utf-8") as handle:
        handle.write("| T-107 | Atajo de iOS | infra | 2 | — | SPEC-001/FR-001 | 🍎 | ok |\n")
    handoff = s.handoff()
    item = next(x for x in handoff if x["id"] == "T-107")
    assert item["manual"] is True and item["entorno"] == "🍎"
    assert next((x for x in handoff if x["id"] == "T-105"), {}).get("manual", False) is False
    t = s.task("T-107")
    assert t["manual"] is True and t["etapa"] == "Sin enviar"
    s.post("/api/design/handoff", {"project": "p", "ids": ["T-107"], "altos": []})
    assert re.search(r"(?m)^entorno: 🍎$", s.file("pending", "T-107").read_text(encoding="utf-8"))


def test_manual_closure_moves_tasks_to_done_and_counts_them_in_their_spec(s):
    with open(s.tec, "a", encoding="utf-8") as handle:
        handle.write("| T-108 | Hecha a mano sin enviar | backend | 1 | — | SPEC-001/FR-001 | 🪟 | ok |\n"
                     "| T-109 | Hecha a mano en cola | backend | 1 | — | SPEC-001/FR-001 | 🪟 | ok |\n")
    s.write(s.tasks / "pending" / "T-109-hecha-a-mano-en-cola.md",
            '---\nid: T-109\nestado: pendiente\nen_espera: true\nen_espera_motivo: "x"\n---\ncuerpo')
    s.idle()
    before = next(x for x in s.get("/api/objetos?project=p")["specs"] if x["id"] == "SPEC-001")["tareas"]["hechas"]
    r = s.plan("/api/tareas/cerrar", {"project": "p", "ids": ["T-108", "T-109", "T-001", "T-999"],
                                      "motivo": "hecha en el commit 0776259"})
    assert [x["id"] for x in r.json()["cerradas"]] == ["T-108", "T-109"]
    why = {x["id"]: x["motivo"] for x in r.json()["omitidas"]}
    assert "ya estaba hecha" in why["T-001"] and "ni en la cola" in why["T-999"]
    text = s.file("done", "T-109").read_text(encoding="utf-8")
    assert re.search(r"(?m)^estado: hecha$", text) and re.search(r"(?m)^cierre: manual$", text)
    assert re.search(r'(?m)^nota: "hecha en el commit 0776259"$', text)
    assert "en_espera" not in text and "estado: pendiente" not in text
    assert not any(f.startswith("T-109") for f in s.files("pending"))
    assert re.search(r"(?m)^stub: true$", s.file("done", "T-108").read_text(encoding="utf-8"))
    objects = s.get("/api/objetos?project=p")
    stages = {t["id"]: t["etapa"] for t in objects["tareas"]}
    assert stages["T-108"] == "Hecha" and stages["T-109"] == "Hecha"
    assert next(x for x in objects["specs"] if x["id"] == "SPEC-001")["tareas"]["hechas"] == before + 2
    assert not any(h["id"] in ("T-108", "T-109") for h in s.handoff())
    s.running()
    assert "ejecutando" in s.post("/api/tareas/cerrar", {"project": "p", "ids": ["T-003"]}).json()["omitidas"][0]["motivo"]
    assert s.post("/api/tareas/cerrar", {"project": "p", "ids": ["T-004"]}, token="").status_code == 403
    s.idle()
