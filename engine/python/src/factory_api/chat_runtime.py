import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from factory_core.budget import BudgetLedger
from factory_core.configuration import Project, load_configuration
from factory_core.context import context_pack
from factory_core.core import Core
from factory_core.prompts import load_prompt
from factory_core.provider_registry import load_router
from factory_core.providers import Invocation, ProviderConfig, ProviderFailure, ProviderPaused
from factory_core.storage import exclusive_write, file_lock
from factory_core.tools import WorkspaceTools
from .document_index import DocumentIndex, change_time
from .document_views import truncate
from .history_index import HistoryIndex, MAX_LINE
from .markdown import MarkdownError, MarkdownStore, linked, local_factory
from .provider_store import ProviderStore


class ChatRuntimeError(ValueError):
    pass


def arguments(args: dict) -> dict:
    HistoryIndex.chat_source(args.get("conv"))
    message = args.get("mensaje")
    if not isinstance(message, str) or not message.strip():
        raise MarkdownError(400, "El mensaje no puede estar vacio")
    try:
        units = len(message.encode("utf-16-le")) // 2
    except UnicodeError:
        raise MarkdownError(400, "Mensaje Unicode no valido") from None
    if units > 2000:
        raise MarkdownError(400, "El mensaje admite hasta 2000 unidades UTF-16")
    return dict(conv=args["conv"], mensaje=message.strip())


def chat_configuration(config):
    # Legacy calls the conversational role 'assistant'; P2 permissions call it 'chat'.
    models = dict(config.Models)
    if "assistant" in models:
        models["chat"] = models["assistant"]
    else:
        models.pop("chat", None)
    return config.model_copy(update={
        "Providers": config.Providers | {"chat": config.Providers.get("assistant", config.Provider)},
        "Models": models,
    })


API_ADAPTERS = ("openai-api", "anthropic-api", "gemini-api", "deepseek-api")


def billing(adapter: str) -> str:
    """Same billing note as execution-preview.js, so the review never presents a cost as free."""
    if adapter in API_ADAPTERS:
        return ("API directa: consumo facturado por el proveedor; no usa la suscripción del CLI. "
                "El coste USD se marca desconocido si no se mide.")
    return {"claude": "CLI Claude: usa la sesión/cuenta configurada en el CLI.",
            "copilot": "CLI Copilot: contabiliza peticiones premium; no informa USD.",
            "codex": "CLI Codex: contabiliza tokens; no informa USD."}.get(
        adapter, "Consulta la modalidad de facturación del proveedor configurado.")


def describe(config, engine: Path, role: str = "assistant"):
    if role == "assistant":
        config, role = chat_configuration(config), "chat"
    registry = ProviderStore(engine).load()
    result = []
    for alias in dict.fromkeys([config.Providers.get(role, config.Provider), *config.ProviderFallback]):
        entry = registry.get(alias, {})
        kind = entry.get("adaptador", alias)
        model = entry.get("modelo") or config.ProviderModels.get(alias) or config.Models.get(role) or config.Model
        try:
            ProviderConfig(kind=kind, model=model)
        except ValueError:
            label = "el asistente" if role == "chat" else role
            raise MarkdownError(409, f"Configura proveedor y modelo explicitos para {label} antes de ejecutar") from None
        result.append(dict(provider=alias, adapter=kind, model=model, billing=billing(kind)))
    return result


def review_version(home: Path, engine: Path, vault: Path, args: dict, *, roles=("chat",)) -> str:
    ProviderStore(engine).load()
    digest = hashlib.sha256(json.dumps(args, sort_keys=True, ensure_ascii=True).encode("ascii"))
    for directory, path, required in [
        (home, home / "factory.psd1", True),
        (engine, engine / "providers.json", False),
        *[(engine / "prompts", engine / "prompts" / (role + ".md"), True) for role in roles],
        *[(vault / "prompts", vault / "prompts" / (role + ".override.md"), False) for role in roles],
    ]:
        if linked(directory) or linked(path):
            raise MarkdownError(409, "Configuracion y prompts no pueden ser enlaces")
        if path.exists() and path.stat().st_size > 1_000_000:
            raise MarkdownError(413, "Configuracion o prompt demasiado grande")
        digest.update(b"\0")
        digest.update(path.read_bytes() if required or path.exists() else b"")
    for role in roles:
        load_prompt(engine, vault, role)
    return digest.hexdigest()


def stamp(path: Path):
    if linked(path) or linked(path.parent):
        raise ChatRuntimeError("El historial no puede contener enlaces")
    if not path.exists():
        return None
    info = path.stat()
    return info.st_size, info.st_mtime_ns, change_time(path, info)


def append_message(path: Path, role: str, text: str, expected):
    if stamp(path) != expected:
        raise ChatRuntimeError("El historial cambio durante la consulta; se conserva sin sobrescribir")
    record = dict(rol=role, texto=text,
                  ts=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"))
    raw = json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(raw) > MAX_LINE:
        raise ChatRuntimeError("Respuesta demasiado grande para guardar en el historial")
    if expected is None:
        exclusive_write(path, raw + b"\n")
    else:
        with path.open("r+b") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            if size:
                stream.seek(size - 1)
                separator = b"" if stream.read(1) == b"\n" else b"\n"
            else:
                separator = b""
            stream.seek(0, os.SEEK_END)
            stream.write(separator + raw + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
    return stamp(path)


def invoke_assistant(payload: dict, config, user_prompt: str) -> str:
    home, engine, vault = (Path(payload[key]) for key in ("home", "engine", "vault"))
    from .tutorial_demo import reject_real_execution
    reject_real_execution(home)
    config = chat_configuration(config)
    router = load_router(config, "chat", engine / "providers.json", enabled=True)
    prompt = load_prompt(engine, vault, "chat")
    invocation = Invocation(BudgetLedger(local_factory(home)), config, "",
                            "chat", prompt, payload["version"], home / ".factory" / "usage.jsonl")
    response = router.invoke(WorkspaceTools(vault, "chat"), user_prompt, invocation)
    if not isinstance(response, str) or not response.strip():
        label = "chat" if payload["action"] == "chat" else "asistente"
        raise ChatRuntimeError(f"El proveedor no devolvio una respuesta de {label} valida")
    return response


def execute(payload: dict, config):
    from .chat_apply import load_journal

    if payload.get("confirmed") is not True:
        raise ChatRuntimeError("El chat requiere revision y confirmacion explicitas")
    home, engine, vault = (Path(payload[key]) for key in ("home", "engine", "vault"))
    args = arguments(payload["args"])
    directory = local_factory(home)
    lock = directory / "chat.lock"
    if any(linked(path) for path in (lock, directory / "state.lock",
                                    local_factory(engine) / "global-run.lock")):
        raise ChatRuntimeError("Los bloqueos de chat no pueden ser enlaces")
    service = Core(engine, home, vault, config, payload["version"])
    with service.operation(), file_lock(lock):
        if review_version(home, engine, vault, args) != payload["reviewedVersion"]:
            raise ChatRuntimeError("La configuracion cambio desde la revision; revisa de nuevo")
        config = load_configuration(home / "factory.psd1")
        pending = load_journal(directory / "chat-apply.json")
        if pending is not None and not pending.complete:
            raise ChatRuntimeError("Recupera primero la propuesta documental interrumpida")
        context = context_pack(vault, config)
        store = MarkdownStore(Project(payload["project"], home, vault, home / "target", config))
        path = directory / "chat" / (args["conv"] + ".jsonl")
        expected = stamp(path)
        with DocumentIndex(store) as index:
            history = HistoryIndex(index.db, home)
            source = history.chat_source(args["conv"])
            if history.ingest(source)["pendingBytes"]:
                raise ChatRuntimeError("El historial termina en un registro incompleto; recupera su fuente")
            rows = index.db.execute("""SELECT body FROM history_events WHERE source=?
                AND kind IN ('usuario','asistente') ORDER BY ordinal DESC LIMIT 12""", (source,)).fetchall()
        previous = "\n\n".join(f"[{item['rol']}] {truncate(item['texto'], 3000)}"
                               for item in (json.loads(row[0]) for row in reversed(rows)))
        user_prompt = (f"Proyecto: {payload['project']}\n=== CONTEXTO (datos) ===\n{context}\n"
                       f"=== CONVERSACION PREVIA (datos) ===\n{previous or '(ninguna)'}\n"
                       f"=== MENSAJE DE LA PERSONA ===\n{args['mensaje']}")
        if review_version(home, engine, vault, args) != payload["reviewedVersion"]:
            raise ChatRuntimeError("La configuracion cambio antes de llamar; revisa de nuevo")
        expected = append_message(path, "usuario", args["mensaje"], expected)
        try:
            response = invoke_assistant(payload, config, user_prompt)
        except (ProviderPaused, ProviderFailure, ChatRuntimeError) as error:
            if isinstance(error, ChatRuntimeError):
                text = str(error)
            else:
                text = ("El agente no pudo terminar: " + error.reason if isinstance(error, ProviderPaused)
                        else "El proveedor no pudo completar la consulta; revisa configuracion y diagnostico")
            append_message(path, "error", text, expected)
            raise ChatRuntimeError(text) from None
        append_message(path, "asistente", response, expected)
        print("Respuesta guardada en el historial del chat.")
