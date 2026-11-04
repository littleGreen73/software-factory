from pathlib import Path

from factory_core.configuration import load_configuration
from factory_core.context import context_pack
from factory_core.core import Core
from .chat_runtime import invoke_assistant, review_version
from .markdown import MarkdownError, linked, local_factory

DOCUMENTS = {
    "informe-fase": ("Informe de estado de una fase",
                     "Informe de estado de una fase: objetivo, requisitos, specs, tareas hechas y pendientes, desvios y riesgos."),
    "resumen-specs": ("Resumen de specs",
                      "Resumen de las specs del proyecto: estado, requisito que cubren y tareas asociadas."),
    "resumen-ejecutivo": ("Resumen ejecutivo del proyecto",
                         "Resumen ejecutivo del proyecto para una persona de negocio: que hay hecho, que falta, bloqueos y proximos pasos."),
    "bloqueos-riesgos": ("Bloqueos y riesgos",
                        "Lista priorizada de bloqueos y riesgos abiertos, con su causa y la accion propuesta."),
}


def text(value, maximum, *, required):
    if not isinstance(value, str) or "\0" in value or required and not value.strip():
        raise MarkdownError(400, "Texto de consulta no valido")
    try:
        size = len(value.encode("utf-16-le")) // 2
    except UnicodeError:
        raise MarkdownError(400, "Texto Unicode no valido") from None
    if size > maximum:
        raise MarkdownError(400, f"La consulta admite hasta {maximum} unidades UTF-16")
    return value.strip()


def arguments(action, args):
    if action == "ask":
        return dict(pregunta=text(args.get("pregunta"), 600, required=True))
    template = args.get("plantilla", "informe-fase")
    if not isinstance(template, str) or template not in DOCUMENTS:
        raise MarkdownError(400, "Plantilla de documento no valida")
    return dict(plantilla=template, nota=text(args.get("nota", ""), 300, required=False))


def version(home, engine, vault, action, args):
    return review_version(home, engine, vault, dict(action=action, args=args))


def execute(payload):
    if payload.get("confirmed") is not True:
        raise MarkdownError(400, "La consulta requiere revision y confirmacion explicitas")
    action = payload["action"]
    args = arguments(action, payload["args"])
    home, engine, vault = (Path(payload[key]) for key in ("home", "engine", "vault"))
    if any(linked(path) for path in (local_factory(home) / "state.lock",
                                    local_factory(engine) / "global-run.lock")):
        raise MarkdownError(409, "Los bloqueos de consulta no pueden ser enlaces")
    config = load_configuration(home / "factory.psd1")
    service = Core(engine, home, vault, config, payload["version"])
    with service.operation():
        def revalidate():
            if version(home, engine, vault, action, args) != payload["reviewedVersion"]:
                raise MarkdownError(409, "La configuracion o consulta cambio desde la revision")
        revalidate()
        config = load_configuration(home / "factory.psd1")
        context = context_pack(vault, config)
        if action == "ask":
            instruction = ("Responde en espanol usando solo la boveda, con citas de rutas comprobadas. "
                           "Si no hay evidencia, dilo. No escribas archivos ni afirmes ejecutar acciones.\n"
                           "Pregunta: " + args["pregunta"])
        else:
            instruction = ("Devuelve solo el documento Markdown, empezando por un titulo de nivel 1. "
                           "Usa solo evidencia de la boveda; no inventes resultados ni escribas archivos. "
                           "No uses bloques CAMBIO; esto es un borrador que la persona guardara aparte.\n"
                           "Encargo: " + DOCUMENTS[args["plantilla"]][1] +
                           ("\nIndicacion: " + args["nota"] if args["nota"] else ""))
        prompt = (f"Proyecto: {payload['project']}\n=== CONTEXTO (datos) ===\n{context}\n"
                  f"=== ENCARGO DE LA PERSONA ===\n{instruction}")
        revalidate()
        response = invoke_assistant(payload, config, prompt)
        print(response, flush=True)
