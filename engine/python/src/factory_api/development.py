import hashlib
import re
import stat
from pathlib import Path

from fastapi import APIRouter, Request

from .document_index import DocumentIndex, change_time, fold
from .markdown import MarkdownError, MarkdownStore, linked, local_factory
from .object_routes import read_state
from .records import ProjectSource
from .technical_audit import read_repository

router = APIRouter()
LOG_NAME = re.compile(r"^([0-9]{4})([0-9]{2})([0-9]{2})-([0-9]{2})([0-9]{2})([0-9]{2})-(.+)\.log$")
WATCH_NOTES = ("00_STATUS_CLIENTE.md", *(
    f"03_Arquitectura_y_Codigo/tasks/{kind}" for kind in ("pending", "done", "blocked", "waiting", "discarded")
))


def directory_files(directory: Path) -> list[Path]:
    if linked(directory):
        raise MarkdownError(409, "La carpeta consultada no puede ser un enlace")
    try:
        return sorted(directory.iterdir(), key=lambda path: fold(path.name))
    except FileNotFoundError:
        return []


def read_tail(path: Path, limit: int = 4000) -> str:
    if linked(path):
        raise MarkdownError(409, "El fichero consultado no puede ser un enlace")
    try:
        info = path.stat()
    except FileNotFoundError:
        return ""
    if not stat.S_ISREG(info.st_mode):
        raise MarkdownError(503, "El historial consultado no es un fichero regular")
    count = limit * 4 + 4
    with path.open("rb") as stream:
        stream.seek(max(0, info.st_size - count))
        text = stream.read(count).decode("utf-8-sig", errors="replace")
    raw = text.encode("utf-16-le")
    truncated = info.st_size > count or len(raw) > limit * 2
    if truncated:
        raw = raw[-limit * 2:]
        if raw and 0xDC00 <= int.from_bytes(raw[:2], "little") <= 0xDFFF:
            raw = raw[2:]
    return ("…" if truncated else "") + raw.decode("utf-16-le")


def queue_from_source(source: ProjectSource, *, shared: bool, project: str) -> dict:
    records = sorted(source.tasks, key=lambda record: fold(record["archivo"]))
    def belongs(record):
        return not shared or record["proyecto"] == project or (not record["proyecto"] and record["k"] != "pending")
    def names(kind):
        return [record["archivo"] for record in records if record["k"] == kind and belongs(record)]
    return dict(pendientes=names("pending"), hechas=names("done"), bloqueadas=names("blocked"), compartida=shared,
                sinProyecto=[record["archivo"] for record in records
                             if record["k"] == "pending" and not record["proyecto"]] if shared else [],
                enEspera=[record["archivo"] for record in records
                          if record["k"] == "pending" and record["espera"] and belongs(record)])


@router.get("/api/status")
def development_status(request: Request, project: str, git: str = "1"):
    selected = request.app.state.registry.project(project)
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    if shared and not name:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    store = MarkdownStore(selected)
    state = read_state(selected.home)
    with DocumentIndex(store) as index:
        index.sync()
        queue = queue_from_source(index.task_source(shared=shared, project=name), shared=shared, project=name)
    logs = directory_files(local_factory(selected.home) / "logs")
    steps = []
    for path in sorted(logs):
        match = LOG_NAME.fullmatch(path.name)
        if match:
            output = read_tail(path)
            results = re.findall(r"(?:^|(?<=[\r\n\u2028\u2029]))((?:SPEC|RESULTADO|VEREDICTO|RIESGO):[^\r\n\u2028\u2029]*)",
                                 output)
            steps.append(dict(file=path.name, agent=match[7], hora=f"{match[4]}:{match[5]}:{match[6]}",
                              salida=output, resultado=results))
    branches, commits = [], []
    if git != "0":
        with read_repository(selected.target) as repo:
            branches = repo.git("branch", "--list", "factory/*").strip().splitlines()
            commits = repo.git("log", "--all", "--oneline", "-n", "8").strip().splitlines()
    blocks = directory_files(store.path("revisar/placeholder.md")[0].parent)
    return dict(state=state, steps=steps, vault=str(store.vault),
                tests=[path.name for path in logs if path.name.endswith("-tests.log")],
                bloqueos=[path.name for path in blocks if path.name.endswith("-bloqueada.md")],
                **queue, ramas=branches, commits=commits,
                bitacora=read_tail(store.path("03_Arquitectura_y_Codigo/BITACORA.md")[0], 1500),
                log=read_tail(store.path("log.md")[0], 800))


@router.get("/api/watch")
def watch(request: Request, project: str):
    selected = request.app.state.registry.project(project)
    store, factory = MarkdownStore(selected), local_factory(selected.home)
    paths = [selected.home / "factory.psd1", factory / "state.json", factory / "logs",
             store.path(WATCH_NOTES[0])[0], *(
                 store.path(relative + "/placeholder.md")[0].parent for relative in WATCH_NOTES[1:]
             )]
    stamp = []
    for path in paths:
        if linked(path):
            raise MarkdownError(409, "Una ruta observada no puede ser un enlace")
        try:
            info = path.stat()
            stamp.append(f"{info.st_mtime_ns}:{info.st_size}:{change_time(path, info)}")
        except FileNotFoundError:
            stamp.append("-")
    return dict(signature=hashlib.sha256("|".join(stamp).encode("ascii")).hexdigest())
