import math
import re
from pathlib import Path

from fastapi import APIRouter, Request

from .declared_status import parse_status
from .development import directory_files
from .document_index import DocumentIndex
from .document_views import doc_title, doubt_info
from .markdown import MarkdownError, MarkdownStore, linked
from .records import SPEC_DIRECTORY, fr_detail, norm_phase, rf_definitions, spec_metadata, tec_records, unique

router = APIRouter()
COLLECTIONS = ("propuestas", "reqs", "specs", "tecDocs", "tec", "dudasLista", "handoff", "avisos", "inputs")
STAGES = ("propuesta", "wiki", "requisitos", "specs", "arquitectura", "backlog")


def priority_order(items: list[dict]) -> list[dict]:
    ids = {item["id"] for item in items}
    def dependencies(item):
        return [identifier for identifier in unique(re.findall(r"T-[0-9]+", item["depende"]))
                if identifier in ids and identifier != item["id"]]
    def phase(item):
        match = re.match(r"^F([0-9]+)", item["fase"], re.I)
        return int(match[1]) if match else 99
    result, done = [], set()
    for code in sorted({phase(item) for item in items}):
        remaining = sorted([item for item in items if phase(item) == code],
                           key=lambda item: int(re.search(r"[0-9]+", item["id"])[0]))
        while remaining:
            waiting = {item["id"] for item in remaining}
            ready = [item for item in remaining if all(dep in done or dep not in waiting
                                                       for dep in dependencies(item))] or remaining[:1]
            result.extend(ready)
            done.update(item["id"] for item in ready)
            remaining = [item for item in remaining if not any(item is chosen for chosen in ready)]
    return [dict(item, prioridad=position, dependeDe=dependencies(item)) for position, item in enumerate(result, 1)]


def design_data(index: DocumentIndex, *, shared: bool, project: str) -> dict:
    source = index.project_source(shared=shared, project=project)
    paths = index.files()
    def direct(directory):
        return [relative for relative in paths if relative.startswith(directory + "/")
                and "/" not in relative[len(directory) + 1:]]
    def doc(relative, text):
        return dict(nombre=Path(relative).name, ruta=str(index.store.vault / relative), rel=relative,
                    titulo=doc_title(text, Path(relative).name))
    proposals, reqs, specs, tecs, doubts = [], [], [], [], []
    for relative in direct("01_Comercial_y_Propuestas"):
        if not Path(relative).name.startswith("_") and "PLANTILLA" not in relative.upper():
            proposals.append(doc(relative, index.cached_text(relative)))
    for relative in direct("02_Requisitos_y_Consultoria"):
        if not Path(relative).name.startswith("REQ-") or "PLANTILLA" in relative.upper():
            continue
        text = index.cached_text(relative)
        phase = re.search(r"^\*\*Fase(?::\*\*|\*\*:)\s*(.+)$", text, re.M)
        reqs.append(dict(doc(relative, text), rf=len(set(re.findall(r"RF-[0-9]+", text))),
                         rfSinTitulo=[rf["id"] for rf in rf_definitions(text) if not rf["titulo"]],
                         fase=norm_phase(phase[1] if phase else "") or norm_phase(Path(relative).name[4:])))
    for relative in direct(SPEC_DIRECTORY.rstrip("/")):
        if not re.match(r"^SPEC-[0-9]+", Path(relative).name):
            continue
        text = index.cached_text(relative)
        metadata = spec_metadata(Path(relative).name, text)
        specs.append(doc(relative, text) | {
            key: metadata[key] for key in ("id", "titulo", "estado", "aprobada", "factory", "fase")
        } | dict(fr=len(re.findall(r"^- \*\*FR-[0-9]+\*\*", text, re.M)),
                 sc=len(re.findall(r"^- \*\*SC-[0-9]+\*\*", text, re.M)),
                 frSinTitulo=[fr["id"] for fr in fr_detail(text) if not fr["titulo"]],
                 aclaraciones=text.count("NECESITA ACLARACI")))
    for relative in direct("03_Arquitectura_y_Codigo"):
        if not Path(relative).name.startswith("TEC-") or "PLANTILLA" in relative.upper():
            continue
        text = index.cached_text(relative)
        codes = [norm_phase(match[1]) for match in re.finditer(r"^###\s+(F[0-9]+[A-Za-z0-9_]?)\s*·", text, re.M)]
        tecs.append(dict(doc(relative, text), fases=unique(code for code in codes if code)))
    for relative in direct("revisar"):
        if not relative.endswith("-bloqueada.md") and not Path(relative).name.startswith("_"):
            doubts.append(dict(ruta=str(index.store.vault / relative), rel=relative, nombre=Path(relative).name,
                               **doubt_info(index.cached_text(relative), Path(relative).name)))
    status_text = source.documents.get("00_STATUS_CLIENTE.md", "")
    return dict(propuestas=proposals, reqs=reqs, specs=specs, tecs=tecs,
                tec=[item for item in tec_records(source.documents) if item["id"] not in source.excluded_task_ids],
                tecFiles=[item["nombre"] for item in tecs], tasks=source.tasks,
                wiki={name: sum(not Path(relative).name.startswith("_") for relative in direct(f"wiki/{name}"))
                      for name in ("contexto", "reuniones", "temas", "lecciones")},
                dudas=len(doubts), dudasLista=doubts, statusPlaceholder="<Proyecto>" in status_text,
                fases=parse_status(status_text)["fases"])


def design_model(data: dict, inputs: list[dict], *, requested_phase: str = "", limit: int = 50,
                 pages: dict | None = None, all_rows: bool = False) -> dict:
    queue = {state: [task["id"] for task in data["tasks"] if task["k"] == state]
             for state in ("pending", "done", "blocked", "discarded")}
    queued = {identifier for identifiers in queue.values() for identifier in identifiers}
    unsent = [task for task in data["tec"] if task["id"] not in queued]
    waiting = {task["id"]: task["motivoEspera"] for task in data["tasks"] if task["k"] == "waiting"}
    proposals, wiki_total = data["propuestas"], sum(data["wiki"].values())
    def summary(reqs, specs, tec, tec_files):
        manual = [spec for spec in specs if not spec["factory"]]
        approved = sum(spec["aprobada"] for spec in manual)
        sent = sum(task["id"] in queued for task in tec)
        def stage(ok, wip, text):
            return dict(estado="ok" if ok else "wip" if wip else "empty", resumen=text)
        placeholder = " · STATUS sin rellenar" if data["statusPlaceholder"] else ""
        generated = f" · {len(specs) - len(manual)} autogeneradas por la factory" if len(specs) > len(manual) else ""
        return dict(
            propuesta=stage(bool(proposals) and not data["statusPlaceholder"], bool(proposals or inputs),
                            f"{len(proposals)} propuesta(s) · {len(inputs)} fichero(s) de material{placeholder}"),
            wiki=stage(bool(inputs) and wiki_total > 0, wiki_total > 0 or bool(inputs),
                       f"{wiki_total} nota(s) · {data['dudas']} duda(s) en revisar/"),
            requisitos=stage(any(req["rf"] > 0 for req in reqs), bool(reqs),
                             f"{len(reqs)} documento(s) · {sum(req['rf'] for req in reqs)} RF"
                             if reqs else "sin documento de requisitos"),
            specs=stage(bool(manual) and approved == len(manual), bool(manual),
                        f"{approved}/{len(manual)} aprobadas{generated}"),
            arquitectura=stage(bool(tec), bool(tec_files), f"{len(tec)} tarea(s) en {len(tec_files)} TEC" if tec
                               else "TEC sin tareas con el formato del backlog" if tec_files else "sin TEC-01"),
            backlog=stage(bool(tec) and sent == len(tec), bool(tec) and sent > 0,
                          f"{sent}/{len(tec)} tareas enviadas o descartadas · "
                          f"{sum(task['id'] in queue['discarded'] for task in tec)} descartadas (no hechas)"
                          if tec else "sin tareas que enviar"),
        )
    def phase_of(item):
        return norm_phase(item["fase"] or "") or "SIN-FASE"
    tec_phases = {task["id"]: phase_of(task) for task in data["tec"]}
    def task_phase(task):
        return norm_phase(task["origen"]) or tec_phases.get(task["id"], "SIN-FASE")
    codes = unique([
        *[phase["codigo"] for phase in data["fases"] if phase["codigo"]],
        *map(phase_of, data["reqs"]), *[phase_of(spec) for spec in data["specs"] if not spec["factory"]],
        *map(phase_of, data["tec"]), *[code for tec in data["tecs"] for code in (tec["fases"] or ["SIN-FASE"])],
        *[task_phase(task) for task in data["tasks"] if task["k"] != "waiting"],
    ])
    def scoped(code):
        return dict(reqs=[req for req in data["reqs"] if phase_of(req) == code],
                    specs=[spec for spec in data["specs"] if phase_of(spec) == code],
                    tec=[task for task in data["tec"] if phase_of(task) == code],
                    tecFiles=[tec["nombre"] for tec in data["tecs"]
                              if code in tec["fases"] or not tec["fases"] and code == "SIN-FASE"])
    def natural(code):
        return (code == "SIN-FASE", [int(part) if part.isdigit() else part
                                     for part in re.split(r"([0-9]+)", code)])
    phases = []
    for code in sorted(codes, key=natural):
        docs = scoped(code)
        stages = summary(docs["reqs"], docs["specs"], docs["tec"], docs["tecFiles"])
        declared = next((phase for phase in data["fases"] if phase["codigo"] == code), {})
        phases.append(dict(codigo=code, nombre=declared.get("nombre") or (
            "Sin fase asignada" if code == "SIN-FASE" else code), cerrada=declared.get("estado") == "done",
            stages=stages, siguiente=next((key for key in STAGES if stages[key]["estado"] != "ok"), None)))
    if requested_phase and requested_phase not in ("todas", "auto") and requested_phase not in codes:
        raise MarkdownError(400, "La fase de Diseno no existe")
    phase = (next((phase["codigo"] for phase in phases if not phase["cerrada"]),
                  phases[0]["codigo"] if phases else "todas") if requested_phase == "auto"
             else requested_phase or "todas")
    docs = data if phase == "todas" else scoped(phase)
    stages = summary(docs["reqs"], docs["specs"], docs["tec"], docs["tecFiles"])
    warnings = []
    for item in [*proposals, *docs["reqs"], *[spec for spec in docs["specs"] if not spec["factory"]]]:
        if not item["titulo"] or item["titulo"] in (item["nombre"], re.sub(r"\.md$", "", item["nombre"], flags=re.I)):
            warnings.append(dict(tipo="doc", texto=f"{item['nombre']} no tiene título (añade «# Título» o «titulo:» en el frontmatter)",
                                 ruta=item["ruta"], rel=item["rel"]))
    for kind, records, field in (("fr", [spec for spec in docs["specs"] if not spec["factory"]], "frSinTitulo"),
                                 ("rf", docs["reqs"], "rfSinTitulo")):
        for item in records:
            if item[field]:
                name = item["id"] if kind == "fr" else re.sub(r"\.md$", "", item["nombre"])
                warnings.append(dict(tipo=kind, texto=f"{name}: {', '.join(item[field])} sin título",
                                     ruta=item["ruta"], rel=item["rel"]))
    handoff = [dict(id=task["id"], titulo=task["titulo"], fase=task["fase"], spec=task["spec"],
                    specAprobada=any(spec["id"] == task["spec"] and spec["aprobada"] for spec in data["specs"])
                    if task["spec"] else None, hecho=task["hecho"], prioridad=task["prioridad"],
                    dependeDe=task["dependeDe"], enEspera=task["id"] in waiting,
                    motivoEspera=waiting.get(task["id"], ""), entorno=task["entorno"],
                    manual=bool(re.search(r"🍎|\bmac\b|\bios\b|manual", task["entorno"], re.I | re.ASCII)))
               for task in priority_order([task for task in unsent if phase == "todas" or phase_of(task) == phase])]
    entries = dict(propuestas=proposals, reqs=docs["reqs"], specs=docs["specs"], tec=docs["tecFiles"],
                   tecDocs=[tec for tec in data["tecs"] if tec["nombre"] in docs["tecFiles"]],
                   dudasLista=data["dudasLista"], handoff=handoff, avisos=warnings, inputs=inputs)
    pagination = {}
    for key, items in entries.items():
        size = max(limit, len(items) or 1) if all_rows else limit
        count = max(1, math.ceil(len(items) / size))
        page = min(1 if all_rows else (pages or {}).get(key, 1), count)
        start = (page - 1) * size
        pagination[key] = dict(items=items[start:start + size], page=page, pagina=page, pages=count, paginas=count,
                               total=len(items), desde=start + 1 if items else 0, hasta=min(start + size, len(items)),
                               porPagina=size)
    visible = {key: value["items"] for key, value in pagination.items()}
    return dict(fase=phase, fases=phases, stages=stages,
                siguiente=next((key for key in STAGES if stages[key]["estado"] != "ok"), None),
                avisos=visible["avisos"], paginacion=pagination,
                docs={key: visible[key] for key in ("propuestas", "inputs", "reqs", "specs", "tec", "tecDocs", "dudasLista")}
                     | dict(inputsTotal=len(inputs), wiki=data["wiki"], dudas=data["dudas"]),
                handoff=visible["handoff"], handoffTotal=len(handoff),
                cola={name: sum(task["k"] == state and (phase == "todas" or task_phase(task) == phase)
                                for task in data["tasks"])
                      for name, state in (("pendientes", "pending"), ("hechas", "done"), ("bloqueadas", "blocked"))})


@router.get("/api/design")
def design_status(request: Request, project: str, fase: str = "", all: str = "0", limite: str = "50"):
    selected = request.app.state.registry.project(project)
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    if shared and not name:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    _, limit = DocumentIndex.pagination(0, limite or "50")
    if limit > 100:
        raise MarkdownError(400, "Limite de Diseno no valido")
    pages = {}
    for key in COLLECTIONS:
        pages[key], _ = DocumentIndex.pagination(request.query_params.get(f"p_{key}") or "1", 1)
        if pages[key] < 1:
            raise MarkdownError(400, "Pagina de Diseno no valida")
    store = MarkdownStore(selected)
    directory = store.path("02_Requisitos_y_Consultoria/inputs_cliente/material.md")[0].parent
    inputs = []
    for path in directory_files(directory):
        if path.name.startswith(".") or path.name == "README_ASSETS.md":
            continue
        if linked(path):
            raise MarkdownError(409, "El material de entrada no puede estar enlazado fuera de la boveda")
        relative = path.relative_to(store.vault).as_posix()
        inputs.append(dict(nombre=path.name, ruta=str(path), rel=relative, size=path.stat().st_size))
    with DocumentIndex(store) as index:
        index.sync()
        with index.snapshot():
            return design_model(design_data(index, shared=shared, project=name), inputs,
                                requested_phase=fase, limit=limit, pages=pages, all_rows=all == "1")
