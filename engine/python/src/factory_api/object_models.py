import math
import re

from .document_index import DocumentIndex
from .markdown import MarkdownError
from .records import ProjectSource, unique

TASK_PATH = ["En cola", "Spec", "Build", "Review", "Tests", "Cierre", "Hecha"]
SPEC_PATH = ["Borrador", "Aprobada", "En cola", "En desarrollo", "Implementada"]
STAGES = dict(spec="Spec", build="Build", review="Review", gate="Tests", finish="Cierre", block="Bloqueada")


def objects(source: ProjectSource, trace: dict, usage: dict, state: dict | None) -> dict:
    queue = {task["id"]: task for task in source.tasks if task["k"] not in ("waiting", "discarded")}
    discarded = [task for task in source.tasks if task["k"] == "discarded"]
    waiting = {task["id"]: task["motivoEspera"] for task in source.tasks if task["k"] == "waiting"}
    opened = [(task["id"], task["faseN"]) for task in queue.values()
              if task["k"] != "done" and task["faseN"] is not None]
    opened.extend((task["id"], task["faseN"]) for task in source.tasks
                  if task["k"] == "waiting" and task["faseN"] is not None)
    closed = {task["id"] for task in queue.values() if task["k"] == "done"}
    closed.update(task["id"] for task in discarded)
    costs = {item["task"]: item for item in usage.get("porTarea", [])}
    names = {phase["codigo"]: phase["nombre"] for phase in trace["fases"]}
    specs_by_id = {spec["id"]: spec for spec in trace["specs"]}
    tasks = []
    for task in trace["tareas"]:
        identifier = task["id"]
        record = queue.get(identifier)
        active = state is not None and state["id"] == identifier
        spec = task["refs"][0]["spec"] if task["refs"] else None
        stage = "Sin enviar"
        if task["hecha"]:
            stage = "Hecha"
        elif task["cola"] == "blocked":
            stage = "Bloqueada"
        elif active:
            stage = STAGES.get(state["nextStage"], "Build")
        elif task["cola"] == "pending":
            stage = "En espera" if record and record["espera"] else "En cola"
        elif identifier in waiting:
            stage = "En espera"
        approved = bool(specs_by_id.get(spec, {}).get("aprobada")) if spec else None
        cost = costs.get(identifier, {})
        phase_wait, dependency_wait = "", ""
        if stage == "En cola" and record and not record["urgente"]:
            earlier = [phase for tid, phase in opened if tid != identifier
                       and record["faseN"] is not None and phase < record["faseN"]]
            if earlier:
                phase_wait = f"Espera a que termine la fase F{min(earlier)}"
            pending = [dependency for dependency in record["depende"] if dependency not in closed]
            if pending:
                dependency_wait = "Depende de " + ", ".join(pending)
        environment = task.get("entorno", "")
        tasks.append(dict(
            id=identifier, titulo=task["titulo"], fase=task["fase"],
            faseNombre=names.get(task["fase"]) or task["faseNombre"] or "", origen=task["origen"],
            spec=spec, specs=unique(ref["spec"] for ref in task["refs"]), rf=task["rf"],
            cola=task["cola"], etapa=stage, hecha=bool(task["hecha"]),
            pausada=bool(active and state.get("status") in ("pausada", "interrumpida")),
            vuelta=state.get("round") if active else None,
            espera=f"Espera a que se apruebe {spec}" if stage == "En cola" and spec and not approved else "",
            esperaFase=phase_wait, esperaDepende=dependency_wait, urgente=bool(record and record["urgente"]),
            prioridadUrgente=bool(record and record["prioridadUrgente"]), hotfix=bool(record and record["hotfix"]),
            dependeDe=[item for item in unique(record["depende"] if record and record["depende"]
                                               else re.findall(r"T-[0-9]+", str(task.get("depende") or "")))
                       if item != identifier],
            entorno=environment, manual=bool(re.search(r"🍎|\bmac\b|\bios\b|manual", environment, re.I | re.ASCII)),
            enEspera=stage == "En espera",
            motivoEspera=record["motivoEspera"] if record and record["motivoEspera"] else waiting.get(identifier, ""),
            sinEnviar=task["cola"] == "sin enviar", riesgo=record["riesgo"] if record else None,
            proyecto=record["proyecto"] if record else "", costeUSD=cost.get("costUSD", 0),
            sinCosteUSD=cost.get("sinCosteUSD", 0), llamadas=cost.get("llamadas", 0),
            reintentos=cost.get("reintentos", 0)))
    per_spec = {}
    for task in tasks:
        for sid in task["specs"]:
            per_spec.setdefault(sid, []).append(task)
    specs = []
    for spec in trace["specs"]:
        related = per_spec.get(spec["id"], [])
        stage = "Borrador" if spec["estado"] == "Borrador" else "Aprobada"
        if spec["estado"] == "Implementada" or related and all(task["hecha"] for task in related):
            stage = "Implementada"
        elif spec["aprobada"] and any(task["etapa"] in TASK_PATH[1:] for task in related):
            stage = "En desarrollo"
        elif spec["aprobada"] and related:
            stage = "En cola"
        if not spec["aprobada"]:
            stage = "Borrador"
        specs.append(dict(id=spec["id"], titulo=spec["titulo"], estado=spec["estado"], etapa=stage,
                          aprobada=spec["aprobada"], autogenerada=spec["factory"], fase=spec["fase"],
                          faseNombre=names.get(spec["fase"]) or spec["faseRaw"] or "",
                          rf=spec["rf"], frs=len(spec["frs"]), frSinTarea=len(spec["frSinTarea"]),
                          tareas=dict(total=len(related), hechas=sum(task["hecha"] for task in related),
                                      ids=[task["id"] for task in related]),
                          costeUSD=math.floor(sum(task["costeUSD"] for task in related) * 10000 + 0.5) / 10000,
                          sinCosteUSD=sum(task["sinCosteUSD"] for task in related)))
    for task in discarded:
        match = re.search(r"\bF[0-9]+[a-z]?\b", task["origen"], re.I | re.ASCII)
        phase = match[0].upper() if match else None
        tasks.append(dict(id=task["id"], titulo=task["titulo"], fase=phase, faseNombre=names.get(phase, ""),
                          origen="TEC" if task["stub"] else "cola", spec=None, specs=[], rf=[],
                          cola="discarded", etapa="Descartada", hecha=False, descartada=True,
                          motivo=task["motivo"], fechaDescarte=task["fecha"], pausada=False, vuelta=None,
                          espera="", riesgo=None, proyecto="", costeUSD=0, llamadas=0, reintentos=0))
    stage_of = {task["id"]: task["etapa"] for task in tasks}
    for task in tasks:
        task["dependencias"] = [dict(id=item, etapa=stage_of.get(item, "Desconocida"))
                                for item in task.get("dependeDe", [])]
    return dict(specs=specs, tareas=tasks, fases=[dict(codigo=phase["codigo"], nombre=phase["nombre"])
                                               for phase in trace["fases"]],
                pathTarea=TASK_PATH, pathSpec=SPEC_PATH, compartida=False)


def object_page(model: dict, *, kind: str | None = None, phase: str = "", all_rows: bool = False,
                selected_filter: str = "todas", query: str = "", grouped: bool = False,
                page: str = "1", limit: str = "50") -> dict:
    if not kind:
        return model
    if kind not in ("specs", "tareas"):
        raise MarkdownError(400, "Tipo de objetos no valido")
    items = [item for item in model[kind] if not phase or (item["fase"] or "SIN-FASE") == phase]
    result = dict(model)
    other = "tareas" if kind == "specs" else "specs"
    result[other] = []
    if all_rows:
        result[kind] = items
        return result
    stages = ("Borrador", "Aprobada", "En cola", "En desarrollo", "Implementada") if kind == "specs" else (
        "Sin enviar", "En cola", "En espera", "En curso", "Bloqueada", "Hecha", "Descartada")
    selected_filter = selected_filter or "todas"
    if selected_filter not in ("todas", *stages):
        raise MarkdownError(400, "Filtro de objetos no valido")
    if len(query.encode("utf-16-le")) // 2 > 200:
        raise MarkdownError(400, "Busqueda demasiado larga")
    def matches(item, filter_name):
        if filter_name == "todas":
            return kind == "specs" or item["etapa"] != "Descartada"
        if filter_name == "En curso":
            return item["etapa"] in TASK_PATH[1:-1]
        return item["etapa"] == filter_name
    counts = {name: sum(matches(item, name) for item in items) for name in ("todas", *stages)}
    search = query.strip().lower()
    def text(item):
        return " ".join(str(item.get(key) or "") for key in ("id", "titulo", "fase", "spec", "etapa")) + " " + " ".join(item["rf"])
    selected = [item for item in items if matches(item, selected_filter) and (not search or search in text(item).lower())]
    if grouped:
        order = {item["codigo"]: index for index, item in enumerate(model["fases"])}
        selected.sort(key=lambda item: (order.get(item["fase"] or "", 999),
                      [int(part) if part.isdigit() else part for part in re.split(r"([0-9]+)", item["id"])]))
    current, size = DocumentIndex.pagination(page or "1", limit or "50")
    if current < 1 or size > 100:
        raise MarkdownError(400, "Paginacion de objetos no valida")
    total = len(selected)
    pages = max(1, math.ceil(total / size))
    current = min(current, pages)
    start = (current - 1) * size
    result[kind] = selected[start:start + size]
    actions = {}
    if kind == "tareas":
        actions = dict(descartadas=sum(bool(item.get("descartada")) for item in items),
                       pausar=sum(item["etapa"] == selected_filter and not item["vuelta"] for item in items)
                       if selected_filter in ("En cola", "Sin enviar") else 0,
                       reanudar=sum(item["etapa"] == "En espera" for item in items) if selected_filter == "En espera" else 0,
                       devolver=sum(item["etapa"] == "En cola" and item["origen"] == "TEC"
                                    and not item["vuelta"] for item in items) if selected_filter == "En cola" else 0)
    result["paginacion"] = dict(items=result[kind], page=current, pagina=current, pages=pages, paginas=pages,
                                total=total, desde=start + 1 if total else 0, hasta=min(start + size, total),
                                porPagina=size, baseTotal=len(items), filtros=counts, acciones=actions)
    return result
