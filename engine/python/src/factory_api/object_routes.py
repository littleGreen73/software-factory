from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import ConfigDict, Field

from factory_core.models import CoreModel, CounterInt
from factory_core.storage import read_json
from .declared_status import parse_status
from .document_index import DocumentIndex
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore, linked, local_factory
from .object_models import object_page, objects
from .traceability import traceability

router = APIRouter()


class DisplayState(CoreModel):
    model_config = ConfigDict(strict=True, extra="allow")
    id: str = Field(min_length=1)
    nextStage: str = Field(min_length=1)
    round: CounterInt | None = None
    status: str = "en curso"


def read_state(home: Path) -> dict | None:
    path = local_factory(home) / "state.json"
    if linked(path):
        raise MarkdownError(503, "El estado del motor no puede ser un enlace")
    try:
        if path.stat().st_size > 1_000_000:
            raise MarkdownError(503, "Estado del motor demasiado grande")
    except FileNotFoundError:
        return None
    try:
        value = read_json(path)
        if value is not None:
            DisplayState.model_validate(value)
        return value
    except FileNotFoundError:
        return None
    except ValueError:
        raise MarkdownError(503, "Estado del motor no valido; recupera state.json antes de consultar las tareas") from None


@router.get("/api/objetos")
def object_listing(request: Request, project: str, kind: str | None = None, fase: str = "",
                   all: str = "0", filtro: str = "todas", q: str = "", agrupar: str = "0",
                   pagina: str = "1", limite: str = "50"):
    selected = request.app.state.registry.project(project)
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    if shared and not name:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    state = read_state(selected.home)
    with DocumentIndex(MarkdownStore(selected)) as index:
        index.sync()
        history = HistoryIndex(index.db, selected.home)
        usage = history.usage()
        source = index.project_source(shared=shared, project=name)
        status = parse_status(source.documents.get("00_STATUS_CLIENTE.md", ""))
        trace = traceability(source, status)
        model = objects(source, trace, usage, state)
    model["compartida"] = shared
    if shared:
        model["tareas"] = [task for task in model["tareas"] if not task["proyecto"] or task["proyecto"] == name]
    return object_page(model, kind=kind, phase=fase, all_rows=all == "1", selected_filter=filtro,
                       query=q, grouped=agrupar == "1", page=pagina, limit=limite)
