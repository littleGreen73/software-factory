import re
from pathlib import Path

from fastapi import APIRouter, Request

from .declared_status import number, parse_status
from .document_index import DocumentIndex
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore
from .object_models import objects
from .object_routes import read_state
from .records import ProjectSource, capture
from .technical_audit import compare, git_snapshot, technical_audit
from .traceability import traceability

router = APIRouter()


def list_parts(source: ProjectSource, vault: Path) -> list[dict]:
    result = []
    for relative, text in source.documents.items():
        match = re.fullmatch(r"03_Arquitectura_y_Codigo/partes/([0-9]{4}-[0-9]{2}-[0-9]{2}-parte[^/]*\.md)",
                             relative)
        if match:
            result.append(dict(nombre=match[1], ruta=str(vault.joinpath(*relative.split("/"))), rel=relative,
                               fecha=match[1][:10], horas=number(capture(r"^horas_anotadas:\s*([0-9.,]+)", text, 0)),
                               fase=capture(r"^fase:\s*(\S+)", text),
                               aplicado=bool(re.search(r"^\*\*Aplicado\*\*:", text, re.M))))
    return result


@router.get("/api/estado")
def project_state(request: Request, project: str):
    selected = request.app.state.registry.project(project)
    return state_data(selected)


def state_data(selected):
    shared, name = selected.config.SharedVault, selected.config.ProjectName
    if shared and not name:
        raise MarkdownError(409, "La boveda compartida requiere ProjectName para filtrar propiedad")
    state = read_state(selected.home)
    snapshot = git_snapshot(selected.target, selected.config.BaseBranch)
    with DocumentIndex(MarkdownStore(selected)) as index:
        index.sync()
        usage = HistoryIndex(index.db, selected.home).usage()
        source = index.project_source(shared=shared, project=name, include_parts=True)
        status = parse_status(source.documents.get("00_STATUS_CLIENTE.md", ""))
        trace = traceability(source, status)
        model = objects(source, trace, usage, state)
        audit = technical_audit(source, snapshot)
        comparison = compare(status, audit)
        parts = list_parts(source, selected.vault)
    active = next((phase["nombre"] for phase in status["fases"] if phase["estado"] == "active"), "")
    summary = dict(faseActiva=status["faseActiva"] or active,
                   pct=status["total"]["pct"] if status["total"] and status["total"]["pct"] is not None
                   else audit["global"]["pct"], pctTecnico=audit["global"]["pct"],
                   horasTec=dict(hechas=audit["global"]["horasHechas"], total=audit["global"]["horasTotal"]),
                   horasAnotadas=sum(part["horas"] for part in parts), semaforo=comparison["semaforo"],
                   partesSinAplicar=sum(not part["aplicado"] for part in parts),
                   desactualizado=comparison["desactualizado"], plantilla=status["plantilla"],
                   huecos=trace["resumen"]["huecos"])
    return dict(status=status, auditoria=audit, comparativa=comparison, partes=parts, resumen=summary,
                traza=trace, consumo=usage, objetos=model)
