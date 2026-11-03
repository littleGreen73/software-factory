import math
import re
import stat
from pathlib import Path

from fastapi import APIRouter, Request

from factory_core.storage import read_json
from .declared_status import parse_status
from .document_index import DocumentIndex
from .document_views import doc_title, truncate
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore, linked, local_factory
from .object_models import objects
from .object_routes import read_state
from .records import ProjectSource, SPEC_DIRECTORY, TASK_DIRECTORY, fr_detail, rf_definitions
from .technical_audit import read_repository
from .traceability import traceability

router = APIRouter()


def cites(text: str, identifier: str) -> bool:
    return bool(re.search(r"(^|[^0-9A-Za-z-])" + re.escape(identifier) + r"(?![0-9])", text))


def findings(home: Path, identifier: str) -> dict | None:
    directory = local_factory(home) / "logs"
    path = directory / f"{identifier}-hallazgos.json"
    if linked(directory) or linked(path):
        raise MarkdownError(409, "Los hallazgos consultados no pueden ser un enlace")
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise MarkdownError(503, "Los hallazgos deben ser un fichero regular")
        if info.st_size > 1_000_000:
            raise MarkdownError(503, "Resumen de hallazgos demasiado grande")
    except FileNotFoundError:
        return None
    try:
        value = read_json(path)
        if not isinstance(value, dict):
            raise ValueError
        def number(row, key):
            result = float(row.get(key) or 0)
            if not math.isfinite(result):
                raise ValueError
            return result
        def text(row, key):
            result = row.get(key)
            if result is not None and not isinstance(result, (str, int, float, bool)):
                raise ValueError
            return truncate(str(result) if result is not None else "", 400)
        items = value.get("lista") or []
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError
        result = {key: number(value, key) for key in
                  ("reportados", "unicos", "confirmados", "refutados", "ronda")}
        result.update({key: text(value, key) for key in ("veredicto", "veredictoReviewer", "fecha")})
        result["verificado"] = bool(value.get("verificado"))
        result["lista"] = [dict(
            **{key: text(item, key) for key in
               ("severidad", "ubicacion", "defecto", "evidencia", "arreglo", "estado", "motivo")},
            confianza=number(item, "confianza"),
        ) for item in items[:50]]
        return result
    except (ValueError, TypeError, OverflowError):
        raise MarkdownError(503, "Resumen de hallazgos no valido; conserva el fichero para diagnostico") from None


def run_view(row: dict) -> dict:
    for key in ("wallMs", "input", "cacheRead", "cacheWrite", "output"):
        value = row.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise MarkdownError(503, "Medicion de ejecucion no valida; conserva usage.jsonl para diagnostico")
    for key in ("agent", "model", "provider"):
        if row.get(key) is not None and not isinstance(row[key], str):
            raise MarkdownError(503, "Proveedor o modelo de ejecucion no valido; conserva usage.jsonl")
    cost = row.get("costUSD")
    known = (row.get("measured") is not False and type(cost) in (int, float)
             and math.isfinite(cost) and cost >= 0
             and (row.get("usdKnown") is True or row.get("usdKnown") is None
                  and (row.get("provider") or "claude") == "claude"))
    return dict(
        **{output: row[key] for key, output in (("ts", "ts"), ("agent", "agente"), ("model", "modelo"))
           if key in row},
        proveedor=row.get("provider") or "claude", reintento=bool(row.get("retry")),
        seg=math.floor((row.get("wallMs") or 0) / 1000 + 0.5),
        costeUSD=cost if known else None,
        entrada=sum(row.get(key) or 0 for key in ("input", "cacheRead", "cacheWrite")),
        salida=row.get("output") or 0, error=bool(row.get("isError") or row.get("timedOut")), medido=known,
    )


def task_commits(target: Path, identifier: str) -> list[dict]:
    with read_repository(target) as repo:
        lines = repo.git("log", "--all", "--date=short", "--format=%h\t%ad\t%s",
                         f"--grep={identifier}", "-n", "200").splitlines()
    result = []
    for line in lines:
        columns = line.split("\t", 2)
        if len(columns) != 3:
            raise MarkdownError(503, "Salida de historial Git no valida")
        if cites(columns[2], identifier):
            result.append(dict(hash=columns[0], fecha=columns[1], asunto=columns[2]))
    return result[:12]


def detail(index: DocumentIndex, source: ProjectSource, model: dict, trace: dict, kind: str, identifier: str,
           runs: dict | None = None) -> dict:
    selected = next((item for item in model["tareas" if kind == "task" else "specs"]
                     if item["id"] == identifier), None)
    if selected is None:
        raise MarkdownError(404, "Objeto no encontrado en el proyecto")
    files = index.files()
    def note_path(directory, sid):
        return next((relative for relative in files if relative.startswith(directory)
                     and "/" not in relative[len(directory):]
                     and (Path(relative).name.startswith(sid + "-") or Path(relative).name == sid + ".md")), "")
    notes, loaded_units = {}, 0
    def note(relative):
        nonlocal loaded_units
        if not relative:
            return ""
        if relative not in notes:
            text = index.cached_text(relative)
            loaded_units += len(text.encode("utf-16-le")) // 2
            if loaded_units > 4_000_000:
                raise MarkdownError(503, "Las notas de la ficha superan el limite de lectura")
            notes[relative] = text
        return notes[relative]
    def location(relative):
        return dict(ruta=str(index.store.vault / relative), rel=relative) if relative else dict(ruta="")
    defs = {}
    for relative, text in source.documents.items():
        if relative.startswith("02_Requisitos_y_Consultoria/REQ-") and "PLANTILLA" not in relative.upper():
            for definition in rf_definitions(text):
                defs.setdefault(definition["id"], dict(definition, md=relative))
    rfs = [defs.get(rf, dict(id=rf, titulo="", md="", linea=0, falta=True)) for rf in selected["rf"]]
    if kind == "task":
        references = next((task["refs"] for task in trace["tareas"] if task["id"] == identifier), [])
        cache, frs = {}, []
        for reference in references:
            if not reference.get("fr"):
                continue
            sid = reference["spec"]
            if sid not in cache:
                relative = note_path(SPEC_DIRECTORY, sid)
                cache[sid] = (relative, {fr["id"]: fr for fr in fr_detail(note(relative))})
            relative, definitions = cache[sid]
            definition = definitions.get(reference["fr"])
            frs.append(dict(spec=sid, id=reference["fr"], titulo=definition["titulo"] if definition else "",
                            md=relative if definition else "", linea=definition["linea"] if definition else 0,
                            falta=definition is None))
        spec = next((spec for spec in model["specs"] if spec["id"] == selected["spec"]), {})
        bit = note("03_Arquitectura_y_Codigo/BITACORA.md").splitlines()
        start = next((i for i, line in enumerate(bit)
                      if re.search(r"^####\s*\[[^\]]*\]\s*-\s*" + re.escape(identifier) + r"\b", line, re.ASCII)), None)
        bitacora = []
        if start is not None:
            for line in bit[start + 1:]:
                if line.startswith("####"):
                    break
                if line.strip():
                    bitacora.append(line.strip())
                if len(bitacora) == 6:
                    break
        blocked = next((relative for relative in files if relative.startswith("revisar/")
                        and "/" not in relative[len("revisar/"):]
                        and f"-{identifier}-bloqueada" in Path(relative).name), "")
        relative = next((path for state in ("pending", "done", "blocked", "discarded")
                         if (path := note_path(f"{TASK_DIRECTORY}{state}/", identifier))), "")
        return selected | dict(kind=kind, specTitulo=spec.get("titulo", ""), specEtapa=spec.get("etapa", ""),
                    rfs=rfs, frs=frs, runs=[run_view(row) for row in runs["rows"]], runsTotal=runs["total"],
                    bitacora=bitacora, bloqueo=truncate(note(blocked).strip(), 700),
                    hallazgos=findings(index.store.home, identifier), **location(relative))
    relative = note_path(SPEC_DIRECTORY, identifier)
    text = note(relative)
    why = re.search(r"^##\s+Por qué\s*\r?\n+([\s\S]*?)(?=\r?\n##\s|$)", text, re.M)
    details = {fr["id"]: fr for fr in fr_detail(text)}
    traced = next((spec for spec in trace["specs"] if spec["id"] == identifier), dict(frs=[], frSinTarea=[]))
    requirements = [dict(id=fr, titulo=details.get(fr, {}).get("titulo", ""),
                         linea=details.get(fr, {}).get("linea", 0), md=relative if fr in details else "",
                         cubierto=fr not in traced["frSinTarea"]) for fr in traced["frs"]]
    docs = []
    for path, body in source.documents.items():
        if re.fullmatch(r"(02_Requisitos_y_Consultoria/REQ-|03_Arquitectura_y_Codigo/TEC-)[^/]*\.md", path
                        ) and "PLANTILLA" not in path.upper() and (
                            cites(body, identifier) or any(rf in body for rf in selected["rf"])):
            name = Path(path).name
            docs.append(dict(**location(path), md=path, nombre=Path(path).stem,
                             titulo=doc_title(body, name), tipo=name[:3]))
    return selected | dict(kind=kind, resumen=truncate(why[1].strip() if why else "", 600),
                requisitos=requirements, rfs=rfs, tareas=[task for task in model["tareas"]
                                                        if identifier in task["specs"]],
                docs=docs, **location(relative))


@router.get("/api/ficha")
def object_detail(request: Request, project: str, kind: str, id: str):
    if kind not in ("task", "spec") or not re.fullmatch(
            r"T-[0-9]+" if kind == "task" else r"SPEC-[0-9]+", id) or len(id) > 100:
        raise MarkdownError(400, "Tipo o identificador de ficha no valido")
    selected = request.app.state.registry.project(project)
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    if shared and not name:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    state = read_state(selected.home)
    with DocumentIndex(MarkdownStore(selected)) as index:
        index.sync()
        history = HistoryIndex(index.db, selected.home)
        history.ingest("usage.jsonl")
        with index.snapshot():
            source = index.project_source(shared=shared, project=name)
            trace = traceability(source, parse_status(source.documents.get("00_STATUS_CLIENTE.md", "")))
            model = objects(source, trace, history.usage(refresh=False), state)
            if shared:
                model["tareas"] = [task for task in model["tareas"] if not task["proyecto"] or task["proyecto"] == name]
            result = detail(index, source, model, trace, kind, id,
                            history.task_runs(id, refresh=False) if kind == "task" else None)
    if kind == "task":
        result["commits"] = task_commits(selected.target, id)
    return result
