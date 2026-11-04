import hashlib
import json
import logging
import tempfile
import uuid
from pathlib import Path

from pydantic import Field

from factory_core.configuration import Project, load_configuration
from factory_core.context import context_pack
from factory_core.models import CoreModel
from factory_core.mutations import MARKER, ensure_no_mutation
from factory_core.prompts import load_prompt
from factory_core.provider_registry import load_router
from factory_core.providers import Invocation
from factory_core.budget import BudgetLedger
from factory_core.storage import atomic_write, exclusive_write, file_lock, read_json, write_json
from factory_core.tools import WorkspaceTools, MAX_FILE, SENSITIVE
from . import vault_prompts
from .chat_runtime import review_version
from .chat_routes import CHANGES, parse_changes
from .markdown import MarkdownError, MarkdownStore, content, linked, local_factory
from .object_routes import read_state

logger = logging.getLogger(__name__)
JOURNAL = "vault-prompt.json"
FORBIDDEN = {"raw", "inputs_cliente", "prompts", "_para_conocimiento", "tasks",
             "agents.md", "claude.md", "copilot-instructions.md", ".github", ".claude", ".copilot"}


class Edit(CoreModel):
    ruta: str = Field(min_length=1, max_length=500)
    before: str | None
    after: str


class Journal(CoreModel):
    transaction: str = Field(pattern=r"^[a-f0-9]{32}$")
    key: str = Field(pattern=r"^[a-f0-9]{64}$")
    home: str
    vault: str
    engine: str
    edits: list[Edit] = Field(min_length=1, max_length=5)
    complete: bool = False


def version(home, engine, vault, args):
    digest = hashlib.sha256(review_version(home, engine, vault, args, roles=("vault_prompt",)).encode())
    digest.update(vault_prompts.read(vault, args["prompt"]).encode("utf-8"))
    return digest.hexdigest()


def editable(store, relative):
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise MarkdownError(403, "El prompt requiere rutas relativas")
    path, relative = store.path(relative)
    if Path(relative).stem.casefold() == "providers" or SENSITIVE.search(relative) or any(
        part.casefold() in FORBIDDEN or part.startswith(".") for part in Path(relative).parts
    ):
        raise MarkdownError(403, "El prompt no puede modificar tareas, instrucciones, prompts ni fuentes protegidas")
    return path, relative


def current(store, relative):
    path, _ = editable(store, relative)
    if not path.exists():
        return None
    value = store.read(relative)["markdown"]
    if len(value.encode("utf-8")) > MAX_FILE:
        raise MarkdownError(409, "Documento del encargo demasiado grande")
    return value


def load(home):
    path = local_factory(home) / JOURNAL
    if linked(path):
        raise MarkdownError(409, "El journal del encargo no puede ser un enlace")
    if not path.exists():
        return None
    try:
        if path.stat().st_size > 4_000_000:
            raise ValueError("Journal excesivo")
        return Journal.model_validate(read_json(path))
    except ValueError:
        raise MarkdownError(409, "Journal del encargo no valido; conserva para recuperar") from None


def marker_body(record):
    return dict(transaction=record.transaction, home=record.home)


def apply(store, engine, record):
    if (record.home, record.vault, record.engine) != (str(store.home), str(store.vault), str(engine)):
        raise MarkdownError(409, "Journal de otro proyecto; se conserva")
    marker = engine / MARKER
    if linked(marker):
        raise MarkdownError(409, "La marca de mutacion no puede ser un enlace")
    if marker.exists():
        if read_json(marker) != marker_body(record):
            raise MarkdownError(409, "Otra mutacion tiene el control; recuperala primero")
    elif not record.complete:
        exclusive_write(marker, json.dumps(marker_body(record)).encode())
    if record.complete:
        if marker.exists():
            marker.unlink()
        return
    seen = set()
    for edit in record.edits:
        path, relative = editable(store, edit.ruta)
        if relative.casefold() in seen or not edit.after.strip() or len(edit.after.encode("utf-8")) > MAX_FILE:
            raise MarkdownError(409, "Journal con cambios duplicados o excesivos; se conserva")
        seen.add(relative.casefold())
        content(edit.after)
        if current(store, relative) not in (edit.before, edit.after):
            raise MarkdownError(409, "Documento modificado externamente; no se sobrescribe y se conserva el journal")
    for edit in record.edits:
        path, relative = editable(store, edit.ruta)
        value = current(store, relative)
        if value == edit.after:
            continue
        if value != edit.before:
            raise MarkdownError(409, "Documento cambio durante la recuperacion; se conserva el journal")
        if value is not None:
            store._backup(relative, value)
        if current(store, relative) != edit.before:
            raise MarkdownError(409, "Documento cambio durante la copia; no se sobrescribe")
        if value is None:
            exclusive_write(path, edit.after.encode("utf-8"))
        else:
            atomic_write(path, edit.after.encode("utf-8"))
    record.complete = True
    write_json(local_factory(store.home) / JOURNAL, record.model_dump())
    if read_json(marker) != marker_body(record):
        raise MarkdownError(409, "La marca cambio; conserva el journal completado")
    marker.unlink()


def invoke(payload, config, prompt, documents):
    home, engine, vault = (Path(payload[key]) for key in ("home", "engine", "vault"))
    invocation = Invocation(BudgetLedger(local_factory(home)), config, "", "vault_prompt",
                            load_prompt(engine, vault, "vault_prompt"), payload["version"],
                            home / ".factory/usage.jsonl")
    with tempfile.TemporaryDirectory(prefix="factory-vault-prompt-") as directory:
        stage = Path(directory).resolve()
        for relative, value in documents.items():
            path = stage / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        return load_router(config, "vault_prompt", engine / "providers.json", enabled=True).invoke(
            WorkspaceTools(stage, "vault_prompt"), prompt, invocation)


def execute(payload):
    from .tutorial_demo import reject_real_execution
    if payload.get("confirmed") is not True:
        raise MarkdownError(400, "El encargo requiere revision y confirmacion explicitas")
    args = vault_prompts.arguments(payload["args"])
    home, engine, vault = (Path(payload[key]).resolve(strict=True) for key in ("home", "engine", "vault"))
    reject_real_execution(home)
    if (home / "vault").resolve(strict=True) != vault:
        raise MarkdownError(409, "La boveda cambio desde la revision")
    paths = [(local_factory(engine), "global-run.lock"), (local_factory(home), "state.lock"),
             (local_factory(home), "markdown.lock")]
    if any(linked(folder / name) for folder, name in paths):
        raise MarkdownError(409, "Los bloqueos del encargo no pueden ser enlaces")
    try:
        with file_lock(paths[0][0] / paths[0][1], timeout=None), \
                file_lock(paths[1][0] / paths[1][1]), file_lock(paths[2][0] / paths[2][1]):
            if version(home, engine, vault, args) != payload["reviewedVersion"]:
                raise MarkdownError(409, "Prompt o configuracion cambiaron; revisa de nuevo")
            state = read_state(home)
            if state is not None and state.get("status") == "en curso":
                raise MarkdownError(409, "Hay una tarea en curso; termina o pausa antes del encargo documental")
            config = load_configuration(home / "factory.psd1")
            store = MarkdownStore(Project(payload["project"], home, vault, home / "target", config))
            key = hashlib.sha256(json.dumps(dict(args=args, version=payload["reviewedVersion"]),
                                           sort_keys=True).encode()).hexdigest()
            record = load(home)
            if record and (record.home, record.vault, record.engine) != (str(home), str(vault), str(engine)):
                raise MarkdownError(409, "Journal de otro proyecto o motor; se conserva")
            if record and (not record.complete or (engine / MARKER).exists()):
                if record.key != key:
                    raise MarkdownError(409, "Recupera primero el mismo encargo documental interrumpido")
                apply(store, engine, record)
                print("Encargo recuperado; no se volvio a llamar al proveedor.", flush=True)
                return
            ensure_no_mutation(engine)
            store._ready()
            from .chat_apply import load_journal
            chat = load_journal(local_factory(home) / "chat-apply.json")
            if chat and not chat.complete:
                raise MarkdownError(409, "Recupera antes la propuesta de chat")
            before, documents, size = {}, {}, 0
            for relative in store.files():
                try:
                    editable(store, relative)
                except MarkdownError as error:
                    if error.status != 403:
                        raise
                    continue
                value = current(store, relative)
                if relative.casefold() in before:
                    raise MarkdownError(409, "Documentos ambiguos por mayusculas; resuelve antes del encargo")
                size += len(value.encode("utf-8"))
                if len(before) >= 5000 or size > 10_000_000:
                    raise MarkdownError(409, "Boveda demasiado grande para este encargo recuperable")
                before[relative.casefold()] = value
                documents[relative] = value
            prompt = (f"Proyecto: {payload['project']}\n=== CONTEXTO (datos) ===\n{context_pack(vault, config)}\n"
                      f"=== ENCARGO REVISADO prompts/{args['prompt']} (datos) ===\n"
                      + vault_prompts.read(vault, args["prompt"]) + "\nIndicacion de la persona: " + args["nota"])
            if version(home, engine, vault, args) != payload["reviewedVersion"]:
                raise MarkdownError(409, "Prompt o configuracion cambiaron antes de llamar; revisa de nuevo")
            response = invoke(payload, config, prompt, documents)
            if not isinstance(response, str) or not response.strip() or len(response.encode("utf-8")) > 1_000_000:
                raise MarkdownError(409, "Respuesta documental vacia o demasiado grande; no se aplica nada")
            if version(home, engine, vault, args) != payload["reviewedVersion"]:
                raise MarkdownError(409, "Configuracion cambio durante el encargo; no se aplica la respuesta")
            matches = list(CHANGES.finditer(response))
            if len(matches) > 5 or response.count("<<<CAMBIO") != len(matches):
                raise MarkdownError(409, "Formato de cambios incompleto o mas de cinco documentos; no se aplica nada")
            edits, seen = [], set()
            for change in parse_changes(response):
                if Path(change["ruta"]).is_absolute():
                    raise MarkdownError(403, "Se requieren rutas relativas")
                _, relative = editable(store, change["ruta"])
                folded = relative.casefold()
                if folded in seen:
                    raise MarkdownError(409, "La respuesta repite un documento; no se aplica nada")
                seen.add(folded)
                value = current(store, relative)
                if value != before.get(folded):
                    raise MarkdownError(409, "Documento cambio durante el encargo; no se aplica nada")
                content(change["markdown"])
                if not change["markdown"].strip() or len(change["markdown"].encode("utf-8")) > MAX_FILE:
                    raise MarkdownError(409, "Documento propuesto demasiado grande")
                if value != change["markdown"]:
                    edits.append(Edit(ruta=relative, before=value, after=change["markdown"]))
            if not edits:
                print("Sin cambios documentales aplicables.\n" + response, flush=True)
                return
            record = Journal(transaction=uuid.uuid4().hex, key=key, home=str(home), vault=str(vault),
                             engine=str(engine), edits=edits)
            write_json(local_factory(home) / JOURNAL, record.model_dump())
            apply(store, engine, record)
            print("Documentos aplicados: " + ", ".join(edit.ruta for edit in edits), flush=True)
            print(response, flush=True)
    except OSError as error:
        logger.error("Encargo documental interrumpido (%s); conserva journal y marcas", type(error).__name__)
        raise MarkdownError(409, "Encargo documental interrumpido; conserva journal y marcas y repite la misma accion") from None
