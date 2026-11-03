import copy
import json

from fastapi import APIRouter, Request

from .console_worker import configuration_version
from .markdown import MarkdownError

router = APIRouter()
AGENTS = ["spec_writer", "builder", "reviewer"]
ACTIONS = [
    dict(id="status", label="Estado del motor", ayuda="Muestra el estado validado de la tarea en curso.",
         cuesta=False, publica=False, campos=[]),
    dict(id="context", label="Paquete de contexto", ayuda="Contexto local; no ejecuta agentes ni necesita Git.",
         cuesta=False, publica=False, campos=[]),
    dict(id="prompt", label="Prompt de un agente", ayuda="Prompt base y ajuste del proyecto, sin llamar a la IA.",
         cuesta=False, publica=False, campos=[
             dict(name="agent", tipo="opciones", etiqueta="Agente", opciones=AGENTS, defecto="builder")]),
]


def plan(request: Request, body: dict):
    if len(json.dumps(body, ensure_ascii=True)) > 8192:
        raise MarkdownError(413, "Solicitud de consola demasiado grande")
    if set(body) - {"project", "action", "args", "confirmar", "reviewedVersion"}:
        raise MarkdownError(400, "Parametros de consola desconocidos")
    action = next((item for item in ACTIONS if item["id"] == body.get("action")), None)
    if action is None:
        raise MarkdownError(400, "Accion nativa no disponible; no se ejecutara un motor alternativo")
    selected = request.app.state.registry.project(body.get("project"))
    args = body.get("args", {})
    if not isinstance(args, dict) or set(args) - ({"agent"} if action["id"] == "prompt" else set()):
        raise MarkdownError(400, "Argumentos de accion no validos")
    if action["id"] == "prompt":
        args = dict(agent=args.get("agent", "builder"))
        if args["agent"] not in AGENTS:
            raise MarkdownError(400, "Agente no valido")
    version = configuration_version(selected.home)
    if "reviewedVersion" in body and body["reviewedVersion"] != version:
        raise MarkdownError(409, "La configuracion cambio desde la revision")
    payload = dict(project=selected.name, home=str(selected.home), vault=str(selected.vault),
                   engine=str(request.app.state.engine), version=request.app.state.version,
                   action=action["id"], args=args, reviewedVersion=version)
    return selected, action, payload


@router.get("/api/console/actions")
def actions(request: Request, project: str = ""):
    if project:
        request.app.state.registry.project(project)
    return dict(acciones=copy.deepcopy(ACTIONS), actual=request.app.state.console.current())


@router.get("/api/console/job")
def job(request: Request, id: str, desde: str = "0"):
    return request.app.state.console.poll(id, desde)


@router.post("/api/console/start", status_code=202)
def start(request: Request, body: dict):
    _, action, payload = plan(request, body)
    return dict(id=request.app.state.console.start(payload, action["label"]))


@router.post("/api/console/stop")
def stop(request: Request, body: dict):
    return request.app.state.console.stop()


@router.post("/api/console/preview")
def preview(request: Request, body: dict):
    selected, action, payload = plan(request, body)
    cfg = selected.config
    return dict(project=selected.name, action=action["id"], args=payload["args"], label=action["label"],
                version=payload["reviewedVersion"], repository=str(selected.target), vault=str(selected.vault),
                providers={}, effects="Consulta informativa local; no ejecuta agentes ni publica.",
                isolation="Worker Python propio, solo acciones de lectura; no es una shell.",
                config=dict(fallback=cfg.ProviderFallback, autoPR=cfg.AutoPR,
                            autoMergeBajo=getattr(cfg, "AutoMergeBajo", False), prRemote=cfg.PrRemote,
                            testCommand=cfg.TestCmd, limits={key: getattr(cfg, key) for key in (
                                "MaxCallsPerProject", "MaxCallsPerTask", "MaxCostUSDPerProject", "MaxCostUSDPerTask")}))
