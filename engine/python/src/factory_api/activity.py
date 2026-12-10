from fastapi import APIRouter, Request

from .document_index import DocumentIndex
from .history_index import HistoryIndex
from .markdown import MarkdownError, MarkdownStore
from .object_routes import read_state

router = APIRouter()
VISIBLE = {"tool", "text", "step", "start", "end"}
TEXT_FIELDS = ("kind", "target", "name", "agent", "model", "provider", "text", "ts", "task")


def _interpolated(event: dict, key: str) -> str:
    if key not in event:
        return "undefined"
    return "null" if event[key] is None else event[key]


def humanize_live(event: dict) -> str:
    target, kind = event.get("target") or "", event.get("kind")
    if kind == "tool":
        name = event.get("name")
        filename = "/".join([part for part in target.replace("\\", "/").split("/") if part][-2:])
        if name == "Read":
            return f"Leyendo {filename}"
        if name in {"Edit", "MultiEdit", "NotebookEdit"}:
            return f"Editando {filename}"
        if name == "Write":
            return f"Escribiendo {filename}"
        if name == "Glob":
            return f"Buscando ficheros {target}"
        if name == "Grep":
            return f"Buscando «{target}»"
        if name == "Bash":
            return f"Ejecutando {target}"
        if name == "Task":
            return f"Delegando: {target}"
        return f"{_interpolated(event, 'name')} {target}".strip()
    if kind == "text":
        return f"Razonando: {event.get('text') or ''}"
    if kind in {"step", "detail"}:
        return event.get("text") or ""
    if kind == "start":
        models = " · ".join(event[key] for key in ("provider", "model") if event.get(key))
        return f"Arranca {_interpolated(event, 'agent')}" + (f" ({models})" if models else "")
    if kind == "end":
        return f"{_interpolated(event, 'agent')} termina" + (" con error" if event.get("ok") is False else "")
    return ""


def live_summary(events: list[dict], state: dict | None) -> dict:
    for event in events:
        if not isinstance(event, dict) or any(
            event.get(key) is not None and not isinstance(event[key], str) for key in TEXT_FIELDS
        ):
            raise MarkdownError(503, "Actividad no valida; conserva live.jsonl para diagnostico")
    state = state or {}
    if any(state.get(key) is not None and not isinstance(state[key], str)
           for key in ("pauseReason", "pauseDetail")):
        raise MarkdownError(503, "Motivo de pausa no valido; conserva state.json para diagnostico")
    start = next((i for i in range(len(events) - 1, -1, -1) if events[i].get("kind") == "start"), 0)
    current = events[start:]
    actions = [event for event in current if event.get("kind") in VISIBLE]
    last = next((event for event in reversed(current) if event.get("kind") in VISIBLE),
                current[-1] if current else None)
    quota = next((event for event in reversed(events) if event.get("kind") == "quota"), None)
    first_start = next((event for event in current if event.get("kind") == "start"), {})
    detail = next((event.get("text") or "" for event in reversed(current)
                   if event.get("kind") == "detail"), "")
    recent = []
    for event in reversed(actions[-8:]):
        text = humanize_live(event)
        if text:
            recent.append({**{out: event[key] for key, out in (("ts", "ts"), ("agent", "agente"))
                              if key in event}, "texto": text})
    last = last or {}
    return dict(
        estado=state.get("status") or ("en curso" if state else None),
        tarea=state.get("id") or last.get("task") or "", etapa=state.get("nextStage") or "",
        vuelta=state.get("round"), motivo=": ".join(state[key] for key in ("pauseReason", "pauseDetail")
                                                  if state.get(key)),
        agente=last.get("agent") or "", modelo=first_start.get("model") or "",
        proveedor=first_start.get("provider") or "", inicio=current[0].get("ts") or None if current else None,
        ultimaTs=last.get("ts") or None, terminada=any(event.get("kind") == "end" for event in current),
        ultima=humanize_live(last) or detail if last else "", herramientas=sum(
            event.get("kind") == "tool" for event in current),
        recientes=recent,
        cuota={out: quota[key] for key, out in (("limit", "limite"), ("status", "estado"),
                                               ("utilization", "uso"), ("resetsAt", "reinicio"))
               if key in quota} if quota is not None else None,
    )


@router.get("/api/live")
def activity(request: Request, project: str):
    selected = request.app.state.registry.project(project)
    state = read_state(selected.home)
    with DocumentIndex(MarkdownStore(selected)) as index:
        events = HistoryIndex(index.db, selected.home).live()
    return live_summary(events, state)
