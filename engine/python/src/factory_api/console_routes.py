import copy
import json

from fastapi import APIRouter, Request

from .console_worker import configuration_version
from .chat_runtime import arguments, describe, review_version
from . import issues_import, pipeline_runtime, queries, vault_prompts, vault_runtime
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
    dict(id="tests", label="Tests del proyecto",
         ayuda="Ejecuta TestCmd en target con tus permisos; puede modificar archivos. No certifica el pipeline.",
         cuesta=False, publica=False, campos=[]),
    dict(id="run", label="Ejecutar la factory",
         ayuda="Procesa tareas con agentes, revision y tests reales; parada cooperativa y sin publicacion remota.",
         cuesta=True, publica=False, campos=[
             dict(name="max", tipo="numero", etiqueta="Tareas como máximo", defecto=1, min=1, max=5)]),
    dict(id="ask", label="Preguntar a la IA", cuesta=True, publica=False,
         ayuda="Consulta la boveda con herramientas de solo lectura y consumo contabilizado; no escribe documentos.",
         campos=[dict(name="pregunta", tipo="texto", etiqueta="Pregunta", defecto="", requerido=True, max=600)]),
    dict(id="gendoc", label="Generar un documento", cuesta=True, publica=False,
         ayuda="Redacta un borrador en la salida. No guarda documentos ni modifica la boveda.",
         campos=[
             dict(name="plantilla", tipo="opciones", etiqueta="Tipo de documento",
                  opciones=list(queries.DOCUMENTS), etiquetas={key: item[0] for key, item in queries.DOCUMENTS.items()},
                  defecto="informe-fase"),
             dict(name="nota", tipo="texto", etiqueta="Indicación (p. ej. «fase F1»)", defecto="", opcional=True, max=300),
         ]),
    dict(id="import-issues", label="Importar issues de GitHub", cuesta=False, publica=False,
         ayuda="Lee hasta 50 issues abiertas con gh y crea tareas locales; no comenta ni cierra issues.",
         campos=[dict(name="repo", tipo="texto", etiqueta="Repositorio (dueño/nombre)", defecto="", requerido=True, max=141),
                 dict(name="label", tipo="texto", etiqueta="Etiqueta", defecto="factory", requerido=True, max=40)]),
    dict(id="publicar", label="Publicar en GitHub", cuesta=False, publica=True,
         ayuda="Publica ramas y PR apilados con «Closes #N» si hay issue. Riesgo alto: borrador. Riesgo bajo con "
               "AutoMergeBajo activo: PR listo y solicitud de auto-merge. Nunca fuerza el push. Simular no publica.",
         campos=[dict(name="modo", tipo="opciones", etiqueta="Modo", opciones=["simular", "publicar"], defecto="simular")]),
    dict(id="vault-prompt", label="Ejecutar un prompt de la bóveda", cuesta=True, publica=False,
         ayuda="Genera y aplica hasta cinco documentos Markdown con journal y backups. No modifica tareas ni fuentes raw.",
         campos=[dict(name="prompt", tipo="opciones", etiqueta="Prompt", dinamica="prompts", opciones=[], defecto=""),
                 dict(name="nota", tipo="texto", etiqueta="Indicación (opcional, p. ej. «sobre SPEC-004»)", defecto="", opcional=True, max=300)]),
]


def plan(request: Request, body: dict):
    if len(json.dumps(body, ensure_ascii=True)) > (16384 if body.get("action") == "chat" else 8192):
        raise MarkdownError(413, "Solicitud de consola demasiado grande")
    if set(body) - {"project", "action", "args", "confirmar", "reviewedVersion"}:
        raise MarkdownError(400, "Parametros de consola desconocidos")
    action = next((item for item in ACTIONS if item["id"] == body.get("action")), None)
    if body.get("action") == "chat":
        action = dict(id="chat", label="Chat con la IA", cuesta=True)
    if action is None:
        raise MarkdownError(400, "Accion nativa no disponible; no se ejecutara un motor alternativo")
    selected = request.app.state.registry.project(body.get("project"))
    if action.get("cuesta") or action["id"] == "import-issues":
        from .tutorial_demo import reject_real_execution
        reject_real_execution(selected.home)
    args = body.get("args", {})
    allowed = ({"agent"} if action["id"] == "prompt" else {"conv", "mensaje"}
               if action["id"] == "chat" else {"max"} if action["id"] == "run" else
               {"pregunta"} if action["id"] == "ask" else {"plantilla", "nota"} if action["id"] == "gendoc" else
               {"prompt", "nota"} if action["id"] == "vault-prompt" else
               {"repo", "label"} if action["id"] == "import-issues" else
               {"modo"} if action["id"] == "publicar" else set())
    if not isinstance(args, dict) or set(args) - allowed:
        raise MarkdownError(400, "Argumentos de accion no validos")
    if action["id"] == "prompt":
        args = dict(agent=args.get("agent", "builder"))
        if args["agent"] not in AGENTS:
            raise MarkdownError(400, "Agente no valido")
    if action["id"] == "chat":
        args = arguments(args)
        describe(selected.config, request.app.state.engine)
    if action["id"] in ("ask", "gendoc"):
        args = queries.arguments(action["id"], args)
        describe(selected.config, request.app.state.engine)
    if action["id"] == "vault-prompt":
        args = vault_prompts.arguments(args)
        vault_prompts.read(selected.vault, args["prompt"])
        from .object_routes import read_state
        state = read_state(selected.home)
        if state and state.get("status") == "en curso":
            raise MarkdownError(409, "Hay una tarea en curso; termina o pausa antes del encargo documental")
        describe(selected.config, request.app.state.engine, "vault_prompt")
    if action["id"] == "import-issues":
        args = issues_import.arguments(args)
    if action["id"] == "publicar":
        args = dict(modo=args.get("modo", "simular"))
        if args["modo"] not in ("simular", "publicar"):
            raise MarkdownError(400, "Modo de publicacion no valido")
        if args["modo"] == "publicar":
            from .tutorial_demo import reject_real_execution
            reject_real_execution(selected.home)
    if action["id"] == "run":
        args = pipeline_runtime.arguments(args)
        pipeline_runtime.ensure_recovered(selected.home)
        pipeline_runtime.providers(selected.config, request.app.state.engine)
    if action["id"] in ("tests", "run") and (not selected.config.TestCmd.strip() or not selected.target.is_dir()):
        raise MarkdownError(409, "Los tests requieren TestCmd explicito y un target existente")
    version = (issues_import.review_version(selected.name, selected.home, selected.vault,
                                            selected.target, args)
               if action["id"] == "import-issues" else
               vault_runtime.version(selected.home, request.app.state.engine, selected.vault, args)
               if action["id"] == "vault-prompt" else
               pipeline_runtime.version(selected.home, request.app.state.engine, selected.vault, args, selected.config)
               if action["id"] == "run" else
               queries.version(selected.home, request.app.state.engine, selected.vault, action["id"], args)
               if action["id"] in ("ask", "gendoc") else
               review_version(selected.home, request.app.state.engine, selected.vault, args)
               if action["id"] == "chat" else configuration_version(selected.home))
    if action["id"] in ("chat", "tests", "run", "ask", "gendoc", "vault-prompt"):
        from factory_core.configuration import load_configuration
        if load_configuration(selected.home / "factory.psd1") != selected.config:
            raise MarkdownError(409, "La configuracion cambio durante la revision")
    if "reviewedVersion" in body and body["reviewedVersion"] != version:
        raise MarkdownError(409, "La configuracion cambio desde la revision")
    payload = dict(project=selected.name, home=str(selected.home), vault=str(selected.vault),
                   target=str(selected.target),
                   engine=str(request.app.state.engine), version=request.app.state.version,
                   action=action["id"], args=args, reviewedVersion=version)
    return selected, action, payload


@router.get("/api/console/actions")
def actions(request: Request, project: str = ""):
    result = copy.deepcopy(ACTIONS)
    if project:
        selected = request.app.state.registry.project(project)
        next(item for item in result if item["id"] == "vault-prompt")["campos"][0]["opciones"] = vault_prompts.catalog(selected.vault)
    return dict(acciones=result, actual=request.app.state.console.current())


@router.get("/api/console/job")
def job(request: Request, id: str, desde: str = "0"):
    return request.app.state.console.poll(id, desde)


@router.post("/api/console/start", status_code=202)
def start(request: Request, body: dict):
    selected, action, payload = plan(request, body)
    if action["id"] in ("chat", "tests", "run", "ask", "gendoc", "vault-prompt", "import-issues"):
        if body.get("confirmar") is not True or body.get("reviewedVersion") != payload["reviewedVersion"]:
            raise MarkdownError(400, "Revisa y confirma la accion antes de ejecutarla")
        payload["confirmed"] = True
        payload["timeout"] = (min(3600, selected.config.AgentTimeoutSec * len(describe(
            selected.config, request.app.state.engine,
            "vault_prompt" if action["id"] == "vault-prompt" else "assistant")) + 15)
            if action["id"] in ("chat", "ask", "gendoc", "vault-prompt")
            else 3600 if action["id"] == "run" else selected.config.GateTimeoutSec + 15)
    if action["id"] == "publicar":
        if payload["args"]["modo"] == "publicar" and body.get("confirmar") is not True:
            raise MarkdownError(400, "Publicar escribe en GitHub: hay que confirmarlo")
        payload["confirmed"] = payload["args"]["modo"] == "publicar"
        payload["timeout"] = 900
    return dict(id=request.app.state.console.start(payload, action["label"]))


@router.post("/api/console/stop")
def stop(request: Request, body: dict):
    return request.app.state.console.stop()


@router.post("/api/console/preview")
def preview(request: Request, body: dict):
    selected, action, payload = plan(request, body)
    cfg = selected.config
    providers = describe(cfg, request.app.state.engine,
                         "vault_prompt" if action["id"] == "vault-prompt" else "assistant"
                         ) if action["id"] in ("chat", "ask", "gendoc", "vault-prompt") else []
    roles = (pipeline_runtime.providers(cfg, request.app.state.engine) if action["id"] == "run" else
             {f"{'vault_prompt' if action['id'] == 'vault-prompt' else 'assistant'}{'' if number == 0 else '-fallback-' + str(number)}": item
              for number, item in enumerate(providers)})
    return dict(project=selected.name, action=action["id"], args=payload["args"], label=action["label"],
                version=payload["reviewedVersion"], repository=str(selected.target), vault=str(selected.vault),
                providers=roles,
                effects=("Ejecuta TestCmd con tus permisos en target; puede modificar archivos o usar red. "
                         "No actualiza estado, revisiones ni puertas del pipeline."
                         if action["id"] == "tests" else
                         ("Empuja las ramas de las tareas hechas por la factory y abre o actualiza sus PR en GitHub."
                          if payload["args"].get("modo") == "publicar" else
                          "Simula la publicacion: lista ramas y PR que se abririan, sin empujar ni escribir en GitHub.")
                         if action["id"] == "publicar" else
                         "Lee hasta 50 issues abiertas del repositorio indicado y crea tareas pendientes en esta boveda. "
                         "No comenta, cierra ni modifica issues en GitHub."
                         if action["id"] == "import-issues" else
                         "Envia el encargo al proveedor y aplica hasta cinco documentos Markdown con backups "
                         "y recuperacion por reintento. No modifica tareas, raw, prompts ni instrucciones."
                         if action["id"] == "vault-prompt" else
                         "Invoca agentes y tests, escribe tareas/specs, crea worktrees y commits; "
                         "fusiona solo riesgo bajo con revision y puerta vigentes. No publica ni hace push."
                         if action["id"] == "run" else
                         "Envia contexto al proveedor; solo lee la boveda. Devuelve un borrador en la salida, sin guardarlo."
                         if action["id"] == "gendoc" else
                         "Envia pregunta y contexto al proveedor; solo lee la boveda. No guarda conversaciones ni documentos."
                         if action["id"] == "ask" else
                         "Envia contexto al proveedor y guarda conversacion. Aplicar propuestas requiere otra confirmacion."
                         if providers else "Consulta informativa local; no ejecuta agentes ni publica."),
                isolation=("Comando de configuracion revisado, no una shell interactiva ni un sandbox."
                           if action["id"] == "tests" else
                           "Consulta gh autenticado en modo lectura; el texto remoto se importa como dato no confiable "
                           "y se crean notas locales con escritura exclusiva."
                           if action["id"] == "import-issues" else
                           "Parada cooperativa: espera liberar locks y restaurar guardas, sin matar el worker. "
                           "Agentes CLI y TestCmd usan tus permisos; no es un sandbox del sistema."
                           if action["id"] == "run" else
                           "Herramientas del agente readonly; el motor valida y aplica el lote. No es un sandbox del sistema."
                           if action["id"] == "vault-prompt" else
                           "Worker Python propio, solo acciones de lectura; no es una shell."),
                config=dict(fallback=cfg.ProviderFallback, autoPR=cfg.AutoPR,
                            autoMergeBajo=getattr(cfg, "AutoMergeBajo", False), prRemote=cfg.PrRemote,
                            testCommand=cfg.TestCmd, limits={key: getattr(cfg, key) for key in (
                                "MaxCallsPerProject", "MaxCallsPerTask", "MaxCostUSDPerProject", "MaxCostUSDPerTask")}))
