import hashlib
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from factory_core.mutations import FileEdit, MutationError, MutationTransaction, ensure_no_mutation
from .document_index import DocumentIndex
from .document_views import truncate
from .markdown import MarkdownError, MarkdownStore
from .object_routes import read_state
from .records import ProjectSource, TASK_DIRECTORY, tec_records

router = APIRouter()
logger = logging.getLogger(__name__)
RESULTS = dict(descartar="descartadas", restaurar="restauradas", devolver="devueltas",
               pausar="enEspera", reanudar="reanudadas", cerrar="cerradas", handoff="creadas")


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def one_line(value, limit=120) -> str:
    if value is not None and not isinstance(value, str):
        raise MarkdownError(400, "El texto de la accion debe ser una cadena")
    return truncate(re.sub(r"[\r\n]+", " ", value or "").strip(), limit)


def yaml_string(value) -> str:
    return '"' + one_line(value).replace("\\", "\\\\").replace('"', "'") + '"'


def task_owner(config, alias: str) -> str:
    if config.SharedVault and not config.ProjectName:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    owner = config.ProjectName or alias
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", owner):
        raise MarkdownError(409, "ProjectName debe usar letras ASCII, numeros, guiones o guiones bajos")
    return owner


def slug(value) -> str:
    value = unicodedata.normalize("NFD", value)
    value = re.sub(r"[\u0300-\u036f]", "", value).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:40] or "sin-titulo"


def identifiers(body: dict, op: str) -> list[str]:
    values = body.get("ids")
    if not isinstance(values, list):
        raise MarkdownError(400, "Indica al menos una tarea (T-nnn)")
    valid = [value for value in values if isinstance(value, str)
             and len(value) <= 100 and re.fullmatch(r"T-[0-9]+", value)]
    if len(valid) != len(values):
        logger.warning("Se ignoraron identificadores no validos en una accion de tareas")
    valid = valid[:200] if op == "handoff" else list(dict.fromkeys(valid))[:300]
    if not valid:
        raise MarkdownError(400, "Indica al menos una tarea (T-nnn)")
    return valid


class TaskPlan:
    def __init__(self, store: MarkdownStore, source: ProjectSource, tec: list[dict], active: str, *,
                 owner: str, shared: bool):
        self.store, self.source, self.tec, self.active, self.owner = store, source, tec, active, owner
        self.shared = shared
        self.originals, self.changed = {}, {}

    def read(self, relative: str) -> str | None:
        if relative in self.changed:
            return self.changed[relative]
        if relative not in self.originals:
            path, _ = self.store.path(relative)
            self.originals[relative] = self.store.read(relative)["markdown"] if path.exists() else None
        return self.originals[relative]

    def write(self, relative: str, text: str | None):
        self.read(relative)
        self.changed[relative] = text

    def existing(self, record) -> str:
        text = self.read(self.path(record))
        if text is None:
            raise MarkdownError(409, "Una nota desaparecio; vuelve a revisar el plan de tareas")
        return text

    def new(self, base: str, text: str) -> str:
        for number in range(1, 100):
            relative = base + (f"-{number}" if number > 1 else "") + ".md"
            if self.read(relative) is None:
                self.write(relative, text)
                return relative
        raise MarkdownError(409, "Demasiados duplicados en el destino de tareas")

    def records(self, identifier, states):
        return [task for state in states for task in self.source.tasks
                if task["id"] == identifier and task["k"] == state]

    @staticmethod
    def path(record):
        return TASK_DIRECTORY + record["k"] + "/" + record["archivo"]

    def remove_waiting(self, identifier):
        for record in self.records(identifier, ("waiting",)):
            self.write(self.path(record), None)

    def transform(self, original: str, change) -> str:
        bom = "\ufeff" if original.startswith("\ufeff") else ""
        newline = "\r\n" if "\r\n" in original else "\n"
        text = original.removeprefix("\ufeff").replace("\r\n", "\n")
        return bom + change(text).replace("\n", newline)

    @staticmethod
    def header(text, fields, identifier, remove=()):
        pattern = r"^---\n([\s\S]*?)\n---"
        match = re.match(pattern, text)
        if match:
            head = match[1]
            for name in remove:
                head = re.sub(r"^" + re.escape(name) + r":.*\n?", "", head, flags=re.M)
            return "---\n" + head.rstrip("\n") + "\n" + fields + "---" + text[match.end():]
        return f"---\nid: {identifier}\n{fields}---\n{text}"

    def build(self, op: str, ids: list[str], reason: str, high: list[str]) -> tuple[dict, list[FileEdit]]:
        successful, skipped = [], []
        today = datetime.now(timezone.utc).date().isoformat()
        queued = {task["id"] for task in self.source.tasks if task["k"] != "waiting"}
        for identifier in ids:
            def skip(message):
                skipped.append(dict(id=identifier, motivo=message))
            if identifier in self.source.excluded_task_ids:
                skip("pertenece a otro proyecto")
                continue
            if identifier == self.active:
                skip("se está ejecutando ahora")
                continue
            rows = self.records(identifier, ("pending", "blocked", "done", "discarded"))
            if len(rows) > 1:
                skip("hay varios ficheros de la tarea; resuelve la ambigüedad antes de modificar")
                continue
            record = rows[0] if rows else None
            scoped_rows = rows + self.records(identifier, ("waiting",))
            if self.shared and any(not row["proyecto"] for row in scoped_rows):
                skip("tarea sin proyecto; asigna propietario antes de modificar")
                continue
            task = next((task for task in self.tec if task["id"] == identifier), None)
            if op == "handoff":
                if not task:
                    skip("no está en el TEC")
                    continue
                if identifier in queued:
                    skip("ya está en la cola")
                    continue
                optional = (f"entorno: {one_line(task['entorno'], 20)}\n" if task["entorno"] else "")
                optional += f"proyecto: {self.owner}\n" if self.owner else ""
                optional += f"spec: {task['spec']}\n" if task["spec"] else ""
                optional += "tipo: hotfix\n" if re.search(r"\bhotfix\b", task["labels"], re.I | re.ASCII) else ""
                optional += "prioridad: urgente\n" if re.search(r"\burgente\b", task["labels"], re.I | re.ASCII) else ""
                text = (f"---\nid: {identifier}\ntitulo: {yaml_string(task['titulo'])}\n"
                        f"riesgo: {'alto' if identifier in high else 'bajo'}\n{optional}"
                        f"estado: pendiente\norigen: {yaml_string(task['tec'] + ' · ' + task['fase'])}\n---\n"
                        f"## Qué se pide\n{one_line(task['titulo'], 300)}\n\n"
                        f"(Etiquetas: {one_line(task['labels'], 80) or '—'} · "
                        f"Depende de: {one_line(task['depende'], 80) or '—'} · RF: {one_line(task['rf'], 80) or '—'})\n\n"
                        f"## Criterio de «hecho»\n- [ ] {one_line(task['hecho'], 300) or 'Tests en verde'}\n")
                successful.append("vault/" + self.new(TASK_DIRECTORY + "pending/" + identifier + "-" + slug(task["titulo"]), text))
                self.remove_waiting(identifier)
                queued.add(identifier)
                continue
            if op == "restaurar":
                if not record or record["k"] != "discarded":
                    skip("no está descartada")
                    continue
                original = self.existing(record)
                if record["stub"]:
                    self.write(self.path(record), None)
                    successful.append(dict(id=identifier, a="TEC"))
                    continue
                def restore(text):
                    text = re.sub(r"^estado:.*$", "estado: pendiente", text, flags=re.M)
                    return re.sub(r"^(descartada|motivo):.*\n", "", text, flags=re.M)
                self.new(TASK_DIRECTORY + "pending/" + Path(record["archivo"]).stem,
                         self.transform(original, restore))
                self.write(self.path(record), None)
                successful.append(dict(id=identifier, a="pending"))
                continue
            if op == "devolver":
                if not record or record["k"] != "pending":
                    skip("no está en la cola")
                    continue
                if not task:
                    skip("no viene del TEC (no se podría volver a enviar): usa «Descartar»")
                    continue
                archive = self.new("archivo/" + today + "-" + Path(record["archivo"]).stem,
                                   self.existing(record))
                self.write(self.path(record), None)
                successful.append(dict(id=identifier, archivo="vault/" + archive))
                continue
            if op in ("pausar", "reanudar"):
                pause = op == "pausar"
                if record and record["k"] == "pending":
                    original = self.existing(record)
                    already = bool(re.search(r"^en_espera:\s*(true|si|sí)\b", original, re.M | re.I | re.ASCII))
                    if already == pause:
                        skip("ya estaba en espera" if pause else "no estaba en espera")
                        continue
                    def waiting(text):
                        if not pause:
                            return re.sub(r"^en_espera(_motivo)?:.*\n?", "", text, flags=re.M)
                        return self.header(text, f"en_espera: true\nen_espera_motivo: {yaml_string(reason)}\n",
                                           identifier, ("en_espera", "en_espera_motivo"))
                    self.write(self.path(record), self.transform(original, waiting))
                else:
                    markers = self.records(identifier, ("waiting",))
                    if not pause:
                        if not markers:
                            skip("no estaba en espera")
                            continue
                        self.remove_waiting(identifier)
                    else:
                        if markers:
                            skip("ya estaba en espera")
                            continue
                        if not task or record:
                            skip("ya está hecha, bloqueada o descartada" if task else "no está en la cola ni en el TEC")
                            continue
                        text = (f"---\nid: {identifier}\ntitulo: {yaml_string(task['titulo'])}\n"
                                f"proyecto: {self.owner}\n"
                                f"estado: en espera\nstub: true\nen_espera: true\nen_espera_motivo: {yaml_string(reason)}\n"
                                f"origen: {yaml_string(task['tec'] + ' · ' + task['fase'])}\n---\n"
                                "Tarea del TEC en espera: no se ofrece marcada en «Enviar a Desarrollo». "
                                "Para quitarle la espera, reanúdala desde el panel (o borra este fichero).\n")
                        self.new(TASK_DIRECTORY + "waiting/" + identifier + "-" + slug(task["titulo"]), text)
                successful.append(dict(id=identifier))
                continue
            discard = op == "descartar"
            if record and record["k"] == "done":
                skip("ya está hecha" if discard else "ya estaba hecha")
                continue
            if record and record["k"] == "discarded":
                skip("ya estaba descartada" if discard else "está descartada: restáurala primero")
                continue
            state = "discarded" if discard else "done"
            fields = (f"estado: descartada\ndescartada: {today}\nmotivo: {yaml_string(reason)}\n" if discard
                      else f"estado: hecha\ncierre: manual\ncerrada: {today}\nnota: {yaml_string(reason)}\n")
            if record:
                def close(text):
                    return self.header(text, fields, identifier,
                                       ("estado",) if discard else ("estado", "en_espera", "en_espera_motivo"))
                destination = self.new(TASK_DIRECTORY + state + "/" + Path(record["archivo"]).stem,
                                       self.transform(self.existing(record), close))
                self.write(self.path(record), None)
            else:
                if not task:
                    skip("no está en el TEC ni en la cola")
                    continue
                text = (f"---\nid: {identifier}\ntitulo: {yaml_string(task['titulo'])}\nstub: true\n"
                        f"proyecto: {self.owner}\n"
                        f"origen: {yaml_string(task['tec'] + ' · ' + task['fase'])}\n{fields}---\n"
                        + ("Tarea del TEC descartada: no se envía a la factory. Para volver a ofrecerla, "
                           "restáurala desde el panel (o borra este fichero).\n" if discard
                           else "Tarea del TEC hecha a mano, fuera de la factory.\n"))
                destination = self.new(TASK_DIRECTORY + state + "/" + identifier + "-" + slug(task["titulo"]), text)
                self.remove_waiting(identifier)
            successful.append(dict(id=identifier, desde=record["k"] if record else "TEC",
                                   fichero="vault/" + destination) if discard else dict(id=identifier))
        changes = [FileEdit(path=relative, before=self.originals[relative], after=text)
                   for relative, text in self.changed.items() if self.originals[relative] != text]
        return {RESULTS[op]: successful, "omitidas": skipped}, changes


def perform(request: Request, body: dict, op: str, *, preview: bool):
    if not isinstance(op, str) or op not in RESULTS:
        raise MarkdownError(400, "Accion desconocida")
    if len(json.dumps(body, ensure_ascii=True).encode("ascii")) > 32768:
        raise MarkdownError(413, "Solicitud de tareas demasiado grande")
    ids, reason = identifiers(body, op), one_line(body.get("motivo"), 200)
    if not preview and op == "descartar" and (
        body.get("confirmar") is not True or not reason or not isinstance(body.get("motivo"), str)
        or len(body["motivo"].strip().encode("utf-16-le")) // 2 > 200
    ):
        raise MarkdownError(400, "Confirma expresamente el descarte e indica un motivo de 1-200 caracteres")
    selected = request.app.state.registry.project(body.get("project"))
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    owner = task_owner(selected.config, body["project"])
    if body.get("planHash") is not None and not isinstance(body["planHash"], str):
        raise MarkdownError(400, "El hash del plan debe ser una cadena")
    high = body.get("altos") or []
    if not isinstance(high, list):
        raise MarkdownError(400, "La lista de riesgos altos no es valida")
    high = sorted(value for value in high if isinstance(value, str) and re.fullmatch(r"T-[0-9]+", value))[:200]
    key = digest(dict(home=str(selected.home), op=op, ids=ids, motivo=reason, altos=high,
                      owner=owner, planHash=body.get("planHash")))
    transaction = MutationTransaction(request.app.state.engine, selected.home, selected.vault)
    try:
        with transaction.locked():
            saved = transaction.load()
            if not preview and saved and (saved.op, saved.key) == (op, key) and (
                not saved.complete or transaction.marker.exists()
            ):
                if not transaction.marker.exists():
                    saved = transaction.start(op, key, [], {})
                return transaction.apply(saved)
            ensure_no_mutation(transaction.engine)
            state = read_state(selected.home)
            store = MarkdownStore(selected)
            with DocumentIndex(store) as index:
                index.sync()
                with index.snapshot():
                    source = index.task_source(shared=shared, project=name)
                    documents = {path: index.cached_text(path) for path in index.files()
                                 if re.fullmatch(r"03_Arquitectura_y_Codigo/TEC-[^/]*\.md", path)}
            tec = tec_records(documents)
            plan = TaskPlan(store, source, tec, state["id"] if state else "",
                            owner=owner, shared=shared)
            effects, changes = plan.build(op, ids, reason, high)
            plan_hash = digest(dict(op=op, ids=ids, motivo=reason, altos=high, home=str(selected.home),
                                    owner=name, shared=shared, efectos=effects,
                                    changes=[change.model_dump() for change in changes],
                                    active=state["id"] if state and state["id"] in ids else "",
                                    tec=[task for task in tec if task["id"] in ids]))
            viewed = dict(op=op, ids=ids, motivo=reason, efectos=effects, planHash=plan_hash)
            if preview:
                return viewed
            if (len(ids) > 1 or body.get("planHash")) and body.get("planHash") != plan_hash:
                return JSONResponse(dict(error="Revisa y confirma el plan actual; no se ha aplicado nada",
                                         codigo="PLAN_CAMBIADO", plan=viewed), status_code=409)
            return transaction.apply(transaction.start(op, key, changes, effects))
    except (MutationError, TimeoutError) as error:
        raise MarkdownError(503, str(error)) from None


@router.post("/api/plan")
def preview_tasks(request: Request, body: dict):
    return perform(request, body, body.get("op"), preview=True)


@router.post("/api/tareas/descartar")
@router.post("/api/tareas/restaurar")
@router.post("/api/tareas/devolver")
@router.post("/api/tareas/pausar")
@router.post("/api/tareas/reanudar")
@router.post("/api/tareas/cerrar")
def mutate_tasks(request: Request, body: dict):
    return perform(request, body, request.url.path.rsplit("/", 1)[-1], preview=False)


@router.post("/api/design/handoff", status_code=201)
def handoff_tasks(request: Request, body: dict):
    return perform(request, body, "handoff", preview=False)


@router.get("/api/tareas/recuperacion")
def pending_recovery(request: Request, project: str):
    selected = request.app.state.registry.project(project)
    transaction = MutationTransaction(request.app.state.engine, selected.home, selected.vault)
    try:
        with transaction.locked():
            saved = transaction.load()
            pending = bool(saved and (not saved.complete or transaction.owns_marker(saved)))
            return dict(pendiente=pending, motorBloqueado=transaction.marker.exists(),
                        **(dict(transaction=saved.transaction, op=saved.op, efectos=saved.result) if pending else {}))
    except (MutationError, TimeoutError) as error:
        raise MarkdownError(503, str(error)) from None


@router.post("/api/tareas/recuperar")
def recover_tasks(request: Request, body: dict):
    if body.get("confirmar") is not True or not isinstance(body.get("transaction"), str):
        raise MarkdownError(400, "Confirma la recuperacion e indica la transaccion revisada")
    selected = request.app.state.registry.project(body.get("project"))
    transaction = MutationTransaction(request.app.state.engine, selected.home, selected.vault)
    try:
        with transaction.locked():
            saved = transaction.load()
            if not saved or saved.transaction != body["transaction"]:
                raise MarkdownError(409, "La transaccion cambio; vuelve a consultar la recuperacion")
            if saved.complete and not transaction.marker.exists():
                return saved.result
            if not transaction.marker.exists():
                saved = transaction.start(saved.op, saved.key, [], {})
            return transaction.apply(saved)
    except (MutationError, TimeoutError) as error:
        raise MarkdownError(503, str(error)) from None
