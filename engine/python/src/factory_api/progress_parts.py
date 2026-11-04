import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Request

from factory_core.mutations import MutationError, MutationTransaction, ensure_no_mutation
from .design_writes import unique_file
from .document_views import truncate
from .markdown import MarkdownError, MarkdownStore, content
from .state_routes import state_data

router = APIRouter()


def numeric(value):
    if value == 0:
        return "0"
    if isinstance(value, int):
        return str(value)
    if 1e-6 <= abs(value) < 1e21:
        return format(Decimal(str(value)), "f").removesuffix(".0")
    return re.sub(r"e([+-])0+([0-9]+)", r"e\1\2", str(value))


def part_markdown(date: str, notes: str, hours: float, phase: str, audit: dict, comparison: dict) -> str:
    human_date = "/".join(reversed(date.split("-")))
    rows = []
    for row in comparison["fases"]:
        actual = row["tecnico"]
        rows.append(f"| {row['codigo'] or row['nombre']} | "
                    + (f"{actual['hechas']}/{actual['total']}" if actual else "—") + " | "
                    + (f"{numeric(actual['horasHechas'])}h / {numeric(actual['horasTotal'])}h"
                       if actual and actual["horasTotal"] else "—") + " | "
                    + (f"{actual['pct']}%" if actual else "—") + " | "
                    + ("—" if row["pct"] is None else numeric(row["pct"]) + "%") + " | "
                    + ("—" if row["desvio"] is None else ("+" if row["desvio"] > 0 else "") + numeric(row["desvio"]))
                    + " |")
    if rows:
        table = ("| Fase | Tareas hechas | Horas TEC | % técnico | % declarado | Desvío |\n"
                 "| :--- | :---: | :---: | :---: | :---: | :---: |\n" + "\n".join(rows))
    elif audit["fases"]:
        table = "| Fase | Tareas hechas | % técnico |\n| :--- | :---: | :---: |\n"
        table += "\n".join(f"| {row['codigo']} | {row['hechas']}/{row['total']} | {row['pct']}% |"
                           for row in audit["fases"])
    else:
        table = "_Sin tareas que auditar._"
    proposals = [row for row in comparison["fases"] if row["nivel"] in ("warn", "bad")]
    proposed = "Ninguno: lo declarado coincide con lo real."
    if proposals:
        proposed = ("| Fase | Declarado | Propuesto (técnico) | Motivo |\n"
                    "| :--- | :---: | :---: | :--- |\n")
        proposed += "\n".join(
            f"| {row['codigo'] or row['nombre']} | {numeric(row['pct'])}% | {row['tecnico']['pct']}% | "
            f"desvío de {'+' if row['desvio'] > 0 else ''}{numeric(row['desvio'])} "
            "puntos entre el STATUS y Git/tareas |" for row in proposals)
    commit = audit["commits"]["ultimo"]
    latest = f" (último: `{commit['hash']}` · {commit['fecha'][:10]} · {commit['asunto']})" if commit else ""
    issues = "\n".join("- ⚠ " + issue for issue in audit["incoherencias"]) or "- Sin incoherencias entre tareas y commits"
    stale = "\n- El STATUS es anterior a la última actividad (commits o tareas cerradas).\n" if comparison["desactualizado"] else ""
    queue = audit["cola"]
    return (f"---\ntipo: parte-de-avance\nfecha: {date}\nhoras_anotadas: {numeric(hours)}\nfase: {phase}\n---\n"
            f"# Parte de avance · {human_date}\n\n## Notas de negocio\n{notes.strip() or '_Sin notas de negocio._'}\n\n"
            f"## Auditoría técnica (foto automática, {human_date})\n{table}\n\n"
            f"- Commits en `target/`: {audit['commits']['total']}{latest}\n"
            f"- Tareas en la cola: {queue['hechas']} hechas · {queue['pendientes']} pendientes · {queue['bloqueadas']} bloqueadas\n"
            f"- Árbol de trabajo: {'limpio' if audit['limpio'] else 'con cambios sin commitear'}\n{issues}\n\n"
            f"## Cambios propuestos al STATUS\n{proposed}\n{stale}\n"
            "> Para aplicarlo al STATUS: usa «Preguntar a la IA» con el prompt `status_update.md` en el panel "
            "(usará este parte y verificará los commits). El prompt marcará este parte como aplicado con una línea al final.\n")


@router.post("/api/estado/parte", status_code=201)
def create_part(request: Request, body: dict):
    if len(json.dumps(body, ensure_ascii=True)) > 65536:
        raise MarkdownError(413, "Solicitud de parte demasiado grande")
    notes, phase, hours = body.get("notas", ""), body.get("fase", ""), body.get("horas", 0)
    if not isinstance(notes, str) or not isinstance(phase, str):
        raise MarkdownError(400, "Las notas y la fase deben ser texto")
    if isinstance(hours, bool) or not isinstance(hours, (str, int, float)):
        raise MarkdownError(400, "Las horas deben estar entre 0 y 200")
    try:
        hours = float(hours) if hours != "" else 0
    except (ValueError, OverflowError):
        raise MarkdownError(400, "Las horas deben estar entre 0 y 200") from None
    if not math.isfinite(hours) or not 0 <= hours <= 200:
        raise MarkdownError(400, "Las horas deben estar entre 0 y 200")
    if phase and not re.fullmatch(r"F[0-9]+[a-z]?", phase, re.I | re.ASCII):
        raise MarkdownError(400, "Fase no valida")
    notes = truncate(notes, 8000)
    if not notes.strip() and not hours:
        raise MarkdownError(400, "Escribe alguna nota o las horas")
    selected = request.app.state.registry.project(body.get("project"))
    store = MarkdownStore(selected)
    transaction = MutationTransaction(request.app.state.engine, selected.home, selected.vault)
    try:
        with transaction.locked():
            ensure_no_mutation(transaction.engine)
            store._ready()
            state = state_data(selected)
            date = datetime.now(timezone.utc).date().isoformat()
            text = part_markdown(date, notes, hours, phase, state["auditoria"], state["comparativa"])
            return dict(creado=unique_file(store, "03_Arquitectura_y_Codigo/partes/" + date + "-parte",
                                          ".md", content(text)))
    except (MutationError, TimeoutError) as error:
        raise MarkdownError(503, str(error)) from None
