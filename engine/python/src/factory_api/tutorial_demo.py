import json
import logging
import os
import re
import shutil
import subprocess
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import Field

from factory_core.models import CoreModel
from factory_core.mutations import MARKER, ensure_no_mutation
from factory_core.storage import atomic_write, exclusive_write, file_lock, read_json, write_json
from .markdown import MarkdownError, linked, local_factory
from .object_routes import read_state
from . import project_creation as creation
from .tutorial_fixtures import VAULT, SPEC1, SPEC2, LIST0, LIST1, LIST2, TEST0, TEST1, TEST2

router = APIRouter()
logger = logging.getLogger(__name__)
DEMO = "demo"
MOTOR = ["tomar", "build", "review", "build2", "review2", "gate", "cierre"]
FLAG = ".factory/tutorial-demo.json"
PENDING = ".factory/tutorial-step.pending.json"
TASKS = "03_Arquitectura_y_Codigo/tasks/"


class DemoMarker(CoreModel):
    version: int = Field(strict=True, ge=1, le=1)
    creado: str
    motor: int = Field(strict=True, ge=0, le=7)
    home: str
    engine: str


class Retirement(CoreModel):
    transaction: str = Field(pattern=r"^[a-f0-9]{32}$")
    home: str
    backup: str
    registry: dict[str, str]
    pending: bool


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def flag(home, engine, *, owner_home=None):
    path = home / FLAG
    if not path.exists() and not linked(path):
        return None
    if any(linked(item) for item in (home, home / ".factory", path)):
        raise MarkdownError(409, "El demo y su marca no pueden ser enlaces")
    try:
        if path.stat().st_size > 4096:
            raise ValueError("Marca excesiva")
        marker = DemoMarker.model_validate(read_json(path))
    except (OSError, ValueError):
        raise MarkdownError(409, "Marca de demo no valida; conserva el proyecto sin modificar") from None
    if marker.home != str(owner_home or home) or marker.engine != str(engine):
        raise MarkdownError(409, "El demo no pertenece a este motor/ruta; se conserva")
    return marker


def reject_real_execution(home):
    if (home / FLAG).exists() or linked(home / FLAG):
        raise MarkdownError(403, "El demo del tutorial solo admite simulacion; no se llama a proveedores")


def no_links(home):
    if linked(home):
        raise MarkdownError(409, "El demo no puede ser un enlace")
    count = 0
    pending = [home]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            count += 1
            if count > 20000:
                raise MarkdownError(409, "Demo demasiado grande; se conserva sin recorrerlo sin limite")
            if linked(path):
                raise MarkdownError(409, "El demo contiene enlaces; se conserva sin retirarlo ni simular")
            if path.is_dir():
                pending.append(path)


def git(home, *args):
    return creation.git("-c", "user.name=factory", "-c", "user.email=factory@local",
                        "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                        *args, cwd=home, timeout=30)


def put(home, relative, text):
    path = creation.safe_path(home, relative)
    atomic_write(path, text.encode("utf-8"))


def seed(home, opts, engine):
    creation.prepare_home(home, opts, engine)
    marker = DemoMarker(version=1, creado=now(), motor=0, home=str(home), engine=str(engine))
    write_json(home / FLAG, marker.model_dump())
    for relative, text in VAULT.items():
        put(home / "vault", relative, text)
    target = home / "target"
    put(target, "package.json", json.dumps(dict(name="lista-de-compras-demo", private=True, type="module",
                                              scripts=dict(test="node --test"))) + "\n")
    put(target, "src/lista.js", LIST0)
    put(target, "test/lista.test.js", TEST0)
    for directory, message in ((home / "vault", "Boveda del demo del tutorial"), (target, "Repo inicial del demo")):
        git(directory, "add", "--all")
        git(directory, "commit", "--quiet", "-m", message)
    proposed = VAULT["wiki/temas/cantidades.md"].replace(
        "Una cantidad es un número entero.", "Una cantidad es un número entero mayor que cero; las negativas se rechazan.")
    messages = [
        dict(rol="usuario", texto="Que dice la boveda sobre las cantidades? Propone como dejarlo claro en la wiki.", ts=now()),
        dict(rol="asistente", texto="Borrador simulado; no aplicado.\n<<<CAMBIO wiki/temas/cantidades.md>>>\n"
             + proposed + "<<<FIN>>>", ts=now()),
    ]
    put(home, ".factory/chat/tutorialdemo.jsonl", "\n".join(json.dumps(item, ensure_ascii=False) for item in messages) + "\n")


class TutorialDemo:
    def __init__(self, engine, registry, root):
        self.requested_root = root.absolute()
        self.engine, self.registry, self.root = engine, registry, root.resolve()
        self.lock = threading.Lock()
        self.busy = ""

    @property
    def home(self):
        return self.root / DEMO

    def ensure_root(self):
        if linked(self.requested_root) or self.requested_root.resolve() != self.root:
            raise MarkdownError(409, "La raiz del tutorial no puede ser un enlace ni cambiar de destino")

    @contextmanager
    def exclusive(self, label):
        if not self.lock.acquire(blocking=False):
            raise MarkdownError(409, "El demo esta ocupado; espera a que termine")
        self.busy = label
        try:
            yield
        finally:
            self.busy = ""
            self.lock.release()

    def info(self):
        self.ensure_root()
        home = self.registry.entries().get(DEMO)
        if home == str(self.home) and not self.home.exists():
            raise MarkdownError(409, "Demo registrado ausente; conserva el registro y reintenta la retirada pendiente")
        marker = flag(self.home, self.engine) if home == str(self.home) else None
        return dict(existe=marker is not None, motor=marker.motor if marker else 0, etapas=MOTOR, ocupado=self.busy)

    def retire(self):
        self.ensure_root()
        control = local_factory(self.engine)
        journal, marker = control / "tutorial-retire.json", self.engine / MARKER
        for path in (journal, marker, control / "global-run.lock", control / "projects.lock"):
            if linked(path):
                raise MarkdownError(409, "Los controles del tutorial no pueden ser enlaces")
        with file_lock(control / "global-run.lock"), file_lock(control / "projects.lock"):
            record = None
            if journal.exists():
                try:
                    if journal.stat().st_size > 20_000_000:
                        raise ValueError("Journal excesivo")
                    record = Retirement.model_validate(read_json(journal)).model_dump()
                except ValueError:
                    raise MarkdownError(409, "Journal de retirada no valido; se conserva") from None
                if (record["home"] != str(self.home) or Path(record["backup"]).parent != self.root
                        or not re.fullmatch(r"demo\.retirado-[a-f0-9]{32}", Path(record["backup"]).name)):
                    raise MarkdownError(409, "Journal de retirada ajeno; conserva marcas y carpetas")
            if record and not record["pending"] and marker.exists():
                creation.clear_marker(marker, record)
            if record and record.get("pending") is True:
                if (record.get("home") != str(self.home) or not marker.exists()
                        or read_json(marker) != dict(transaction=record.get("transaction"), home=str(self.home))
                        or not isinstance(record.get("backup"), str)
                        or not Path(record["backup"]).is_relative_to(self.root)
                        or Path(record["backup"]).parent != self.root):
                    raise MarkdownError(409, "Retirada interrumpida incompatible; conserva journal y carpetas")
            else:
                ensure_no_mutation(self.engine)
                entries = self.registry.entries()
                if not self.home.exists():
                    if DEMO in entries:
                        raise MarkdownError(409, "El demo registrado no esta en su carpeta; se conserva el registro")
                    return dict(borrado=False, respaldo="")
                if entries.get(DEMO) != str(self.home) or flag(self.home, self.engine) is None:
                    raise MarkdownError(409, "El demo no lo creo este tutorial; se conserva sin mover ni borrar")
                no_links(self.home)
                backup = self.root / ("demo.retirado-" + uuid.uuid4().hex)
                record = dict(transaction=uuid.uuid4().hex, home=str(self.home), backup=str(backup),
                              registry=entries, pending=True)
                write_json(journal, record)
                exclusive_write(marker, json.dumps(dict(transaction=record["transaction"], home=str(self.home))).encode())
            backup = Path(record["backup"])
            if self.home.exists():
                if backup.exists() or flag(self.home, self.engine) is None:
                    raise MarkdownError(409, "Conflicto durante la retirada; se conservan ambas carpetas")
                no_links(self.home)
                self.home.rename(backup)
            elif not backup.is_dir() or linked(backup):
                raise MarkdownError(409, "Falta el respaldo de retirada; conserva el journal")
            if flag(backup, self.engine, owner_home=self.home) is None:
                raise MarkdownError(409, "El respaldo no pertenece al demo; conserva journal y carpetas")
            expected = {name: home for name, home in record["registry"].items() if name != DEMO}
            current = self.registry.entries()
            if current not in (record["registry"], expected):
                raise MarkdownError(409, "El registro cambio durante la retirada; no se sobrescribe")
            if current != expected:
                write_json(self.registry.path, expected, backup=True)
            record["pending"] = False
            write_json(journal, record)
            creation.clear_marker(marker, record)
            return dict(borrado=True, respaldo=str(backup))

    def create(self):
        with self.exclusive("generando"):
            self.ensure_root()
            backup = ""
            if self.home.exists() or DEMO in self.registry.entries():
                backup = self.retire()["respaldo"]
            result = creation.create(creation.options(dict(name=DEMO, testCmd="node --test")),
                                     self.engine, self.registry, self.root, prepare=seed)
            if not isinstance(result, dict):
                raise MarkdownError(409, "No se pudo comprobar el alta del demo")
            return dict(proyecto=DEMO, dir=result["dir"], respaldo=backup)

    def simulate(self, stage):
        if stage != "todo":
            return self._simulate(stage)
        result = self._simulate("siguiente")
        while not result["fin"]:
            result = self._simulate("siguiente")
        return dict(result, etapa="todo", mensaje="Simuladas todas las etapas hasta el cierre de T-001.")

    def _simulate(self, stage):
        with self.exclusive("simulando el motor"):
            self.ensure_root()
            if stage not in ("siguiente", "pausa", "reanudar"):
                raise MarkdownError(400, "Etapa de simulacion desconocida")
            if self.registry.entries().get(DEMO) != str(self.home) or flag(self.home, self.engine) is None:
                raise MarkdownError(403, "La simulacion solo funciona en el demo de este tutorial")
            no_links(self.home)
            global_lock = local_factory(self.engine) / "global-run.lock"
            state_lock = local_factory(self.home) / "state.lock"
            markdown_lock = local_factory(self.home) / "markdown.lock"
            with file_lock(global_lock), file_lock(state_lock), file_lock(markdown_lock):
                ensure_no_mutation(self.engine)
                marker = flag(self.home, self.engine)
                pending, state_path = self.home / PENDING, self.home / ".factory/state.json"
                if pending.exists():
                    raise MarkdownError(409, "Etapa de demo interrumpida; regenera conservando su respaldo")
                state = read_state(self.home)
                if stage == "pausa":
                    if state is not None:
                        raise MarkdownError(409, "Termina antes la simulacion de T-001")
                    task = self.task("pending", "T-002")
                    write_json(state_path, dict(task=str(task), id="T-002", declaredRisk="bajo", round=0,
                                               nextStage="build", status="pausada", pauseReason="cuota",
                                               pauseDetail="Limite de proveedor (simulado)", spec=SPEC2, specSource="diseño"))
                    return dict(etapa=stage, mensaje="Pausa por cuota simulada: no hubo ninguna llamada ni gasto.")
                if stage == "reanudar":
                    if not isinstance(state, dict) or state.get("status") != "pausada" or state.get("id") != "T-002":
                        raise MarkdownError(409, "No hay pausa simulada que reanudar")
                    resumed = {key: value for key, value in state.items() if key not in ("pauseReason", "pauseDetail")}
                    write_json(state_path, resumed | dict(status="en curso", resumed=True))
                    return dict(etapa=stage, mensaje="T-002 reanudada: sigue en la fase «build» donde se pausó. "
                                "En un proyecto real comprobarías la cuota y relanzarías run.ps1.")
                if marker.motor >= len(MOTOR):
                    raise MarkdownError(409, "T-001 ya esta cerrada")
                if marker.motor and (not isinstance(state, dict) or state.get("id") != "T-001"):
                    raise MarkdownError(409, "Estado del demo incompatible; regenera conservando respaldo")
                name = MOTOR[marker.motor]
                if name == "tomar":
                    if state is not None and not (isinstance(state, dict) and state.get("id") == "T-002"
                                                  and state.get("status") == "en curso"):
                        raise MarkdownError(409, "Resuelve primero la pausa del demo antes de tomar T-001")
                    task = self.task("pending", "T-001")
                    if not re.search(r"\*\*Estado\*\*:\s*(Aprobada|Implementada)",
                                     (self.home / "vault" / SPEC1).read_text(encoding="utf-8")):
                        raise MarkdownError(409, "Aprueba SPEC-001 antes de simular T-001")
                exclusive_write(pending, json.dumps(dict(etapa=name, motor=marker.motor, creado=now())).encode())
                try:
                    message = self.step(name, state, state_path)
                    marker.motor += 1
                    write_json(self.home / FLAG, marker.model_dump())
                    pending.unlink()
                except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                    logger.error("Etapa demo %s interrumpida (%s, winerror=%s, fichero=%s); conserva marca y respaldo",
                                 name, type(error).__name__, getattr(error, "winerror", None),
                                 Path(error.filename).name if getattr(error, "filename", None) else "")
                    raise MarkdownError(409, "Simulacion interrumpida; se conserva la etapa. Regenera para continuar.") from None
                return dict(etapa=name, mensaje=message, fin=marker.motor == len(MOTOR))

    def task(self, bucket, identifier):
        folder = creation.safe_path(self.home / "vault", TASKS + bucket)
        found = [path for path in folder.glob(identifier + "-*.md") if path.is_file()]
        if len(found) != 1:
            raise MarkdownError(409, f"{identifier} no esta en una cola unica: envia desde Diseno a Desarrollo")
        return found[0]

    def log(self, role, content):
        stamp = datetime.now()
        for offset in range(60):
            name = (stamp + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S") + "-" + role + ".log"
            path = creation.safe_path(self.home, ".factory/logs/" + name)
            if not path.exists():
                exclusive_write(path, ("[modelo: simulado; demo del tutorial, sin IA]\n" + content + "\n").encode())
                return
        raise MarkdownError(409, "No hay nombre libre para el log simulado; se conservan los anteriores")

    def step(self, name, state, state_path):
        target = self.home / "target"
        if name == "tomar":
            state = dict(task=str(self.task("pending", "T-001")), id="T-001", declaredRisk="bajo", round=0,
                         nextStage="build", status="en curso", spec=SPEC1, specSource="diseño")
            message = "El motor toma T-001 con SPEC-001 aprobada; se salta spec_writer (simulado)."
        elif name in ("build", "build2"):
            if name == "build":
                git(target, "checkout", "--quiet", "-b", "factory/T-001")
            put(target, "src/lista.js", LIST1 if name == "build" else LIST2)
            put(target, "test/lista.test.js", TEST1 if name == "build" else TEST2)
            git(target, "add", "--all")
            git(target, "commit", "--quiet", "-m", "T-001: " + name + " simulado")
            self.log("builder", "FICHEROS: src/lista.js, test/lista.test.js\nRESULTADO: LISTO")
            state = state | dict(nextStage="review")
            message = "Builder simulado: codigo y tests locales; no se invoco a IA."
        elif name in ("review", "review2"):
            accepted = name == "review2"
            self.log("reviewer", ("FR-001/FR-002 cumplen; FR-003 requiere validar cantidades.\nVEREDICTO: FALLOS"
                                  if not accepted else "FR-001/FR-002/FR-003 cumplen (simulado).\nVEREDICTO: OK") +
                     "\nRIESGO: bajo")
            state = state | (dict(nextStage="gate") if accepted else dict(nextStage="build", round=1))
            message = "Reviewer simulado: " + ("OK." if accepted else "fallo FR-003; vuelta al builder.")
        elif name == "gate":
            node = shutil.which("node")
            if not node:
                raise MarkdownError(409, "Falta Node para ejecutar los tests locales del demo")
            env = {key: value for key, value in os.environ.items() if key not in ("NODE_OPTIONS", "NODE_TEST_CONTEXT")}
            output = creation.command([node, "--test", "--test-reporter=spec"], cwd=target, timeout=60, env=env)
            put(self.home, ".factory/logs/T-001-tests.log", "$ node --test\n" + output + "\n")
            state = state | dict(nextStage="finish")
            message = "Tests reales del codigo de ejemplo en verde (node --test); sin IA."
        else:
            git(target, "checkout", "--quiet", "main")
            git(target, "merge", "--quiet", "--no-ff", "factory/T-001", "-m", "Fusion local simulada T-001")
            git(target, "branch", "--quiet", "-d", "factory/T-001")
            task = self.task("pending", "T-001")
            destination = self.home / "vault" / TASKS / "done" / task.name
            original = task.read_text(encoding="utf-8")
            exclusive_write(destination, re.sub(r"(?m)^estado:.*$", "estado: hecha", original).encode("utf-8"))
            task.unlink()
            bit = self.home / "vault/03_Arquitectura_y_Codigo/BITACORA.md"
            atomic_write(bit, bit.read_bytes() + ("\n- " + now() + " · T-001 cerrada: simulacion local; tests reales, sin IA.\n").encode())
            state_path.unlink()
            return "Fusion local de ejemplo: T-001 hecha. No se publica nada en remoto."
        write_json(state_path, state)
        return message


def service(request):
    return request.app.state.tutorial


def reported(operation):
    try:
        return operation()
    except (OSError, creation.ProjectCreationError, subprocess.TimeoutExpired) as error:
        logger.error("Tutorial interrumpido (%s); conserva journal y carpetas", type(error).__name__)
        raise MarkdownError(409, "Tutorial interrumpido; conserva carpetas, journals y marcas. "
                            "Repite la retirada pendiente o regenera solo el demo propio.") from None


@router.get("/api/tutorial/demo")
def info(request: Request):
    return service(request).info()


@router.post("/api/tutorial/demo", status_code=201)
def create(request: Request, body: dict):
    if body:
        raise MarkdownError(400, "La creacion del demo no acepta parametros")
    return reported(service(request).create)


@router.post("/api/tutorial/demo/borrar")
def retire(request: Request, body: dict):
    if body:
        raise MarkdownError(400, "La retirada del demo no acepta parametros")
    instance = service(request)
    with instance.exclusive("retirando"):
        return reported(instance.retire)


@router.post("/api/tutorial/simular")
def simulate(request: Request, body: dict):
    if set(body) - {"project", "etapa"} or body.get("project", DEMO) != DEMO:
        raise MarkdownError(403, "La simulacion no acepta otro proyecto")
    return reported(lambda: service(request).simulate(body.get("etapa")))
